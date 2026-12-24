# SkillPulse SG v3.2 — Legacy VM-Based Azure Deployment Guide

> **Historical reference:** This guide describes the original virtual machine (VM)-based deployment, which has been retired. For the current Azure App Service architecture, see the [Azure Cloud Architecture](../docs/CLOUD-ARCHITECTURE.md). To create a new isolated DEV environment, use the [New Collaborator Onboarding Guide](../docs/collaborator-onboarding.md). To learn how the project migrated from VM to App Service, follow the [App Service Migration Guide](../docs/app-service-migration/README.md). Do not follow the VM deployment instructions against current production resources.

Deploy SkillPulse SG to your own Azure environment using Terraform, Docker, Azure PostgreSQL and Key Vault. This guide assumes a fresh installation. Choose your own Azure subscription, region, resource sizes and hostname. This guide uses the updated, configurable Terraform foundation in this repository.

[Current cloud architecture](../docs/CLOUD-ARCHITECTURE.md) · [Local development](../README.md) · [User guide](../docs/USER-GUIDE.md)

## 1. Prerequisites

Install Git, PowerShell 7.4+, Azure CLI, Terraform 1.11–1.x, OpenSSH and Docker with Linux container support on your workstation. Docker Scout is optional for vulnerability scanning. Your Azure account must be authorised to create resources and assign roles. Have an SSH key passphrase, two different database passwords and a certificate contact email ready. A custom domain is optional.

**PowerShell** commands run on your workstation. **Bash** commands run on the Ubuntu VM after SSH login. Keep both terminals open, execute the steps in order and stop if a command fails.

## 2. Clone the project and sign in to Azure

**Workstation — PowerShell**

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
git clone https://github.com/adamleongsg/skillpulse-sg.git
cd skillpulse-sg
$repo = (Get-Location).Path

az login
az account list -o table
az account set --subscription (Read-Host 'Your subscription ID')
$subscription = az account show --query id -o tsv
$tenant = az account show --query tenantId -o tsv
az account show -o table

foreach ($p in 'Microsoft.Compute','Microsoft.Network','Microsoft.Storage',
    'Microsoft.ContainerRegistry','Microsoft.DBforPostgreSQL','Microsoft.KeyVault') {
    az provider register --namespace $p --wait
}
```

Use a clean checkout containing the updated Terraform foundation. Each separate installation needs its own Terraform state and deployment name. The commands assume Azure public cloud and an interactive user with resource-creation and role-assignment permissions.

## 3. Provision Azure resources with Terraform

The supplied foundation creates the resource group, VNet, subnets, NSG, VM, ACR, PostgreSQL Flexible Server, Key Vault, private endpoint, private DNS and managed identity permissions.

### Configure deployment settings

```powershell
$key = Join-Path $HOME '.ssh/skillpulse-azure'
New-Item -ItemType Directory -Force (Split-Path $key) | Out-Null
if (-not (Test-Path $key)) { ssh-keygen -t rsa -b 4096 -f $key }
cd "$repo/infra/terraform/foundation"
Copy-Item deployment.tfvars.example deployment.tfvars
```

Edit `deployment.tfvars` in your editor. Choose your `location`, `deployment_name`, VM and database settings. The values in the example are optional starting points; choose supported x86-64 Trusted Launch VM and PostgreSQL 16 SKUs. `postgres_zone = null` lets Azure select a zone. Keep a separate state per deployment and use a unique deployment name in the same subscription. Do not put passwords in this file.

If necessary, review available sizes with `az vm list-skus --location <region> --resource-type virtualMachines -o table` and `az postgres flexible-server list-skus --location <region> -o table` (replace `<region>`). The configuration uses a dedicated VNet with a fixed private address layout.

### Create the resources

```powershell
$env:TF_VAR_subscription_id = $subscription
$env:TF_VAR_tenant_id = $tenant
$parts = (Get-Content "$key.pub" -Raw).Trim() -split '\s+'
$env:TF_VAR_vm_ssh_public_key = "$($parts[0]) $($parts[1])"
$ip = Read-Host 'Your public IPv4 address (without /32)'
$env:TF_VAR_vm_ssh_source_cidr = "$ip/32"

