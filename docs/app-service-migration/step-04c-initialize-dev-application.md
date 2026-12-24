# Step 4 (continued) — Container and Application Initialization (4.22–4.29)

[← Previous: Step 4 (continued)](step-04b-backend-and-dev-deployment.md) | [Table of Contents](README.md) | [Next: Step 5 →](step-05-multi-environment-cicd.md)

**In this chapter**

- [Step 4.22 — Build the SkillPulse Docker Image](#step-422--build-the-skillpulse-docker-image)
- [Step 4.23 — Push the SkillPulse Docker Image to Azure Container Registry](#step-423--push-the-skillpulse-docker-image-to-azure-container-registry)
- [Step 4.24 — Start Azure App Service in initialization mode](#step-424--start-azure-app-service-in-initialization-mode)
- [Step 4.25 — Verify private resource connectivity](#step-425--verify-private-resource-connectivity)
- [Step 4.26 — Initialize PostgreSQL and Key Vault](#step-426--initialize-postgresql-and-key-vault)
- [Step 4.27 — Start SkillPulse in normal application mode](#step-427--start-skillpulse-in-normal-application-mode)
- [Step 4.28 — Perform application smoke testing](#step-428--perform-application-smoke-testing)
- [Step 4.29 — Commit and push the App Service infrastructure configuration](#step-429--commit-and-push-the-app-service-infrastructure-configuration)

---

## Step 4.22 — Build the SkillPulse Docker Image

### 4.22.1 — Install and start Docker Desktop

If Docker Desktop is not installed, download it from:

[Docker Desktop for Windows — Official Installation Guide](https://docs.docker.com/desktop/setup/install/windows-install/)

During installation, use the WSL 2 backend where supported. Complete any required Windows or WSL setup and restart your computer if prompted.

After installation:

1. Open the Windows Start menu.
2. Search for **Docker Desktop**.
3. Launch Docker Desktop.
4. Wait until the Docker Engine is running.

![4.22.1 — Install and start Docker Desktop — reference image (original page 120)](../images/app-service-migration/page-120-image-01.png)

**Why do we need Docker Desktop?**

Docker Desktop provides the local container development environment on Windows, including the Docker CLI, Docker Engine and container build tools.

| **Component** | **Purpose** |
| --- | --- |
| Docker CLI | Sends commands to Docker Engine |
| Docker Engine | Builds and runs containers |
| Dockerfile | Defines how the application image is built |
| Docker Image | Packages the application and its dependencies |
| Docker Container | A running instance of the image |

We need Docker Desktop for local image building and testing. Once the image is deployed to Azure App Service, Azure manages the container runtime independently.

### 4.22.2 — Verify Docker is running

Open PowerShell and run:

```powershell
docker version
```

The output should contain both:

```text
Client:
...
Server:
...
```

Verify that Docker is using Linux containers:

```powershell
docker info --format '{{.OSType}}'
```

Expected output:

```text
linux
```

**Why?**

Having Docker installed does not necessarily mean the Docker Engine is running. We also need Linux container support because SkillPulse will be hosted on a Linux Azure App Service.

### 4.22.3 — Verify Azure container terminal support

Run:

```powershell
az webapp exec --help
```

**Why?**

We will later use this command to access the running App Service container and initialize PostgreSQL and Key Vault without creating an additional VM.

### 4.22.4 — Build the SkillPulse Docker image

Navigate to the project root:

```powershell
cd D:\Projects\SkillPulse_SG_2.0
```

Build the image:

```powershell
docker build `
    --platform linux/amd64 `
    -t skillpulse:adam-dev-initial `
    .
```

**Why?**

Docker reads our existing `Dockerfile` and packages the Python runtime, application code and required dependencies into a portable container image.

| **Argument** | **Purpose** |
| --- | --- |
| `--platform linux/amd64` | Targets the Azure Linux hosting architecture |
| `-t` | Assigns an image name and tag |
| `skillpulse:adam-dev-initial` | Identifies our initial development image |
| `.` | Uses the current project directory as the build context |

### 4.22.5 — Verify the Docker image

Run:

```powershell
docker image ls skillpulse
```

Expected result:

```text
REPOSITORY   TAG
skillpulse   adam-dev-initial
```

Verify the image architecture:

```powershell
docker image inspect skillpulse:adam-dev-initial `
    --format '{{.Os}}/{{.Architecture}}'
```

Expected output:

```text
linux/amd64
```

#### Deployment workflow

![Deployment workflow — reference image (original page 124)](../images/app-service-migration/page-124-image-01.png)

Once the image has been built successfully, we will proceed to **Step 4.23 — Push the SkillPulse Docker Image to Azure Container Registry**.

## Step 4.23 — Push the SkillPulse Docker Image to Azure Container Registry

### 4.23.1 — Retrieve the ACR configuration

From your project root, run:

```powershell
$acr = terraform -chdir=infra/terraform/app-service output -raw acr_name

$acrLoginServer = terraform -chdir=infra/terraform/app-service output -raw acr_login_server

$acr
$acrLoginServer
```

Expected output:

```text
acrspadamdevd5b4a7241873
acrspadamdevd5b4a7241873.azurecr.io
```

**Why?**

We retrieve the registry details directly from Terraform outputs instead of hardcoding them. This ensures that each team member pushes images to their own ACR.

### 4.23.2 — Authenticate to Azure Container Registry

```powershell
az acr login --name $acr
```

Expected output:

```text
Login Succeeded
```

**Why?**

Azure Container Registry is a private, authenticated image repository.

We previously assigned your Azure identity the `AcrPush` role. The `az acr login` command uses your Microsoft Entra ID authentication, so we do not need to enable the ACR administrator account or use a registry password.

### 4.23.3 — Tag the Docker image

```powershell
$imageTag = "adam-dev-initial"

$remoteImage = "${acrLoginServer}/skillpulse:${imageTag}"

docker tag skillpulse:adam-dev-initial $remoteImage

$remoteImage
```

Expected output:

```text
acrspadamdevd5b4a7241873.azurecr.io/skillpulse:adam-dev-initial
```

**Why?**

Tagging associates our local Docker image with the destination registry.

This does not create another full copy of the image. It gives the image an additional reference.

### 4.23.4 — Push the Docker image

```powershell
docker push $remoteImage
```

**Why?**

The image currently exists on your local computer. Azure App Service needs to retrieve it from Azure Container Registry.

![4.23.4 — Push the Docker image — reference image (original page 126)](../images/app-service-migration/page-126-image-01.png)

### 4.23.5 — Verify the uploaded image

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

Expected output:

```text
Result
----------------
adam-dev-initial
```

Finally, verify that the registry accepts the authentication tokens required by App Service's managed identity:

```powershell
az acr config authentication-as-arm show `
    --registry $acr `
    --output json
```

Expected output:

```text
{
  "status": "enabled"
}
```

**Why?**

Even with the correct `AcrPull` role, App Service must be able to authenticate to the registry using its managed identity.

## Step 4.24 — Start Azure App Service in initialization mode

Before starting SkillPulse normally, we need to create the PostgreSQL application user and store its password in Azure Key Vault.

We will temporarily start the existing SkillPulse container using Python's built-in HTTP server. This allows us to access the container terminal and communicate with private Azure resources without creating an additional administration VM or building a separate Docker image.

### Step 4.24.1 — Open the Terraform directory

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service
```

**Why:** This directory contains the Terraform configuration for our new App Service infrastructure.

### Step 4.24.2 — Define the initialization mode variable

Open `variables.tf`:

```powershell
code variables.tf
```

Add the following variable if it does not already exist:

```hcl
variable "app_bootstrap_mode" {
  description = "Temporarily run the application container in initialization mode."
  type        = bool
  default     = false
}
```

**Why:** This variable allows Terraform to switch between initialization mode and normal application operation. By default, initialization mode is disabled.

### Step 4.24.3 — Configure the App Service startup behavior

Open `app-service.tf`:

```powershell
code app-service.tf
```

Inside the existing `site_config` block, add or update the following settings:

```text
app_command_line = var.app_bootstrap_mode ? "python -m http.server 8080 --bind 0.0.0.0 --directory /app/static" : ""

health_check_path = var.app_bootstrap_mode ? "/" : "/api/health"

ip_restriction_default_action = var.app_bootstrap_mode ? "Deny" : "Allow"

scm_use_main_ip_restriction = false
```

Do not duplicate existing arguments or remove the other `site_config` settings.

**Why are we doing this?**

| **Configuration** | **Purpose** |
| --- | --- |
| `app_command_line` | Temporarily starts Python's built-in HTTP server instead of SkillPulse. |
| `health_check_path` | Uses an available HTTP endpoint for the current operating mode. |
| `ip_restriction_default_action` | Blocks public website traffic during initialization. |
| `scm_use_main_ip_restriction` | Allows the SCM management site to use its own access restrictions. |

The initialization server uses existing static files and does not require a PostgreSQL connection.

We are not modifying the Dockerfile or building another Docker image.

### Step 4.24.4 — Configure Adam DEV deployment variables

Open `adam-dev.tfvars`:

```powershell
code adam-dev.tfvars
```

Update the existing App Service variables:

```text
# App Service
app_service_sku    = "B1"
app_image          = "skillpulse:adam-dev-initial"
app_enabled        = true
app_bootstrap_mode = true
app_public_url     = null
```

**Why:** These variables enable App Service, select the Docker image that we previously uploaded to ACR, and activate initialization mode.

Other team members should use their own environment's variable file and Docker image tag.

### Step 4.24.5 — Verify the PostgreSQL availability zone

```powershell
$rg = terraform output -raw resource_group_name
$pg = terraform output -raw postgres_server_name

az postgres flexible-server show `
    --name $pg `
    --resource-group $rg `
    --query availabilityZone `
    --output tsv
```

For Adam DEV, the result is:

```text
1
```

Make sure the existing `adam-dev.tfvars` configuration matches the actual availability zone:

```hcl
postgres_zone = "1"
```

**Why:** Azure may automatically assign an availability zone when creating PostgreSQL. Matching the actual zone prevents Terraform from proposing unintended database changes.

Each team member must verify their own PostgreSQL availability zone rather than assume it is always `1`.

### Step 4.24.6 — Format and validate the Terraform configuration

```powershell
terraform fmt
terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

**Why:** Terraform formatting and validation help ensure that our infrastructure configuration is consistent and syntactically correct before deployment.

### Step 4.24.7 — Generate and review the Terraform plan

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="adam-dev.tfvars" `
        -out="adam-dev-startup.tfplan"
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Review the proposed changes.

The plan should enable App Service, configure the Docker image, set the initialization startup command and update the health check path.

An App Service diagnostic settings update may also appear.

Expected summary:

```text
Plan: 0 to add, 2 to change, 0 to destroy.
```

The number of changes may vary depending on the existing configuration.

**Why:** Terraform plan allows us to review the infrastructure changes before applying them. We must confirm that no unexpected PostgreSQL changes, resource replacements or resource deletions are proposed.

The PostgreSQL administrator password is supplied through a temporary environment variable rather than being stored in the Terraform variable file.

### Step 4.24.8 — Apply the reviewed Terraform plan

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "adam-dev-startup.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform apply failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Expected result:

```text
Apply complete! Resources: 0 added, 2 changed, 0 destroyed.
```

**Why:** Terraform applies the reviewed infrastructure changes. Azure App Service will pull the SkillPulse Docker image from ACR using its managed identity and start the container in initialization mode.

### Step 4.24.9 — Verify App Service and container startup

Retrieve the resource names:

```powershell
$rg = terraform output -raw resource_group_name
$app = terraform output -raw app_service_name
```

Check App Service:

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,State:state,Enabled:enabled,HttpsOnly:httpsOnly}" `
    --output table
```

Expected results:

| **Property** | **Expected value** |
| --- | --- |
| State | Running |
| Enabled | True |
| HttpsOnly | True |

Verify the container configuration:

```powershell
az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{Image:linuxFxVersion,MainAccess:ipSecurityRestrictionsDefaultAction,ManagedIdentityPull:acrUseManagedIdentityCreds,HealthCheck:healthCheckPath}" `
    --output table
```

Expected results:

| **Property** | **Expected value** |
| --- | --- |
| Image | Adam DEV's ACR SkillPulse image |
| MainAccess | Deny |
| ManagedIdentityPull | True |
| HealthCheck | `/` |

Allow sufficient time for container initialization, then check the startup logs:

```powershell
az webapp log startup list `
    --name $app `
    --resource-group $rg `
    --outcome success `
    --output table
```

Confirm that a successful startup log corresponds to the current deployment.

**Why:** An App Service resource showing `Running` does not necessarily mean its Docker container has started successfully. Checking the container startup logs confirms that the container has completed initialization.

## Step 4.25 — Verify private resource connectivity

### Step 4.25.1 — Open the App Service container terminal

Run in PowerShell:

```powershell
az webapp exec `
    --name $app `
    --resource-group $rg `
    --mode shell `
    --shell /bin/sh
```

**Why:** App Service is integrated with Adam DEV's Virtual Network. Its container terminal provides an environment from which we can access private PostgreSQL and Key Vault resources without exposing them to the public internet.

The `az webapp exec` command is currently a preview feature.

![Step 4.25.1 — Open the App Service container terminal — reference image (original page 136)](../images/app-service-migration/page-136-image-01.png)

### Step 4.25.2 — Verify the container runtime

Run the following Linux commands inside the container:

```bash
python --version
pwd
python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/', timeout=5).status)"
```

Expected results:

```text
Python 3.12.x
/app
200
```

**Why:** These commands verify that the Python runtime is available and that the temporary HTTP server is responding successfully on port 8080.

### Step 4.25.3 — Verify PostgreSQL private connectivity

```bash
python -c "import os,socket; h=os.environ['DB_HOST']; print('PostgreSQL IP:',socket.gethostbyname(h)); socket.create_connection((h,5432), timeout=10).close(); print('PostgreSQL connectivity: OK')"
```

Expected result for Adam DEV:

```text
PostgreSQL IP: 10.10.2.x
PostgreSQL connectivity: OK
```

**Why:** This verifies that:

- Private DNS resolves the PostgreSQL hostname.
- App Service can communicate through the Virtual Network.
- Network security rules allow PostgreSQL traffic on TCP port 5432.

### Step 4.25.4 — Verify Key Vault private connectivity

```bash
python -c "import os,socket; from urllib.parse import urlparse; h=urlparse(os.environ['KEY_VAULT_URL']).hostname; print('Key Vault IP:',socket.gethostbyname(h)); socket.create_connection((h,443), timeout=10).close(); print('Key Vault connectivity: OK')"
```

Expected result for Adam DEV:

```text
Key Vault IP: 10.10.3.4
Key Vault connectivity: OK
```

**Why:** This verifies that App Service can resolve and reach Azure Key Vault through its private endpoint.

These connectivity tests do not yet verify PostgreSQL authentication or Key Vault RBAC permissions.

## Step 4.26 — Initialize PostgreSQL and Key Vault

SkillPulse already contains the PostgreSQL driver and Azure Key Vault SDK. It is also designed to create its database tables automatically when the application starts.

Therefore, we only need to prepare the application database user, its schema and its password.

### Step 4.26.1 — Verify the application database configuration

Remain inside the App Service container terminal and run:

```bash
python -c "from secrets_manager import AzureDatabaseConfig; print(AzureDatabaseConfig.from_environment())"
```

Verify these settings:

| **Setting** | **Expected value** |
| --- | --- |
| Database | `skillpulse` |
| Application user | `skillpulse_app` |
| Key Vault secret name | `postgres-password` |
| Database host | Adam DEV PostgreSQL |
| Key Vault URL | Adam DEV Key Vault |

**Why:** We need to ensure the container is configured to use Adam DEV's own resources, not the existing VM environment.

### Step 4.26.2 — Verify PostgreSQL administrator authentication

Run inside the container:

```bash
python -c '
import getpass
import psycopg
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

with psycopg.connect(
    host=config.host,
    port=config.port,
    dbname=config.dbname,
    user="skillpulse_admin",
    password=getpass.getpass("Enter PostgreSQL admin password: "),
    sslmode="verify-full",
    sslrootcert=config.sslrootcert,
    connect_timeout=10
) as conn:
    print("Connected:", conn.execute("SELECT current_database(), current_user").fetchone())
    print("Application user exists:", conn.execute("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = %s)", (config.user,)).fetchone()[0])
    print("Application schema exists:", conn.execute("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = %s)", ("skillpulse",)).fetchone()[0])
'
```

Enter the PostgreSQL administrator password you used when provisioning Adam DEV's PostgreSQL server.

Expected result:

```text
Connected: ('skillpulse', 'skillpulse_admin')
Application user exists: False
Application schema exists: False
```

**Why:** This confirms that PostgreSQL authentication and TLS certificate verification work. It also checks whether the application user and schema already exist, preventing us from accidentally overwriting an existing configuration.

### Step 4.26.3 — Verify managed identity access to Key Vault

Run:

```bash
python -c '
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.core.exceptions import ResourceNotFoundError
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

with ManagedIdentityCredential() as credential:
    with SecretClient(vault_url=config.vault_url, credential=credential) as client:
        try:
            client.get_secret(config.secret_name)
            print("Application password secret already exists.")
        except ResourceNotFoundError:
            print("Key Vault access: OK")
            print("Application password secret does not exist yet.")
'
```

Expected result:

```text
Key Vault access: OK
Application password secret does not exist yet.
```

**Why:** This verifies that the App Service managed identity can access Key Vault and checks whether the application password has already been created, without displaying any secret value.

### Step 4.26.4 — Temporarily allow App Service to create a Key Vault secret

Keep the App Service container terminal open. Open a **second PowerShell terminal** on your local computer.

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service

$vaultId = terraform output -raw key_vault_id
$appPrincipalId = terraform output -raw app_service_principal_id
```

Run:

```powershell
$bootstrapRoleId = az role assignment create `
    --assignee-object-id $appPrincipalId `
    --assignee-principal-type ServicePrincipal `
    --role "Key Vault Secrets Officer" `
    --scope $vaultId `
    --query id `
    --output tsv

$bootstrapRoleId
```

Allow a few minutes for Azure RBAC permission propagation.

**Why:** The App Service managed identity currently has `Key Vault Secrets User`, which allows it to read secrets but not create them. We temporarily grant `Key Vault Secrets Officer` so that it can store the generated password.

We will remove this additional permission immediately after initialization.

### Step 4.26.5 — Create the PostgreSQL application user and password

Return to the **App Service container terminal**.

Run:

```bash
python -c '
import getpass
import secrets
import psycopg
from psycopg import sql
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.core.exceptions import ResourceNotFoundError
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

if config.user != "skillpulse_app" or config.dbname != "skillpulse":
    raise SystemExit("Unexpected database configuration.")

app_password = secrets.token_urlsafe(32)

with ManagedIdentityCredential() as credential:
    with SecretClient(vault_url=config.vault_url, credential=credential) as client:

        try:
            client.get_secret(config.secret_name)
        except ResourceNotFoundError:
            pass
        else:
            raise SystemExit("Secret already exists. Initialization stopped.")

        with psycopg.connect(
            host=config.host,
            port=config.port,
            dbname=config.dbname,
            user="skillpulse_admin",
            password=getpass.getpass("Enter PostgreSQL admin password: "),
            sslmode="verify-full",
            sslrootcert=config.sslrootcert,
            connect_timeout=10
        ) as conn:

            if conn.execute("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = %s)", (config.user,)).fetchone()[0]:
                raise SystemExit("Application user already exists.")

            verifier = conn.pgconn.encrypt_password(
                app_password.encode(),
                config.user.encode(),
                b"scram-sha-256"
            ).decode()

            conn.execute(
                sql.SQL("CREATE ROLE skillpulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}").format(sql.Literal(verifier))
            )

            conn.execute("GRANT CONNECT ON DATABASE skillpulse TO skillpulse_app")
            conn.execute("CREATE SCHEMA skillpulse")
            conn.execute("GRANT USAGE, CREATE ON SCHEMA skillpulse TO skillpulse_app")
            conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            conn.execute("ALTER ROLE skillpulse_app IN DATABASE skillpulse SET search_path TO skillpulse, pg_temp")

            client.set_secret(config.secret_name, app_password)

        print("Application user created successfully.")
        print("Application schema created successfully.")
        print("Application password stored in Key Vault.")
'
```

Expected result:

```text
Application user created successfully.
Application schema created successfully.
Application password stored in Key Vault.
```

#### Why are we doing this?

This script performs the one-time database initialization:

| **Operation** | **Purpose** |
| --- | --- |
| Generate a random password | Create a unique password for this environment. |
| Create `skillpulse_app` | Separate application access from administrator access. |
| Create `skillpulse` schema | Provide a dedicated namespace for SkillPulse tables. |
| Grant schema permissions | Allow SkillPulse to create and manage its own tables. |
| Store password in Key Vault | Allow secure password retrieval using managed identity. |

I have chosen to keep the schema owned by the database administrator and grant the application user `USAGE` and `CREATE` permissions. This is simpler than temporarily granting the administrator membership in the application role.

The password is not displayed or saved in a local file.

### Step 4.26.6 — Remove temporary Key Vault write permissions

Return to the second PowerShell terminal:

```powershell
az role assignment delete --ids $bootstrapRoleId
```

Verify the remaining permission:

```powershell
az role assignment list `
    --scope $vaultId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output table
```

Expected result:

```text
Key Vault Secrets User
```

**Why:** During normal operation, SkillPulse only needs to retrieve its database password. It does not need permission to create, modify or delete Key Vault secrets.

### Step 4.26.7 — Verify SkillPulse database authentication

Inside the App Service container terminal, run:

```bash
python -c '
import psycopg
from secrets_manager import AzureDatabaseConfig, connection_kwargs

config = AzureDatabaseConfig.from_environment()

with psycopg.connect(**connection_kwargs(config)) as conn:
    print("Connection:", conn.execute("SELECT current_database(), current_user, current_schema()").fetchone())
    print("Schema creation permission:", conn.execute("SELECT has_schema_privilege(current_user, %s, %s)", ("skillpulse", "CREATE")).fetchone()[0])
    print("Database authentication: OK")
'
```

Expected result:

```text
Connection: ('skillpulse', 'skillpulse_app', 'skillpulse')
Schema creation permission: True
Database authentication: OK
```

**Why:** We are using SkillPulse's existing `secrets_manager.py` to test exactly how the application will retrieve its password and authenticate with PostgreSQL during normal operation.

![Step 4.26.7 — Verify SkillPulse database authentication — reference image (original page 146)](../images/app-service-migration/page-146-image-01.png)

Notice that you do not need to enter either database password manually for this verification.

### Step 4.26.8 — Create the SkillPulse website administrator account

I also checked your existing `app.py`. It already supports creating a website administrator account through a command-line argument.

Run inside the **container**:

```bash
python app.py --create-admin your-email@example.com
```

Replace `your-email@example.com` with the email address you want to use for your Adam DEV administrator account.

You will be prompted:

```text
Choose a password (12+ characters):
```

Enter a new website administrator password.

Expected result:

```text
Admin created.
```

**Why:** Adam DEV has a new, empty database. This command initializes the required application tables and creates the first administrator account before we make the website publicly accessible.

This password is different from the PostgreSQL passwords.

| **Credential** | **Purpose** | **Storage** |
| --- | --- | --- |
| `skillpulse_admin` password | PostgreSQL administration | Password manager |
| `skillpulse_app` password | Application database connection | Azure Key Vault |
| Website administrator password | SkillPulse website login | Hashed in PostgreSQL |

## Step 4.27 — Start SkillPulse in normal application mode

### Step 4.27.1 — Exit the container terminal

```bash
exit
```

Return to your local PowerShell terminal.

### Step 4.27.2 — Disable initialization mode

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service

code adam-dev.tfvars
```

Update the App Service configuration:

```text
# App Service
app_service_sku    = "B1"
app_image          = "skillpulse:adam-dev-initial"
app_enabled        = true
app_bootstrap_mode = false
app_public_url     = null
```

Only `app_bootstrap_mode` needs to change from `true` to `false`.

**Why:** Our database and Key Vault are now ready. We no longer need the temporary HTTP server.

Terraform will automatically switch the App Service configuration:

| **Configuration** | **Initialization mode** | **Normal mode** |
| --- | --- | --- |
| Startup command | Temporary HTTP server | Dockerfile default command |
| Running process | `python -m http.server` | `python app.py` |
| Health check | `/` | `/api/health` |
| Public website access | Deny | Allow |
| Docker image | Same image | Same image |

PostgreSQL and Key Vault will remain private.

### Step 4.27.3 — Format and validate

```powershell
terraform fmt
terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

### Step 4.27.4 — Generate the normal application deployment plan

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="adam-dev.tfvars" `
        -out="adam-dev-normal.tfplan"
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

**Why:** We need to review the planned changes before replacing the initialization server with the actual SkillPulse application and allowing public access to the DEV website.

The plan should show:

- Removal of the temporary startup command.
- Health check path changed back to `/api/health`.
- Public website access changed from `Deny` to `Allow`.
- No resource creation or destruction.
- No PostgreSQL or Key Vault modifications.

An App Service diagnostic settings update may also appear.

### Step 4.27.5 — Apply the normal application deployment plan

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "adam-dev-normal.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform apply failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Expected result:

```text
Apply complete! Resources: 0 added, 2 changed, 0 destroyed.
```

**Why:** App Service will restart the existing Docker container using the Dockerfile's default command, `python app.py`, instead of the temporary HTTP server.

### Step 4.27.6 — Verify the App Service configuration

```powershell
$rg = terraform output -raw resource_group_name
$app = terraform output -raw app_service_name
$appUrl = terraform output -raw app_service_url
az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{StartupCommand:appCommandLine,MainAccess:ipSecurityRestrictionsDefaultAction,HealthCheck:healthCheckPath,ManagedIdentityPull:acrUseManagedIdentityCreds}" `
    --output json
```

Expected results:

| **Property** | **Expected value** |
| --- | --- |
| StartupCommand | Empty or null |
| MainAccess | Allow |
| HealthCheck | `/api/health` |
| ManagedIdentityPull | True |

**Why:** This confirms that the temporary initialization configuration has been removed and the App Service is configured for normal operation.

### Step 4.27.7 — Test SkillPulse health endpoint

Allow one to two minutes for startup, then run:

```powershell
$response = Invoke-WebRequest `
    -Uri "$appUrl/api/health" `
    -UseBasicParsing

$response.StatusCode
$response.Content
```

Expected HTTP status code:

```text
200
```

**Why:** We are testing the real SkillPulse application through its public HTTPS endpoint, rather than the temporary initialization server.

### Step 4.27.8 — Open the SkillPulse website

```powershell
Start-Process $appUrl
```

Alternatively, open:

[Adam DEV — SkillPulse SG](https://app-skillpulse-adam-dev-d5b4a7241873.azurewebsites.net)

Log in using the website administrator account you created earlier.

If the website loads and the administrator login succeeds, we will have completed the initial deployment of **SkillPulse SG on Azure App Service with fully isolated Adam DEV resources**.

The next phase will be functional testing and GitHub Actions CI/CD integration.

**Adam DEV is now operational.** Your original VM-based environment remains separate and has not been replaced.

We can move on to validating the deployment and preparing it for GitHub Actions.

## Step 4.28 — Perform application smoke testing

A smoke test is a quick functional test to confirm that the deployed application and its essential services are working together.

### Step 4.28.1 — Verify application health

In PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service

$appUrl = terraform output -raw app_service_url

Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status    version    database
------    -------    --------
ok        3.2        postgresql
```

**Why:** Confirm that the deployed SkillPulse application is running and communicating with Azure PostgreSQL.

### Step 4.28.2 — Perform basic website functional tests

#### Smoke test checklist

8 / 8 passed

Open the website using HTTPS

Log in as the website administrator

Register a test candidate account

Log in as the candidate

Register a test employer account

Approve the employer account as administrator

Log in as the approved employer

Log out and log in again

**Why:** These tests verify database reads and writes, authentication, role-based authorization and session management.

Use fictional test data in Adam DEV.

## Step 4.29 — Commit and push the App Service infrastructure configuration

Now that SkillPulse SG is running successfully on Azure App Service, we need to store the new Terraform infrastructure configuration in GitHub.

This allows every team member to use the same reusable infrastructure code to provision their own isolated Azure environment.

### Step 4.29.1 — Review the local repository changes

Navigate to the project root:

```powershell
cd D:\Projects\SkillPulse_SG_2.0
```

Check the current branch:

```powershell
git branch --show-current
```

Expected result:

```text
feature/adam/app-service-migration
```

Review the local changes:

```powershell
git status --short --untracked-files=all
```

Check the existing GitHub Actions workflows:

```powershell
Get-ChildItem .github/workflows -File | Select-Object Name
```

Expected result:

```text
Name
----
ci.yml
```

**Why are we doing this?**

We need to confirm that we are working on the correct feature branch and identify which infrastructure files will be committed.

Our existing `ci.yml` performs automated application testing but does not deploy resources to Azure.

### Step 4.29.2 — Verify Terraform file exclusions

Run:

```powershell
git check-ignore -v -- `
    infra/terraform/app-service/adam-dev.tfvars `
    infra/terraform/app-service/adam-dev.tfbackend `
    infra/terraform/app-service/adam-dev-normal.tfplan `
    infra/terraform/app-service/.terraform/terraform.tfstate
```

All four paths should be excluded by `.gitignore`.

**Why are we doing this?**

GitHub should contain reusable infrastructure configuration, while environment-specific settings and Terraform deployment information must remain outside the repository.

| **File or directory** | **Commit to GitHub** |
| --- | --- |
| `*.tf` | Yes |
| `.terraform.lock.hcl` | Yes |
| `.gitignore` | Yes |
| `.gitattributes` | Yes |
| `*.tfvars` | No |
| `*.tfbackend` | No |
| `*.tfplan` | No |
| `*.tfstate` | No |
| `.terraform/` | No |

### Step 4.29.3 — Standardize file line endings

Create a `.gitattributes` file in the App Service Terraform directory.

```powershell
@"
*.tf text eol=lf
*.hcl text eol=lf
.gitignore text eol=lf
.gitattributes text eol=lf
"@ | Set-Content `
    -Path infra/terraform/app-service/.gitattributes `
    -Encoding ascii
```

**Why are we doing this?**

Windows and Linux use different default text file line endings.

| **Operating system** | **Line ending** |
| --- | --- |
| Windows | CRLF |
| Linux | LF |

Since our team develops locally on Windows and GitHub Actions runs on Linux, we standardize Terraform file line endings to LF.

The `.gitattributes` file ensures consistent file formatting across different development environments.

We place it inside the App Service Terraform directory to avoid modifying the existing VM foundation configuration.

### Step 4.29.4 — Stage and validate the Terraform configuration

Stage the App Service infrastructure files:

```powershell
git add infra/terraform/app-service/
```

Normalize the staged files:

```powershell
git add --renormalize -- infra/terraform/app-service/
```

Verify their line endings:

```powershell
git ls-files --eol -- infra/terraform/app-service/
```

The Git index should show `i/lf` for the normalized files.

Review the staged file names:

```powershell
git --no-pager diff --cached --name-only
```

Review the change summary:

```powershell
git --no-pager diff --cached --stat
```

Check for whitespace issues:

```powershell
git --no-pager diff --cached --check
```

Expected result: No output from the whitespace check.

Review the staged configuration contents:

```powershell
git --no-pager diff --cached
```

Confirm that no passwords, secrets or private environment-specific values are included.

**Why are we doing this?**

Staging and reviewing the files allows us to control exactly what will be committed to GitHub. It also ensures that the configuration follows consistent formatting standards and does not contain sensitive information.

### Step 4.29.5 — Commit the App Service infrastructure configuration

Run:

```powershell
git commit -m "feat(infra): add isolated Azure App Service deployment"
```

Verify the commit:

```powershell
git log -1 --oneline
```

**Why are we doing this?**

A Git commit creates a version-controlled checkpoint of our working Azure App Service infrastructure configuration.

Team members can subsequently retrieve, review and reuse this configuration.

### Step 4.29.6 — Push the feature branch to GitHub

```powershell
git push origin feature/adam/app-service-migration
```

**Why are we doing this?**

Pushing the feature branch makes the new Terraform configuration available in our shared GitHub repository and automatically triggers the existing CI workflow.

### Step 4.29.7 — Verify the GitHub Actions CI workflow

Open:

[SkillPulse SG — GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions)

Select the latest **SkillPulse CI** workflow run and verify that all automated tests pass.

![Step 4.29.7 — Verify the GitHub Actions CI workflow — reference image (original page 159)](../images/app-service-migration/page-159-image-01.png)

The existing workflow performs:

- Python compilation.
- SQLite regression testing.
- PostgreSQL integration testing.
- JavaScript syntax validation.
- Frontend unit testing.
- Docker Compose build and startup.
- Application health testing.

**Why are we doing this?**

Continuous Integration ensures that our repository changes do not break the existing application before we proceed with automated cloud deployment.

![Step 4.29.7 — Verify the GitHub Actions CI workflow — reference image (original page 160)](../images/app-service-migration/page-160-image-01.png)

At this stage, GitHub Actions performs automated testing only. It does not modify the existing Azure VM or App Service environment.

**Do not merge the feature branch into** `main` **yet.**

The next phase is to configure GitHub Actions Continuous Deployment using secure Azure authentication.

---

[← Previous: Step 4 (continued)](step-04b-backend-and-dev-deployment.md) | [Table of Contents](README.md) | [Next: Step 5 →](step-05-multi-environment-cicd.md)
