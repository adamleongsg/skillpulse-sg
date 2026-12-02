# SkillPulse SG v3.2 — Azure Deployment Guide

This guide replaces the earlier v3.1 planning overview with the deployed v3.2 configuration and a controlled release procedure. It is intended for the authorised cloud operator; contributors can develop locally without an Azure account (see [README](../README.md)).

## 1. Current deployment

| Item | Configuration |
| --- | --- |
| Subscription | Azure for Students |
| Region / resource group | East Asia / `rg-skillpulse-dev` (Terraform configuration) |
| VM | `vm-skillpulse-dev`, Ubuntu 24.04 LTS, x86_64 |
| Registry | `acrspdev12a66522db31.azurecr.io` |
| Application container | `skillpulse-app` |
| Release | `3.2-d5334ac`, merged PR #4 |
| Image digest | `sha256:7b9531316764f6edbab0b4a0b9db2a944cdf0d6ba0403c8593aa936610138564` |
| Database | Azure PostgreSQL Flexible Server 16; database/schema `skillpulse`; app login `skillpulse_app` |
| Public URL | [https://skillpulse.adamleong.sg](https://skillpulse.adamleong.sg) |
| Reverse proxy | Nginx HTTPS; app published only at `127.0.0.1:8080` |
| Release process | Automated CI, locally built and scanned image, manual CD |

See [cloud architecture](../docs/CLOUD-ARCHITECTURE.md) for the diagram and design rationale. The release was activated and verified on 2 December 2026. This is a capstone deployment, not a highly available production service.

## 2. Infrastructure and access

Infrastructure definitions and stage-specific instructions are in [Terraform foundation](terraform/foundation/README.md), including [database](terraform/foundation/README-DATABASE.md), [ACR](terraform/foundation/README-ACR.md), [VM](terraform/foundation/README-VM.md), [Key Vault](terraform/foundation/README-KEYVAULT.md) and [private vault connectivity](terraform/foundation/README-VAULT-PRIVATE.md).

Those stage guides describe historical provisioning steps, not instructions to repeat against an existing environment. Use the original state and authorised student subscription, review current Terraform configuration and plan before any change, and do not apply old plans. Preserve database `prevent_destroy` protections. Verify actual subscription, quota, policy, credits and costs; free allowances are conditional and budget alerts are not spending caps. Protect state, plans and administrator credentials outside Git. Do not use the company subscription.

- Use dedicated VNet app and PostgreSQL delegated subnets, NSG rules, public VM IP and private DNS. Never expose the database or application port 8080 publicly.
- PostgreSQL uses private access, port 5432 and TLS hostname verification. The VM reaches Key Vault through a private endpoint in the app subnet and VNet-linked private DNS.
- VM system-assigned Managed Identity has `AcrPull` and `Key Vault Secrets User`. Registry publishing is separately authorised. Do not enable anonymous pulls, ACR admin credentials, or vault secret-write access for the application.
- Keep the PostgreSQL server-admin account separate. The application login owns its dedicated schema and has the DDL privileges needed for startup migrations. Separating runtime and migration privileges is a future improvement.
- ACR's network endpoint is public-network-enabled in the saved Terraform configuration, with authenticated access; it is not an ACR private endpoint.
- The VM is dedicated to this workload; other code running on it may be able to use its identity. SSH requires the authorised private key and source network; verify the SSH host key rather than disabling host-key checking.

## 3. Azure runtime configuration

Run only the application image on Azure (not the local Compose database). Start with [`.env.azure.example`](../.env.azure.example) for a new host and supply real nonsecret resource values. The existing host uses `/opt/skillpulse/.env.azure`, owned by root with mode `600`. Preserve the existing configuration during release updates.

| Variable | Purpose / value |
| --- | --- |
| `SKILLPULSE_ENV` | `azure` |
| `KEY_VAULT_URL` | Actual vault HTTPS URL |
| `DB_PASSWORD_SECRET_NAME` | `postgres-password` |
| `DB_HOST` | Actual PostgreSQL server FQDN |
| `DB_PORT` | `5432` |
| `DB_NAME` / `DB_USER` | `skillpulse` / `skillpulse_app` |
| `DB_SSLROOTCERT` | `/run/certs/azure-postgres-root.pem` |
| `SKILLPULSE_SECURE_COOKIE` | `1` |
| `SKILLPULSE_PUBLIC_URL` | `https://skillpulse.adamleong.sg/` |

Mount the trusted PostgreSQL CA bundle from `/opt/skillpulse/certs/azure-postgres-root.pem` read-only. Preserve the existing trusted-proxy configuration and validate it against the actual Docker bridge and Nginx settings. Only trust the actual reverse proxy. The CA bundle must be maintained using [Microsoft TLS guidance](https://learn.microsoft.com/en-us/azure/postgresql/security/security-tls-how-to-connect).

Do not set `SKILLPULSE_DATABASE_URL`, `POSTGRES_PASSWORD`, `DB_PASSWORD`, `PGPASSWORD` or `PGPASSFILE` in the Azure application environment. The app retrieves its database password through `ManagedIdentityCredential` and uses psycopg with `sslmode=verify-full`. Invalid configuration, a failed vault read or a failed database connection prevents startup; no SQLite fallback is allowed. The password is cached in process memory: coordinate password rotation in PostgreSQL and Key Vault, then restart the app. Do not print credentials or use verbose SDK logging. Keep secrets, private keys, database dumps and Terraform state out of Git.

## 4. Release preparation and deployment

### On the development workstation

1. Verify the approved commit on `main` and passing [CI checks](https://github.com/adamleongsg/skillpulse-sg/actions), including PostgreSQL and Docker integration checks. Validate the affected user workflows.
2. Build a Linux AMD64 image from the approved commit only. Exclude untracked files, local data, credentials and infrastructure state. Tag the image with version and short commit; include OCI version/revision labels.
3. Run Docker Scout, review and document remaining vulnerabilities, then authenticate to ACR as the authorised publishing operator and push the approved image. Record its registry SHA256 digest. Do not deploy `latest`.

### On the Azure VM

Authenticate using the existing authorised SSH access. Confirm disk/memory, current container health and configuration, original volume, PostgreSQL migration permissions and the intended release digest. Pull the new image before stopping the current app. If registry authentication has expired, the authorised operator can renew the VM identity token:

```bash
az login --identity --allow-no-subscriptions --output none
acr="acrspdev12a66522db31"
registry="$acr.azurecr.io"
set -o pipefail
az acr login --name "$acr" --expose-token --query accessToken -o tsv |
  sudo docker login "$registry" --username 00000000-0000-0000-0000-000000000000 --password-stdin
```

Stop on authentication errors. The CLI returns an ACR refresh token that Docker exchanges for registry access; do not print or save tokens in project files. Pull and inspect the approved image by digest (set `release_image` to the full verified registry image reference first).

```bash
sudo docker pull "$release_image"
sudo docker image inspect "$release_image" \
  --format 'OS={{.Os}} Architecture={{.Architecture}} User={{.Config.User}}'
```

### Database backup and controlled cutover

- Notify users, review startup migration compatibility and create a pre-deployment logical backup of schema `skillpulse`. Use the authorised database connection with TLS `verify-full`; obtain the password securely from Key Vault using the VM identity, never from committed files or command-line arguments.
- Stop user writes by stopping the old application, then take the final backup before starting the new release. Ensure no other writer is active. Use `pg_dump --format=custom --schema=skillpulse` and store dumps under `/var/backups/skillpulse/` (root-only directory `700`, files `600`).
- Validate nonzero size, expected table data entries with `pg_restore --list`, archive readability with `pg_restore --file=/dev/null`, and record SHA256. Archive validation is not a restore test; periodically rehearse restoration to a separate isolated database.
- Keep the old container and image; rename the stopped container to a unique rollback name before creating the replacement with the active name. Retain the original `/app/data` volume. Do not start two writers simultaneously or run `docker system prune` during the release.
- If backup validation fails, abort the cutover and recover the original application before any new migration starts. If new startup has been attempted, inspect logs, schema and writes before considering rollback.

The following is a **configuration reference**, not an unconditional deployment command. It assumes the old container is safely stopped and renamed, the final backup is verified, `release_image` is the approved digest reference, and `data_volume` is the existing volume name obtained from the old container's mount configuration. Never substitute an empty or new volume unintentionally.

```bash
sudo docker run -d --name skillpulse-app --restart unless-stopped \
  --memory=384m --memory-swap=512m --pids-limit=128 \
  --cap-drop ALL --security-opt no-new-privileges \
  --log-driver=json-file --log-opt max-size=10m --log-opt max-file=3 \
  --env-file /opt/skillpulse/.env.azure \
  --mount "type=volume,src=$data_volume,dst=/app/data" \
  --mount type=bind,src=/opt/skillpulse/certs/azure-postgres-root.pem,dst=/run/certs/azure-postgres-root.pem,readonly \
  -p 127.0.0.1:8080:8080 "$release_image"
```

The v3.2 release used stop-and-replace because the VM has limited memory. Nginx handles HTTPS separately; existing certificate renewal and firewall rules must remain operational. No Terraform apply was needed for this application-only release.

## 5. Post-deployment verification

```bash
sudo docker ps
sudo docker logs --tail 80 skillpulse-app
curl -fsS http://127.0.0.1:8080/api/health
curl -fsS https://skillpulse.adamleong.sg/api/health
sudo docker inspect skillpulse-app \
  --format 'Running={{.State.Running}} Health={{.State.Health.Status}} Restarts={{.RestartCount}} OOMKilled={{.State.OOMKilled}}'
```

Expect health status `ok`, version `3.2` for this release, database `postgresql`, and container health `healthy`. Check that additive migrations exist (`skillpulse.rfqs.description` as non-null text, and `skillpulse.talent_invitations`), verify business records and exercise all four roles using authorised synthetic test data. Health alone is not evidence of functional correctness.

An administrator can be created interactively if required: `sudo docker exec -it skillpulse-app python app.py --create-admin admin@example.com` (replace the example email and choose a unique strong password). Azure mode prohibits `--demo`. Do not provision public demo credentials in this guide.

## 6. Recovery and operational limits

Do not blindly restart the old application or restore a backup after the new version has accepted writes: newer features may not be understood by the old application, and restoring the snapshot can lose post-deployment data. Stop writes, inspect the migration state and data, and review compatibility and recovery with the operator. Restore rehearsal should target an isolated database, never overwrite the live database as a routine test. Retain backup archives and the prior image/container until the release is accepted; consider protected off-host backup storage and retention policy.

The single Python process uses in-process notifications/rate limits and serialized writes. There is no claim of high availability, autoscaling, fully automated CD or a complete disaster recovery solution. Review resource costs, certificate renewal, patching, backup retention and monitoring; remove unused resources only after an approved backup and teardown review.

## 7. Release evidence (2 December 2026)

| Check | Recorded outcome |
| --- | --- |
| Image build, ACR push/pull and digest | Verified |
| Online and final pre-migration backup | Successful; 11 expected table data entries verified |
| Database migration | Both expected changes confirmed |
| Internal and public HTTPS health | `ok`, `3.2`, `postgresql` |
| Active container | Healthy; 0 restarts; not OOM-killed |
| Prior v3.1 container | Retained, stopped |
| Docker Scout | 0 Critical, 0 High, 1 Medium, 27 Low, 1 Unspecified at scan time; residual risk remains |
| Final CI / UAT / restore evidence | Not supplied in the deployment record; not claimed as passed |

This record is based on the supplied deployment outputs and saved configuration, not a new live infrastructure audit. The release guide is not a fresh end-to-end deployment rehearsal. See [README](../README.md) for local setup and testing.
