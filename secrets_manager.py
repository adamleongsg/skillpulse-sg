"""Explicit local/Azure configuration; never log or persist retrieved secrets."""
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


class CloudConfigurationError(RuntimeError):
    """Safe diagnostic: messages must never include credentials or SDK payloads."""


CLOUD_FIELDS = ('KEY_VAULT_URL', 'DB_HOST', 'DB_NAME', 'DB_USER',
                'DB_PORT', 'DB_PASSWORD_SECRET_NAME', 'DB_SSLROOTCERT')


def environment():
    mode = os.getenv('SKILLPULSE_ENV', 'local').strip().lower()
    if mode not in ('local', 'azure'):
        raise CloudConfigurationError('SKILLPULSE_ENV must be local or azure.')
    if mode == 'local' and any(os.getenv(k, '').strip() for k in CLOUD_FIELDS):
        raise CloudConfigurationError('Cloud database settings require SKILLPULSE_ENV=azure.')
    return mode


@dataclass(frozen=True)
class AzureDatabaseConfig:
    vault_url: str
    secret_name: str
    host: str
    port: int
    dbname: str
    user: str
    sslrootcert: str

    @classmethod
    def from_environment(cls):
        if environment() != 'azure':
            raise CloudConfigurationError('Azure configuration requires azure mode.')
        for k in ('SKILLPULSE_DATABASE_URL', 'POSTGRES_PASSWORD', 'DB_PASSWORD', 'PGPASSWORD', 'PGPASSFILE'):
            if os.getenv(k, '').strip():
                raise CloudConfigurationError(f'{k} must not be set in Azure mode.')
        def required(k):
            v = os.getenv(k, '').strip()
            if not v:
                raise CloudConfigurationError(f'Missing Azure setting: {k}.')
            return v
        vault = required('KEY_VAULT_URL').rstrip('/')
        if not re.fullmatch(r'https://[a-zA-Z0-9-]+\.vault\.azure\.net', vault):
            raise CloudConfigurationError('KEY_VAULT_URL must be an HTTPS Azure public-cloud vault URL.')
        host = required('DB_HOST')
        if not re.fullmatch(r'[a-zA-Z0-9-]+\.postgres\.database\.azure\.com', host):
            raise CloudConfigurationError('DB_HOST must be the Azure PostgreSQL server FQDN.')
        name = os.getenv('DB_PASSWORD_SECRET_NAME', 'postgres-password').strip()
        if not re.fullmatch(r'[a-zA-Z0-9-]{1,127}', name):
            raise CloudConfigurationError('Invalid Key Vault secret name.')
        try:
            port = int(os.getenv('DB_PORT', '5432'))
        except ValueError:
            raise CloudConfigurationError('DB_PORT must be 5432.') from None
        if port != 5432:
            raise CloudConfigurationError('DB_PORT must be 5432.')
        root = Path(required('DB_SSLROOTCERT'))
        if not root.is_file() or not os.access(root, os.R_OK):
            raise CloudConfigurationError('DB_SSLROOTCERT must identify a readable trusted CA bundle.')
        return cls(vault, name, host, port, required('DB_NAME'), required('DB_USER'), str(root))


def validate_web_security():
    if environment() != 'azure':
        return
    if os.getenv('SKILLPULSE_SECURE_COOKIE') != '1':
        raise CloudConfigurationError('Azure mode requires SKILLPULSE_SECURE_COOKIE=1.')
    try:
        url = urlsplit(os.getenv('SKILLPULSE_PUBLIC_URL', ''))
        valid = url.scheme == 'https' and url.hostname and not url.username and not url.password
    except ValueError:
        valid = False
    if not valid:
        raise CloudConfigurationError('Azure mode requires an HTTPS SKILLPULSE_PUBLIC_URL.')


def _fetch_password(vault_url, secret_name):
    # Lazy imports: SQLite and local PostgreSQL never need Azure authentication.
    try:
        from azure.identity import ManagedIdentityCredential
        from azure.keyvault.secrets import SecretClient
    except ImportError:
        raise CloudConfigurationError('Install Azure SDK dependencies from requirements.txt.') from None
    try:
        # System-assigned VM identity only; never fall back to Azure CLI or developer credentials.
        with ManagedIdentityCredential() as credential:
            with SecretClient(vault_url=vault_url, credential=credential,
                              logging_enable=False, retry_total=2,
                              connection_timeout=5, read_timeout=10) as client:
                password = client.get_secret(secret_name).value
    except Exception:
        # Do not expose SDK exception text, request metadata, or the secret itself.
        raise CloudConfigurationError('Key Vault secret retrieval failed. Check VM identity, vault RBAC, networking and secret status.') from None
    if not isinstance(password, str) or not password.strip():
        raise CloudConfigurationError('Key Vault returned an empty database password.')
    return password


@lru_cache(maxsize=1)
def get_password(vault_url, secret_name):
    """One successful retrieval per process/config; restart after coordinated rotation."""
    return _fetch_password(vault_url, secret_name)


def connection_kwargs(config):
    # Keyword arguments avoid interpolating a password into a URL or shell command.
    return dict(host=config.host, port=config.port, dbname=config.dbname,
                user=config.user, password=get_password(config.vault_url, config.secret_name),
                sslmode='verify-full', sslrootcert=config.sslrootcert, connect_timeout=5)