terraform init -lockfile=readonly
terraform validate
$secret = Read-Host 'PostgreSQL server administrator password' -AsSecureString
try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new('', $secret).Password
    terraform apply -var-file=deployment.tfvars
} finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $secret.Dispose()
}
```

Review the plan before approving. A fresh deployment should only add resources. Keep the original state; never commit state, plans, passwords or private keys. The historical `plan-*.ps1` scripts are not needed. If a resource fails, retain the state and fix the error before retrying.

```powershell
$rg = terraform output -raw resource_group_name
$vm = terraform output -raw vm_name
$vmIP = terraform output -raw vm_public_ip
$acr = terraform output -raw acr_name
$registry = terraform output -raw acr_login_server
terraform output

# New registry only: match the AcrPush/AcrPull assignments in this foundation.
az acr update -n $acr -g $rg --role-assignment-mode rbac --output none
az acr show -n $acr -g $rg --query '{Name:name,Mode:roleAssignmentMode,Admin:adminUserEnabled}' -o table
```

The pinned AzureRM provider does not manage this registry permission-mode field. The CLI step selects registry-level RBAC for the dedicated new registry. Do not switch permission mode on an existing shared registry. If Azure policy prohibits this mode, stop and have the cloud administrator adapt the role assignments. Allow time for new RBAC assignments to propagate before the next step.

## 4. Build and push the Docker image

**Workstation — PowerShell**

```powershell
cd $repo
$tag = "3.2-$(git rev-parse --short HEAD)"
$image = "$registry/skillpulse:$tag"
docker build --platform linux/amd64 `
    --label "org.opencontainers.image.version=3.2" `
    --label "org.opencontainers.image.revision=$(git rev-parse HEAD)" `
    -t $image .
# Optional if Docker Scout is installed:
docker scout cves $image
```

Build from the clean application checkout; the `.dockerignore` excludes infrastructure, local data and environment files. Review the vulnerability findings (if scanned) and the project's test results before pushing. If authentication fails after provisioning, wait for RBAC propagation and sign in again; do not enable registry admin credentials.

```powershell
az acr login --name $acr
docker push $image
$digest = az acr repository show --name $acr --image "skillpulse:$tag" --query digest -o tsv
if ($digest -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Invalid image digest' }
$releaseImage = "$registry/skillpulse@$digest"
$releaseImage
$subscription
$tenant
```

Save the image reference and resource outputs for Step 5.

## 5. Prepare the Azure VM

**Workstation — PowerShell**

```powershell
az vm run-command invoke -g $rg -n $vm --command-id RunShellScript `
    --scripts 'for f in /etc/ssh/ssh_host_*_key.pub; do ssh-keygen -lf "$f"; done' `
    --query 'value[0].message' -o tsv
ssh -i $key -o IdentitiesOnly=yes "skillpulseops@$vmIP"
```

Verify the SSH fingerprint against the Azure command output before accepting it.

**Azure VM — Bash**

```bash
sudo apt-get update
sudo apt-get install -y docker.io nginx postgresql-client-16 ca-certificates curl gnupg certbot python3-certbot-nginx
sudo systemctl enable --now docker nginx
```

Install Azure CLI on Ubuntu using the [official installation script](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-linux):

```bash
installer=$(mktemp)
curl -fsSL https://aka.ms/InstallAzureCLIDeb -o "$installer"
# Review the downloaded Microsoft script before running it.
less "$installer"
sudo bash "$installer"
rm -f "$installer"
az version
```

Enter the values from your Terraform and image outputs:

```bash
read -rp 'Subscription ID: ' subscription
read -rp 'Tenant ID: ' tenant
read -rp 'ACR name: ' acr
read -rp 'ACR login server (acr_login_server): ' registry
read -rp 'PostgreSQL FQDN (postgres_fqdn): ' db_host
read -rp 'Key Vault name (key_vault_name): ' vault
read -rp 'Key Vault URL (key_vault_uri): ' vault_url
read -rp 'Full image reference including digest: ' release_image
[[ "$release_image" == "$registry/skillpulse@sha256:"* ]] || { echo "Invalid image reference"; exit 1; }
read -rp 'Public hostname (custom domain or vm_public_fqdn): ' domain

getent ahostsv4 "$db_host"
getent ahostsv4 "$vault.vault.azure.net"
sudo install -d -m 0755 /opt/skillpulse/certs
sudo install -m 0644 /etc/ssl/certs/ca-certificates.crt /opt/skillpulse/certs/azure-postgres-root.pem
```

