# Azure deployment notes — planning guide

This guide is intentionally not a claim of a completed deployment. Confirm your bootcamp subscription, region, budget and cloud service requirements before provisioning resources.

## Recommended capstone progression

1. Run the app locally and demonstrate all four accounts. Push the project to a private GitHub repository and confirm CI passes.
2. Build and test the Docker image. Create an Azure Container Registry and push a version-tagged image.
3. Use a single-instance Azure Linux container host, such as Azure App Service for Containers configured with persistent storage, or a Linux VM with Docker and a persistent data disk. For App Service, configure the container port as 8080 according to its selected container model, configure an appropriate durable database path, and validate write permission and SQLite locking behaviour. Do not use ephemeral container storage for the database. Prefer a Linux VM with a durable local filesystem if the storage mount does not reliably support SQLite locking.
4. Set `HOST=0.0.0.0`, `PORT=8080`, `SKILLPULSE_SECURE_COOKIE=1`, `SKILLPULSE_PUBLIC_URL=https://<your-app-host>/` and `SKILLPULSE_DB_PATH` to the durable storage path. Require HTTPS at the reverse proxy or platform ingress; do not expose an unencrypted backend port to the public internet. Restrict access to the administrative shell.
5. Provision an administrator using `python app.py --create-admin <your-admin-email>` in a trusted administrative shell against the persistent database. Do not provision demo accounts on the public deployment. Confirm the database path matches the server's path.
6. Check `/api/health` from the deployed HTTPS endpoint, then test signup, admin approval, sign-in and the role/ownership flows with synthetic accounts. Verify that a restart does not erase user data. Check SSE proxy timeout/buffering behavior.
7. Collect logs and metrics using Azure Monitor/Application Insights or VM/container logging. Configure budgets, alerts, restricted management access, scheduled backups, restore tests and secrets management for any future service credentials.
8. After choosing the precise Azure architecture, implement Terraform and GitHub Actions CD using workload identity federation rather than long-lived Azure credentials. Validate the plan in a non-production subscription before applying.

## Scale boundary

This version uses a single Python process, SQLite and an in-memory event bus. Do not deploy multiple replicas pointing at an unverified shared SQLite network mount. A later release should use Azure Database for PostgreSQL, a production application server, shared session storage and distributed event/rate-limit mechanisms.

## Cost and cleanup

Cloud resources may incur charges. Use your team's approved subscription, check service pricing before provisioning, and delete unused resources after the demonstration. This guide does not create resources or use your cloud credentials.
