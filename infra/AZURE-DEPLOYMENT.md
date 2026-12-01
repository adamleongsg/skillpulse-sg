# Azure deployment planning guide — SkillPulse SG 3.1

No Azure resources are provisioned by this repository. Use the intended **Azure for Students** subscription, not the company subscription. Confirm credits, free-service eligibility, region restrictions, quotas and budget before provisioning. Free tier is conditional; budget alerts are not spending caps. Terraform definitions, cloud CD, ingress and monitoring are still to be implemented.

## Intended configuration

- Dedicated `rg-skillpulse-dev`; choose a permitted region. Azure VM (Ubuntu), private ACR if affordable, PostgreSQL Flexible Server 16 (eligible B1ms/32 GiB only if free allowance applies), Standard Key Vault with Azure RBAC, soft delete and purge protection. Single app container; HTTPS reverse proxy on the VM. Do not expose port 8080 publicly.
- Restrict PostgreSQL network access to the VM/private network; never open 5432 to the internet. Ensure the VM/container can reach Key Vault HTTPS and the VM managed identity endpoint (IMDS). Configure DNS, routing and vault firewall accordingly. The VM should be dedicated to the app: other code on that VM may also be able to use its identity.
- Enable a **system-assigned managed identity** on the VM. Grant it **Key Vault Secrets User** on the dedicated app vault (or an appropriately scoped secret assignment). Do not grant secret-write permissions or use a service principal client secret in the app. RBAC propagation may take time. A separate authorized operator provisions the database and writes its app password into Key Vault.
- Create database `skillpulse` and a non-server-admin `skillpulse_app` login with a strong unique password. As this application initializes its schema at startup, it needs ownership/DDL permissions in its dedicated schema; production should separate schema migrations and runtime privileges. Keep server-admin credentials separate and never grant the VM access to them. Store only the app database password as `postgres-password` in its dedicated vault. Use the portal or a secure secret provisioning workflow; do not enter plaintext in shell history, Git, CI logs, Docker build args or Terraform variables/state. Marking a Terraform value `sensitive` alone does not keep it out of state. Protect remote state and keep it out of Git.

## Azure runtime configuration

Use the application image alone (not the local Compose `db` service). On the VM copy `.env.azure.example` to `.env.azure`, substitute actual nonsecret values, and mount a trusted PostgreSQL CA bundle at the path in `DB_SSLROOTCERT`. Obtain the current trusted root certificates from Microsoft's certificate guidance; do not pin intermediate or leaf certs, disable verification or use the example hostname in production. See:
- https://learn.microsoft.com/en-us/azure/postgresql/security/security-tls-how-to-connect
- https://learn.microsoft.com/en-us/azure/key-vault/general/tutorial-python-virtual-machine

Example only, after the image, database, identity and certificate bundle are ready:

```sh
docker run -d --name skillpulse --restart unless-stopped \
  --env-file .env.azure \
  --mount type=bind,src=/opt/skillpulse/certs/azure-postgres-root.pem,dst=/run/certs/azure-postgres-root.pem,readonly \
  -p 127.0.0.1:8080:8080 \
  YOUR_REGISTRY/skillpulse:3.1
```

The mode is explicit (`SKILLPULSE_ENV=azure`). `KEY_VAULT_URL`, `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_SSLROOTCERT` are required. `DB_PASSWORD_SECRET_NAME` defaults to `postgres-password`; port 5432 is required. `SKILLPULSE_SECURE_COOKIE=1` and `SKILLPULSE_PUBLIC_URL=https://...` are required. Do not include `SKILLPULSE_DATABASE_URL`, `POSTGRES_PASSWORD`, `DB_PASSWORD`, `PGPASSWORD` or `PGPASSFILE` in this environment. The local `.env` and local Compose configuration must remain separate. The app accepts only Azure public cloud vault and PostgreSQL FQDNs. It retrieves the secret via `ManagedIdentityCredential` and passes it directly as a psycopg keyword argument; TLS mode is fixed to `verify-full`. Failure to read the vault, invalid config or a failed DB connection prevents startup, without a SQLite or local password fallback. Raw connection exceptions are not shown to HTTP clients. No DB password is returned by the health endpoint.

The password is cached in process memory; for rotation, coordinate changing the PostgreSQL role password and the Key Vault secret, then restart the application. Existing connections and the cached value do not automatically refresh. Do not print the retrieved secret or enable verbose HTTP SDK logging. The secret is protected at rest in Key Vault, but necessarily exists in app process memory during use.

Provision the HTTPS reverse proxy and firewall before public exposure. Check health from the VM with `curl -fsS http://127.0.0.1:8080/api/health` (expect `version: 3.1`, `database: postgresql`), then check HTTPS externally. Create a real application admin interactively with `docker exec -it skillpulse python app.py --create-admin admin@example.com` using a unique password. Azure mode prohibits `--demo`. Use fictional/synthetic data only for the capstone. Verify actual login, access controls, TLS certificate/hostname checks, database persistence, failure behaviour, and restore before opening access. A live Azure test is required; offline mocks are not proof of Azure RBAC or networking.

## Local environment and next steps

Local Compose still uses the existing `.env`, PostgreSQL volume and port 8080. No Azure SDK network calls are needed locally. Do not change the password of an initialized local volume unless rotating it in PostgreSQL too. Do not use `docker compose down -v` on your own database.

The application uses a single Python process, in-process notifications and rate limiting, and serialized writes. It is a small capstone demo, not a production-hardened horizontally scaled service. Before cloud deployment confirm the student subscription and design/provision Terraform infrastructure; add OIDC, image version tags, monitoring, backup and restore, and an HTTPS ingress. Do not confuse application RBAC with Azure resource RBAC. Remove unused resources after the demo.