The database and vault must resolve to private addresses. The CA bundle must contain the current trusted roots required by [Azure PostgreSQL TLS guidance](https://learn.microsoft.com/en-us/azure/postgresql/security/security-tls-how-to-connect). Never disable certificate verification. Enter a valid DNS hostname without `https://` or a path.

## 6. Configure PostgreSQL and Key Vault

### Create the application database user

Terraform creates the `skillpulse` database and `skillpulse_admin` server administrator. Create the separate application login and schema once.

```bash
export PGSSLMODE=verify-full
export PGSSLROOTCERT=/opt/skillpulse/certs/azure-postgres-root.pem
psql -X -v ON_ERROR_STOP=1 -h "$db_host" -U skillpulse_admin -d skillpulse -W
```

Enter the server administrator password. At the `psql` prompt, execute:

```sql
CREATE ROLE skillpulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
\password skillpulse_app
GRANT CONNECT ON DATABASE skillpulse TO skillpulse_app;
GRANT skillpulse_app TO skillpulse_admin WITH SET TRUE;
CREATE SCHEMA skillpulse AUTHORIZATION skillpulse_app;
ALTER ROLE skillpulse_app IN DATABASE skillpulse SET search_path TO skillpulse, pg_temp;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE skillpulse_app FROM skillpulse_admin;
\q
```

When `\password` prompts, enter a separate application database password. Verify that the login can create tables in its schema:

```bash
psql -X -h "$db_host" -U skillpulse_app -d skillpulse -W \
  -c "SELECT current_schema(), has_schema_privilege(current_schema(),'CREATE');"
```

Expect `skillpulse` and `t`.

### Store the application password in Key Vault

Run the following on the VM using the same authorised operator who provisioned Terraform. The temporary login uses private network access to the vault, then removes its credentials. If your organisation prohibits operator sign-in on a VM, use an authorised private-network administration host instead.

```bash
(
  set -euo pipefail
  set +x
  umask 077
  tmp=$(mktemp -d /dev/shm/skillpulse.XXXXXXXX)
  export AZURE_CONFIG_DIR="$tmp/azure"
  trap 'az logout >/dev/null 2>&1 || true; rm -rf -- "$tmp"' EXIT
  az login --use-device-code --tenant "$tenant" --output none
  az account set --subscription "$subscription"
  read -rsp 'Application database password: ' password; echo
  test -n "$password"
  printf '%s' "$password" > "$tmp/password"
  unset password
  az keyvault secret set --vault-name "$vault" --name postgres-password \
    --file "$tmp/password" --encoding utf-8 --output none
)

az login --identity --allow-no-subscriptions --output none
az keyvault secret show --vault-name "$vault" --name postgres-password \
  --query '{Id:id,Enabled:attributes.enabled}' -o table
```

Use the exact password set for `skillpulse_app`, not the server administrator password. If vault access returns Forbidden, wait for RBAC propagation and repeat the failed check; verify private DNS and the assigned roles. Do not display the secret value.

## 7. Configure DNS and HTTPS

Use the VM's Azure public FQDN, or create a DNS A record for your own hostname pointing to the VM public IP (a CNAME to the Azure FQDN also works). If using Cloudflare, select **DNS only**. Confirm the hostname resolves to your VM before requesting a certificate.

**Azure VM — Bash**

```bash
[[ "$domain" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*[a-zA-Z0-9]$ ]] || { echo "Invalid hostname"; exit 1; }
sudo rm -f /etc/nginx/sites-enabled/default
sudo tee /etc/nginx/sites-available/skillpulse >/dev/null <<NGINX
server {
    listen 80;
    server_name $domain;
    client_max_body_size 2000000;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header Connection "";
        proxy_buffering off;
        proxy_read_timeout 120s;
    }
}
NGINX
sudo ln -sfn /etc/nginx/sites-available/skillpulse /etc/nginx/sites-enabled/skillpulse
sudo nginx -t && sudo systemctl reload nginx

sudo certbot --nginx --redirect -d "$domain"
sudo systemctl enable --now certbot.timer
sudo certbot renew --dry-run
```

Follow Certbot's prompts for your email and terms. If the Azure hostname cannot receive a certificate, use an owned custom hostname instead and update the Nginx configuration and `domain` before retrying. A 502 response is normal until the app starts. Keep inbound port 80 available for HTTP validation/renewal and 443 for HTTPS; do not expose port 8080. Do not use HTTP for application login.

## 8. Deploy SkillPulse SG

### Pull the image with managed identity

```bash
az login --identity --allow-no-subscriptions --output none
set -o pipefail
az acr login --name "$acr" --expose-token --query accessToken -o tsv | \
  sudo docker login "$registry" --username 00000000-0000-0000-0000-000000000000 --password-stdin
sudo docker pull "$release_image"
sudo docker logout "$registry"
```

### Configure the application

```bash
proxy_ip=$(sudo docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
sudo install -m 0600 /dev/null /opt/skillpulse/.env.azure
sudo tee /opt/skillpulse/.env.azure >/dev/null <<ENV
SKILLPULSE_ENV=azure
KEY_VAULT_URL=$vault_url
DB_PASSWORD_SECRET_NAME=postgres-password
DB_HOST=$db_host
DB_PORT=5432
DB_NAME=skillpulse
DB_USER=skillpulse_app
DB_SSLROOTCERT=/run/certs/azure-postgres-root.pem
SKILLPULSE_SECURE_COOKIE=1
SKILLPULSE_PUBLIC_URL=https://$domain/
SKILLPULSE_TRUSTED_PROXY_IP=$proxy_ip
ENV
```

Use the actual Docker bridge gateway only when Nginx is the trusted proxy on the dedicated VM. Verify the proxy peer after startup. The environment file contains no database password: the app retrieves it from Key Vault. Do not add `SKILLPULSE_DATABASE_URL`, `DB_PASSWORD`, `POSTGRES_PASSWORD`, `PGPASSWORD` or `PGPASSFILE` in Azure mode.

### Start the container

```bash
sudo docker volume create skillpulse-data
sudo docker run -d --name skillpulse-app --restart unless-stopped \
  --network bridge --memory=384m --memory-swap=512m --pids-limit=128 \
  --cap-drop ALL --security-opt no-new-privileges \
  --log-driver=json-file --log-opt max-size=10m --log-opt max-file=3 \
  --env-file /opt/skillpulse/.env.azure \
  --mount type=volume,src=skillpulse-data,dst=/app/data \
  --mount type=bind,src=/opt/skillpulse/certs/azure-postgres-root.pem,dst=/run/certs/azure-postgres-root.pem,readonly \
  -p 127.0.0.1:8080:8080 "$release_image"
```

Adjust container resource limits if needed. The app creates the required PostgreSQL tables automatically. If startup fails, inspect `sudo docker logs --tail 80 skillpulse-app` before retrying. Keep port 8080 private and retain the data volume for future updates.

## 9. Verify and create an administrator

```bash
sudo docker ps
sudo docker logs --tail 80 skillpulse-app
curl -fsS http://127.0.0.1:8080/api/health; echo
curl -fsS "https://$domain/api/health"; echo
```

Expected result (both endpoints):

```json
{"status":"ok","version":"3.2","database":"postgresql"}
```

Wait for the container status to become `healthy`. Create your own administrator:

```bash
read -rp 'Administrator email: ' admin_email
sudo docker exec -it skillpulse-app python app.py --create-admin "$admin_email"
```

Enter a unique strong password when prompted. Open `https://` followed by your hostname in a browser. Register Candidate, Employer and Vendor accounts, approve business accounts as Admin, and test their functions using the [User Guide](../docs/USER-GUIDE.md). Verify role restrictions, HTTPS and persistent data by creating a test record, restarting the container and checking that the record remains. Test with synthetic data only. Do not use `--demo` in Azure mode.

## 10. Future updates and maintenance

For new application releases, build and scan the approved code, push and pull the new image by digest, stop application writes, take and validate a database backup, then replace the container using the same environment file and volume. Retain the old image and stopped container until verification succeeds. Check migration compatibility before rollback; never restore a backup blindly over newer records.

For a logical backup, run `pg_dump -h "$db_host" -U skillpulse_app -d skillpulse -W --format=custom --schema=skillpulse -f backup.dump` with the TLS settings from Step 6, in a protected directory with `umask 077`. Save archives to a protected directory, verify with `pg_restore --list` and rehearse restores in an isolated database. Maintain off-host backups, patch dependencies and renew TLS certificates. Do not commit credentials, database dumps or Terraform state.

If deployment fails, check the container logs, private DNS, managed identity roles, database permissions, Nginx configuration and the HTTPS hostname. Use the original Terraform state when changing infrastructure.

**Validation note:** The configuration is adapted from the verified v3.2 runtime and existing Terraform foundation. Terraform provider validation, a fresh Azure deployment and end-to-end testing are required to confirm this procedure in a new environment.
