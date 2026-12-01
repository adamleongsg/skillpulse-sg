"""Offline cloud configuration/secret tests. No Azure account or real secrets needed."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import database as db
import secrets_manager as sm


class SecretTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        ca = Path(self.tmp.name) / 'test-ca.pem'
        ca.write_text('mock CA file; not used for real TLS')
        self.env = {
            'SKILLPULSE_ENV': 'azure',
            'KEY_VAULT_URL': 'https://example-vault.vault.azure.net/',
            'DB_HOST': 'example.postgres.database.azure.com',
            'DB_NAME': 'skillpulse', 'DB_USER': 'skillpulse_app',
            'DB_SSLROOTCERT': str(ca),
            'SKILLPULSE_SECURE_COOKIE': '1',
            'SKILLPULSE_PUBLIC_URL': 'https://example.test/',
        }
        self.addCleanup(sm.get_password.cache_clear)
        sm.get_password.cache_clear()

    def test_local_mode_never_contacts_vault(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(sm, '_fetch_password') as fetch:
            self.assertEqual(sm.environment(), 'local')
            path = Path(self.tmp.name) / 'local.db'
            db.init_db(path)
            self.assertFalse(db.is_postgres(path))
            fetch.assert_not_called()

    def test_cloud_requires_explicit_mode(self):
        for mode in ('local', 'typo', ''):
            with self.subTest(mode=mode), patch.dict(os.environ, {**self.env, 'SKILLPULSE_ENV': mode}, clear=True):
                with self.assertRaises(sm.CloudConfigurationError): db.target()

    def test_invalid_cloud_configuration_fails_closed(self):
        cases = {'DB_HOST': 'localhost', 'KEY_VAULT_URL': 'http://example-vault.vault.azure.net',
                 'DB_SSLROOTCERT': '/nonexistent/ca.pem', 'DB_NAME': '', 'DB_USER': '',
                 'DB_PORT': 'not-a-port', 'DB_PASSWORD_SECRET_NAME': '../bad',
                 'SKILLPULSE_DATABASE_URL': 'postgresql://legacy', 'POSTGRES_PASSWORD': 'not-allowed',
                 'DB_PASSWORD': 'not-allowed', 'PGPASSWORD': 'not-allowed'}
        for key, value in cases.items():
            with self.subTest(key=key), patch.dict(os.environ, {**self.env, key: value}, clear=True):
                with self.assertRaises(sm.CloudConfigurationError): db.target()

    def test_cloud_cannot_override_database(self):
        with patch.dict(os.environ, self.env, clear=True):
            self.assertTrue(db.is_postgres())
            with self.assertRaises(sm.CloudConfigurationError): db.target('local.db')

    def test_cloud_requires_secure_cookie_and_https(self):
        with patch.dict(os.environ, self.env, clear=True): sm.validate_web_security()
        for key, value in [('SKILLPULSE_SECURE_COOKIE', '0'), ('SKILLPULSE_PUBLIC_URL', 'http://example.test/')]:
            with patch.dict(os.environ, {**self.env, key: value}, clear=True):
                with self.assertRaises(sm.CloudConfigurationError): sm.validate_web_security()

    def test_password_cached_and_tls_enforced(self):
        password = 'test-only @:/%?secret'
        with patch.dict(os.environ, self.env, clear=True), patch.object(sm, '_fetch_password', return_value=password) as fetch:
            cfg = db.target()
            for _ in range(2):
                opts = sm.connection_kwargs(cfg)
                self.assertEqual(opts['password'], password)
                self.assertEqual(opts['sslmode'], 'verify-full')
                self.assertEqual(opts['sslrootcert'], self.env['DB_SSLROOTCERT'])
                self.assertEqual(opts['host'], self.env['DB_HOST'])
            fetch.assert_called_once_with('https://example-vault.vault.azure.net', 'postgres-password')
            self.assertNotIn(password, repr(cfg))

    def test_retrieval_failure_does_not_connect_or_fallback(self):
        with patch.dict(os.environ, self.env, clear=True), patch.object(sm, '_fetch_password', side_effect=sm.CloudConfigurationError('vault unavailable')), patch.object(db, 'psycopg', MagicMock()) as pg, patch.object(db.sqlite3, 'connect') as sq:
            with self.assertRaises(sm.CloudConfigurationError):
                with db.connect(): pass
            pg.connect.assert_not_called(); sq.assert_not_called()

    def test_cloud_connect_passes_password_as_keyword_and_sanitizes_failure(self):
        password = 'test-only @:/%?secret'
        with patch.dict(os.environ, self.env, clear=True), patch.object(sm, '_fetch_password', return_value=password), patch.object(db, 'psycopg', MagicMock()) as pg, patch.object(db, 'dict_row', object(), create=True):
            with db.connect(): pass
            args, kwargs = pg.connect.call_args
            self.assertEqual(args, ())
            self.assertEqual(kwargs['password'], password)
            self.assertEqual(kwargs['sslmode'], 'verify-full')
            pg.connect.side_effect = RuntimeError(password)
            with self.assertRaises(sm.CloudConfigurationError) as caught:
                with db.connect(): pass
            self.assertNotIn(password, str(caught.exception))

    def test_sdk_managed_identity_and_redacted_failure(self):
        identity = types.ModuleType('azure.identity')
        identity.ManagedIdentityCredential = MagicMock()
        secrets = types.ModuleType('azure.keyvault.secrets')
        secrets.SecretClient = MagicMock()
        client = secrets.SecretClient.return_value.__enter__.return_value
        client.get_secret.return_value.value = 'test-secret-only'
        with patch.dict(sys.modules, {'azure.identity': identity, 'azure.keyvault.secrets': secrets}):
            self.assertEqual(sm._fetch_password('https://example-vault.vault.azure.net', 'postgres-password'), 'test-secret-only')
            identity.ManagedIdentityCredential.assert_called_once_with()
            client.get_secret.assert_called_once_with('postgres-password')
            client.get_secret.return_value.value = ''
            with self.assertRaises(sm.CloudConfigurationError): sm._fetch_password('https://example-vault.vault.azure.net', 'postgres-password')
            client.get_secret.side_effect = RuntimeError('sensitive payload')
            with self.assertRaises(sm.CloudConfigurationError) as caught: sm._fetch_password('https://example-vault.vault.azure.net', 'postgres-password')
            self.assertNotIn('sensitive payload', str(caught.exception))


if __name__ == '__main__': unittest.main()
