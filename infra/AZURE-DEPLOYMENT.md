# Azure PostgreSQL deployment — planning guide (SkillPulse SG 3.0)

No resources are provisioned by this repository. First sign in to the intended **Azure for Students** account and confirm subscription, remaining credits, free-service eligibility, region restrictions and quotas. Do not use the existing company subscription by accident. The advertised PostgreSQL free allowance is limited to eligible new customers and eligible B1ms compute, storage and backup usage for 12 months; verify your specific subscription in the portal. See https://azure.microsoft.com/en-us/free/students/.

## Intended configuration

- Dedicated resource group `rg-skillpulse-dev`; choose a region permitted by the student subscription.
- PostgreSQL Flexible Server, PostgreSQL 16, Burstable B1ms, 32 GiB storage; no HA or geo-redundant backup for the development demo. Review price and free eligibility before creating anything. Set a budget/alerts where supported; alerts do not automatically stop charges.
- Single application container on an Azure VM or supported container host. ACR or another private image registry if permitted and affordable. Do not expose the Python port 8080 directly to the internet; use HTTPS ingress/reverse proxy.
- Restrict database networking to the app host/private network. Never enable unrestricted public access to 5432. If temporary public access is needed for setup, allow only the required public client IP and remove that rule afterwards.
- Create a dedicated database `skillpulse` and a non-server-admin application login with permission to create the app's tables in that database. For production, separate schema migration privileges from runtime privileges. Use a strong independent password. Keep database credentials out of Git, Docker images and workflow logs.
- Set the following **runtime** environment variables through a trusted secret store/host configuration. Example only (replace placeholders, URL-encode credentials):

```text
HOST=0.0.0.0
PORT=8080
SKILLPULSE_SECURE_COOKIE=1
SKILLPULSE_PUBLIC_URL=https://your-app-host/
SKILLPULSE_DATABASE_URL=postgresql://app_user:URL_ENCODED_PASSWORD@your-server.postgres.database.azure.com:5432/skillpulse?sslmode=verify-full&sslrootcert=/path/to/trusted-ca.pem
```

Use Microsoft's current PostgreSQL certificate guidance and mount the trusted CA certificate at the stated path in the app container. Do not disable certificate verification. For Azure use the application image alone, not the local Compose `db` service. `/api/health` must return `database: postgresql`, otherwise do not proceed. Startup initializes tables; use `python app.py --create-admin admin@example.com` in the trusted app environment to create an administrator without demo data. Use separate secrets and synthetic test accounts. Verify sign-in, RBAC, data persistence, SSL and backups before opening the app to assessors.

## Scope and next steps

Terraform resource definitions and CD are intentionally deferred until student-account eligibility, region and budget are confirmed. Add workload identity federation, image version tags, HTTPS, monitoring, backups and restore testing in that stage. This app retains an in-process event bus and rate limiter, a single process, and serialized writes; it is suitable for a small capstone demo, not production or horizontal scaling. Remove unused resources after the demo.
