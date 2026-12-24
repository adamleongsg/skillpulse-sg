# Step 7 — Deploy the Independent Production Environment

[← Previous: Step 6](step-06-multi-environment-architecture.md) | [Table of Contents](README.md) | [Next: Step 7 (continued) →](step-07b-database-migration.md)

**In this chapter**

- [Step 7.1 — Prepare the production deployment configuration](#step-71--prepare-the-production-deployment-configuration)
- [Step 7.2 — Create independent Terraform remote state storage for production](#step-72--create-independent-terraform-remote-state-storage-for-production)
- [Step 7.3 — Configure production Terraform deployment variables](#step-73--configure-production-terraform-deployment-variables)
- [Step 7.4 — Generate and review the production infrastructure plan](#step-74--generate-and-review-the-production-infrastructure-plan)
- [Step 7.6 — Build and upload the initial production container image](#step-76--build-and-upload-the-initial-production-container-image)
- [Step 7.7 — Start production App Service in bootstrap mode](#step-77--start-production-app-service-in-bootstrap-mode)
- [Step 7.8 — Start Production App Service in Bootstrap Mode](#step-78--start-production-app-service-in-bootstrap-mode)
- [Step 7.9 — Verify Production Database and Key Vault Connectivity](#step-79--verify-production-database-and-key-vault-connectivity)

---

![Step 7 — Deploy the Independent Production Environment — reference image (original page 227)](../images/app-service-migration/page-227-image-01.png)

## Step 7.1 — Prepare the production deployment configuration

We will reuse the existing Terraform configuration instead of developing a separate set of Terraform files.

| **Configuration** | **Adam DEV** | **Adam PROD** |
| --- | --- | --- |
| Deployment name | `adam-dev` | `production` |
| Resource group | `rg-skillpulse-adam-dev` | `rg-skillpulse-production` |
| GitHub branch | `feature/adam/dev` | `main` |
| GitHub Environment | `adam-dev` | `production` |
| VNet CIDR | `10.10.0.0/16` | `10.40.0.0/16` |
| Terraform backend | Independent | Independent |
| PostgreSQL | Independent | Independent |
| Deployment identity | Independent | Independent |

**Why?**

The same infrastructure code can provision multiple environments using different configuration values. This is one of the main advantages of Infrastructure as Code.

### Step 7.1.1 — Verify the existing Azure infrastructure

Run in PowerShell:

```powershell
az account show --output table

az group list --output table

az resource list --output table
```

Check whether the production resource group already exists:

```powershell
az group exists --name rg-skillpulse-production
```

Expected result:

```text
false
```

**Why?**

Before provisioning production, we need to confirm the Azure subscription and identify existing resources. We must avoid accidentally modifying Adam DEV or the original VM-based environment.

### Step 7.1.2 — Create a separate local workspace for production

Run:

```powershell
cd D:\Projects

git clone --branch main `
    https://github.com/adamleongsg/skillpulse-sg.git `
    SkillPulse_SG_Production
```

Navigate into the production workspace:

```powershell
cd D:\Projects\SkillPulse_SG_Production

git branch --show-current

git status --short
```

Expected branch:

```text
main
```

Verify the Terraform configuration:

```powershell
Get-ChildItem infra/terraform/app-service
```

**Why?**

A separate local workspace reduces the risk of accidentally using Adam DEV's Terraform backend configuration, state or variable files when working on production.

Both workspaces still use the same GitHub repository:

| **Local workspace** | **Purpose** |
| --- | --- |
| `D:\Projects\SkillPulse_SG_2.0` | Application development and Adam DEV |
| `D:\Projects\SkillPulse_SG_Production` | Production infrastructure administration |

Do not run `terraform init` in the production workspace yet. We will first create its independent remote state storage.

## Step 7.2 — Create independent Terraform remote state storage for production

Production must have its own Terraform state storage, separate from Adam DEV.

### Step 7.2.1 — Prepare the production backend configuration

Run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$environmentName = "production"
$location = "eastasia"

$subscriptionId = az account show --query id -o tsv
$tenantId = az account show --query tenantId -o tsv

$hash = [System.Security.Cryptography.SHA256]::Create()

$suffix = [BitConverter]::ToString(
    $hash.ComputeHash(
        [System.Text.Encoding]::UTF8.GetBytes(
            "${subscriptionId}:${environmentName}"
        )
    )
).Replace("-", "").ToLowerInvariant().Substring(0, 12)

$stateGroup = "rg-skillpulse-tfstate-$environmentName"
$stateStorage = "stspprdtf$suffix"

$hash.Dispose()

$stateGroup
$stateStorage
```

Check storage account name availability:

```powershell
az storage account check-name `
    --name $stateStorage `
    --output table
```

Expected result:

```text
NameAvailable
---------------
True
```

**Why?**

We generate a deterministic storage account name based on the Azure subscription and production environment name.

This ensures that production uses a different Terraform state storage account from Adam DEV.

### Step 7.2.2 — Create the production state resource group

```powershell
az group create `
    --name $stateGroup `
    --location $location
```

**Why?**

Terraform state storage is provisioned in a dedicated resource group rather than inside the application resource group.

This allows us to manage the application infrastructure independently from its Terraform state backend.

### Step 7.2.3 — Create the production storage account

```powershell
az storage account create `
    --name $stateStorage `
    --resource-group $stateGroup `
    --location $location `
    --sku Standard_LRS `
    --kind StorageV2 `
    --min-tls-version TLS1_2 `
    --https-only true `
    --allow-blob-public-access false `
    --allow-shared-key-access false `
    --public-network-access Enabled `
    --output none
```

**Why?**

We are using Azure Blob Storage as the remote Terraform state backend.

The configuration enforces HTTPS, disables anonymous blob access and disables storage account shared-key authentication. The storage network endpoint remains publicly reachable for authorized local administration, but its data is protected through Microsoft Entra authentication and RBAC.

### Step 7.2.4 — Configure state storage RBAC

Retrieve the signed-in user's object ID and storage account resource ID:

```powershell
$operatorObjectId = az ad signed-in-user show --query id -o tsv

$storageId = az storage account show `
    --name $stateStorage `
    --resource-group $stateGroup `
    --query id `
    --output tsv
```

Assign the required role:

```powershell
az role assignment create `
    --assignee-object-id $operatorObjectId `
    --assignee-principal-type User `
    --role "Storage Blob Data Contributor" `
    --scope $storageId `
    --output none
```

**Why?**

This permission allows Terraform, running under your Azure CLI identity, to read, write and lock the remote state file without using storage account access keys.

### Step 7.2.5 — Create the Terraform state container

```powershell
az storage container create `
    --account-name $stateStorage `
    --name tfstate `
    --auth-mode login `
    --public-access off
```

Expected result:

```text
{
  "created": true
}
```

Enable versioning and soft-delete protection:

```powershell
az storage account blob-service-properties update `
    --account-name $stateStorage `
    --resource-group $stateGroup `
    --enable-versioning true `
    --enable-delete-retention true `
    --delete-retention-days 7 `
    --enable-container-delete-retention true `
    --container-delete-retention-days 7 `
    --output none
```

**Why?**

Terraform state is critical infrastructure information. Versioning and soft-delete protection provide recovery options if state data is accidentally overwritten or deleted.

### Step 7.2.6 — Create the production backend configuration file

Run:

```powershell
@"
resource_group_name  = "$stateGroup"
storage_account_name = "$stateStorage"
container_name       = "tfstate"
key                  = "skillpulse.tfstate"

subscription_id = "$subscriptionId"
tenant_id       = "$tenantId"

use_azuread_auth = true
use_cli          = true
"@ | Set-Content -Path production.tfbackend -Encoding ascii
```

Verify that Git ignores the configuration file:

```powershell
git check-ignore -v production.tfbackend
```

**Why?**

The backend configuration specifies where Terraform will store production infrastructure state.

Keeping it outside Git prevents environment-specific settings from becoming part of the shared source code.

### Step 7.2.7 — Initialize the production Terraform backend

First verify that the new workspace does not contain a local Terraform state file:

```powershell
Get-ChildItem -Force -File -Filter "terraform.tfstate*"
```

Run:

```powershell
terraform init -reconfigure -backend-config="production.tfbackend"
```

Expected result:

```text
Successfully configured the backend "azurerm"!

Terraform has been successfully initialized!
```

Verify the backend type:

```powershell
(Get-Content .terraform/terraform.tfstate -Raw |
    ConvertFrom-Json).backend.type
```

Expected result:

```text
azurerm
```

### Step 7.2.8 — Verify production state storage isolation

Verify the storage account configuration:

```powershell
az storage account show `
    --name $stateStorage `
    --resource-group $stateGroup `
    --query "{Name:name,Location:location,SharedKey:allowSharedKeyAccess,PublicBlob:allowBlobPublicAccess}" `
    --output table
```

Verify the new state container is empty:

```powershell
az storage blob list `
    --account-name $stateStorage `
    --container-name tfstate `
    --auth-mode login `
    --query "[].name" `
    --output json
```

Expected result:

```text
[]
```

**Why?**

Production is a new environment and must begin with independent Terraform state. We must never copy Adam DEV's state file into production.

![Step 7.2.8 — Verify production state storage isolation — reference image (original page 237)](../images/app-service-migration/page-237-image-01.png)

The state filenames can be identical because they are stored in different storage accounts.

## Step 7.3 — Configure production Terraform deployment variables

### Step 7.3.1 — Verify that production Terraform state is empty

Run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

terraform state list
```

There should be no Azure resource entries.

Confirm the production resource group does not already exist:

```powershell
az group exists --name rg-skillpulse-production
```

Expected result:

```text
false
```

**Why?**

We want to ensure that the new production environment starts with its own independent Terraform state and does not reference any existing Adam DEV or VM resources.

### Step 7.3.2 — Retrieve the Azure account information

```powershell
$subscriptionId = az account show --query id -o tsv

$tenantId = az account show --query tenantId -o tsv

$operatorObjectId = az ad signed-in-user show --query id -o tsv
```

**Why?**

Terraform requires this information to identify the Azure subscription, Microsoft Entra tenant and authorized infrastructure operator.

### Step 7.3.3 — Create the production Terraform variable file

Run:

```powershell
@"
# Azure account configuration
subscription_id = "$subscriptionId"
tenant_id       = "$tenantId"

# Environment configuration
deployment_name = "production"
location        = "eastasia"
use_oidc        = false

# Network
vnet_cidr = "10.40.0.0/16"

# Container Registry
acr_sku = "Basic"

# PostgreSQL
postgres_sku                    = "B_Standard_B1ms"
postgres_zone                   = null
postgres_storage_mb             = 32768
postgres_storage_tier           = "P4"
postgres_auto_grow              = false
postgres_backup_retention_days = 14
postgres_admin_password_version = 1

# Key Vault
key_vault_sku = "standard"

# App Service
app_service_sku    = "B1"
app_image          = "skillpulse:active"
app_enabled        = false
app_bootstrap_mode = true
app_public_url     = null

# RBAC
bootstrap_operator_object_id = "$operatorObjectId"

# Monitoring
log_retention_days = 30
log_daily_quota_gb = 0.5

# GitHub Actions deployment
github_cd_enabled = false
"@ | Set-Content -Path production.tfvars -Encoding ascii
```

**Why?**

This configuration allows us to provision production using the same Terraform source code as Adam DEV, while specifying independent environment settings.

#### Differences between Adam DEV and production

| **Setting** | **Adam DEV** | **Production** |
| --- | --- | --- |
| Environment | `adam-dev` | `production` |
| VNet CIDR | `10.10.0.0/16` | `10.40.0.0/16` |
| PostgreSQL backup retention | 7 days | 14 days |
| Key Vault soft-delete retention | 7 days | 90 days |
| Key Vault purge protection | Disabled | Enabled |
| App Service | Running | Initially disabled |
| Bootstrap mode | Disabled | Initially enabled |
| Automated deployment | Enabled | Initially disabled |

Your existing shared `keyvault.tf` automatically applies stronger Key Vault deletion protection when `deployment_name` is `production`.

#### Why do we initially disable the App Service and automated deployment?

Because the production database must be initialized and existing application data must be migrated before we make the new website available.

![Why do we initially disable the App Service and automated deployment? — reference image (original page 240)](../images/app-service-migration/page-240-image-01.png)

### Step 7.3.4 — Verify Git exclusion rules

Run:

```powershell
git check-ignore -v -- `
    production.tfvars `
    production.tfbackend `
    .terraform/terraform.tfstate
```

**Why?**

Production-specific configuration and Terraform state must not be committed to the shared GitHub repository.

### Step 7.3.5 — Format and validate Terraform

```powershell
terraform fmt

terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

Check the Git working directory:

```powershell
git status --short
```

It should remain clean because we have only created ignored environment-specific configuration files.

### Step 7.3.6 — Check the original PostgreSQL server configuration

Since we intend to migrate existing data, run:

```powershell
az postgres flexible-server show `
    --name pg-sp-dev-12a66522db31 `
    --resource-group rg-skillpulse-dev `
    --query "{Name:name,Version:version,SKU:sku.name,Storage:storage}" `
    --output json
```

**Why?**

We need to confirm the existing database server configuration before provisioning the production PostgreSQL server.

We will also verify the actual database size and migration requirements before transferring the data.

## Step 7.4 — Generate and review the production infrastructure plan

### Step 7.4.1 — Verify the production Terraform backend

Run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$backend = (Get-Content .terraform/terraform.tfstate -Raw |
    ConvertFrom-Json).backend

[PSCustomObject]@{
    BackendType    = $backend.type
    ResourceGroup  = $backend.config.resource_group_name
    StorageAccount = $backend.config.storage_account_name
    Container      = $backend.config.container_name
    StateFile      = $backend.config.key
} | Format-List
```

Expected result:

```text
BackendType    : azurerm
ResourceGroup  : rg-skillpulse-tfstate-production
StorageAccount : stspprdtf67eb19668882
Container      : tfstate
StateFile      : skillpulse.tfstate
```

**Why?**

Before planning production resources, we must confirm that Terraform is connected to the correct production backend, not Adam DEV.

This is an important infrastructure safety check.

### Step 7.4.2 — Prepare the production PostgreSQL administrator password

Generate a new strong password using your password manager and save it securely under:

```text
SkillPulse SG — Production PostgreSQL Admin
```

Do not reuse the original VM or Adam DEV PostgreSQL administrator password.

**Why?**

Production must have its own independent credentials.

Even though we are migrating existing application data, we do not need to reuse the source database administrator credentials for the destination database.

### Step 7.4.3 — Generate the production execution plan

Run:

```powershell
$securePassword = Read-Host "Enter NEW Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -input=false `
        -var-file="production.tfvars" `
        -out="production-initial.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform plan failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

**Why?**

Terraform calculates which Azure resources need to be created based on our production configuration.

The administrator password is passed temporarily through an ephemeral Terraform input rather than being stored in `production.tfvars`.

### Step 7.4.4 — Review the planned production architecture

The plan should contain the following categories of resources:

![Step 7.4.4 — Review the planned production architecture — reference image (original page 245)](../images/app-service-migration/page-245-image-01.png)

### Step 7.5.1 — Apply the reviewed Terraform plan

Run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "production-initial.tfplan"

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
Apply complete! Resources: 36 added, 0 changed, 0 destroyed.
```

**Why?**

This creates the independent production infrastructure without modifying the currently operational environments. We can then migrate the existing database safely before switching production traffic to the new App Service.

You do not need to regenerate the plan if the configuration and infrastructure state have not changed since our review.

### Step 7.5.2 — Retrieve production resource information

Run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$rg = terraform output -raw resource_group_name

$app = terraform output -raw app_service_name

$acr = terraform output -raw acr_name

$vault = terraform output -raw key_vault_name

$pg = terraform output -raw postgres_server_name

$appPrincipalId = terraform output -raw app_service_principal_id
```

**Why?**

We retrieve these values directly from the production Terraform state to ensure all subsequent Azure operations target the correct environment.

### Step 7.5.3 — Verify Azure App Service

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,State:state,Enabled:enabled,HttpsOnly:httpsOnly,Identity:identity.type}" `
    --output table
```

Expected configuration:

| **Property** | **Value** |
| --- | --- |
| State | Disabled |
| Enabled | False |
| HTTPS only | True |
| Identity | SystemAssigned |

Verify VNet integration:

```powershell
az webapp vnet-integration list `
    --name $app `
    --resource-group $rg `
    --output table
```

**Why?**

App Service must be connected to the production virtual network before it can access the private production PostgreSQL server and Key Vault.

### Step 7.5.4 — Verify PostgreSQL

```powershell
az postgres flexible-server show `
    --name $pg `
    --resource-group $rg `
    --query "{Name:name,State:state,Version:version,SKU:sku.name,Zone:availabilityZone,PublicAccess:network.publicNetworkAccess}" `
    --output table
```

Expected configuration:

| **Property** | **Value** |
| --- | --- |
| State | Ready |
| Version | 16 |
| SKU | Standard B1ms |
| Public access | Disabled |

**Why?**

We need to confirm that the production PostgreSQL server is operational, private and ready for database initialization and migration.

We also retrieve its Azure-assigned availability zone for later Terraform configuration consistency.

### Step 7.5.5 — Verify Key Vault

```powershell
az keyvault show `
    --name $vault `
    --resource-group $rg `
    --query "{Name:name,PublicAccess:properties.publicNetworkAccess,RBAC:properties.enableRbacAuthorization,PurgeProtection:properties.enablePurgeProtection,Retention:properties.softDeleteRetentionInDays}" `
    --output table
```

Verify the private endpoint:

```powershell
az network private-endpoint show `
    --name pe-skillpulse-vault-production `
    --resource-group $rg `
    --query "privateLinkServiceConnections[0].privateLinkServiceConnectionState.status" `
    --output tsv
```

Expected result:

```text
Approved
```

**Why?**

Production secrets must be securely accessible through the private network. We also verify the additional production deletion protection configured for Key Vault.

### Step 7.5.6 — Verify Azure Container Registry

```powershell
az acr show `
    --name $acr `
    --resource-group $rg `
    --query "{Name:name,SKU:sku.name,AdminEnabled:adminUserEnabled,RoleMode:roleAssignmentMode}" `
    --output table
```

Expected configuration:

| **Property** | **Value** |
| --- | --- |
| SKU | Basic |
| Admin account | Disabled |
| Role mode | LegacyRegistryPermissions |

**Why?**

We use managed identity and Azure RBAC rather than permanent ACR administrator credentials.

### Step 7.5.7 — Verify App Service managed identity permissions

Retrieve the ACR and Key Vault resource IDs:

```powershell
$acrId = terraform output -raw acr_id

$vaultId = terraform output -raw key_vault_id
```

Verify ACR permission:

```powershell
az role assignment list `
    --scope $acrId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output tsv
```

Expected result:

```text
AcrPull
```

Verify Key Vault permission:

```powershell
az role assignment list `
    --scope $vaultId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output tsv
```

Expected result:

```text
Key Vault Secrets User
```

**Why?**

The production App Service must be able to pull its container image from ACR and retrieve its database password from Key Vault without unnecessary administrative permissions.

## Step 7.6 — Build and upload the initial production container image

We will build the initial production container image from our tested `main` branch and upload it to the independent production Azure Container Registry.

![Step 7.6 — Build and upload the initial production container image — reference image (original page 252)](../images/app-service-migration/page-252-image-01.png)

### Step 7.6.1 — Start Docker Desktop

Open Docker Desktop and wait until the Docker Engine is running.

Verify:

```powershell
docker version
```

Ensure that both Client and Server information is displayed.

**Why?**

Our production CI/CD deployment is not enabled yet. Therefore, we need Docker Desktop to perform the initial container image build and upload.

### Step 7.6.2 — Verify the production source code

Navigate to the production project directory:

```powershell
cd D:\Projects\SkillPulse_SG_Production

git branch --show-current

git status --short

git fetch origin

git rev-parse HEAD

git rev-parse origin/main
```

The current branch should be:

```text
main
```

Both commit SHA values should match, and the working directory should be clean.

**Why?**

Production should use the tested and approved application source code from `main`, not unmerged code from a development branch.

### Step 7.6.3 — Retrieve the production ACR information

```powershell
$acr = terraform -chdir=infra/terraform/app-service output -raw acr_name

$acrLoginServer = terraform -chdir=infra/terraform/app-service output -raw acr_login_server

$commitSha = git rev-parse HEAD

$versionImage = "${acrLoginServer}/skillpulse:${commitSha}"

$activeImage = "${acrLoginServer}/skillpulse:active"

$versionImage

$activeImage
```

**Why?**

We will use the same container image tagging strategy as Adam DEV:

- Git commit SHA for version tracking.
- `active` for the current deployment image.

### Step 7.6.4 — Build the production Docker image

Run:

```powershell
docker build `
    --platform linux/amd64 `
    --label "org.opencontainers.image.revision=$commitSha" `
    -t $versionImage `
    .
```

**Why?**

Docker packages the SkillPulse application, Python dependencies and runtime environment into a portable container image.

The commit SHA label allows the image to be associated with the source code version used to build it.

### Step 7.6.5 — Authenticate to the production ACR

```powershell
az acr login --name $acr
```

Expected result:

```text
Login Succeeded
```

**Why?**

We authenticate to the production registry using the currently signed-in Azure identity and the previously configured `AcrPush` permission.

### Step 7.6.6 — Push the production image

Push the versioned image:

```powershell
docker push $versionImage
```

Create the `active` tag:

```powershell
docker tag $versionImage $activeImage
```

Push the active deployment image:

```powershell
docker push $activeImage
```

**Why?**

Both tags reference the same container image. The versioned tag preserves the deployment history, while the `active` tag matches our Terraform App Service configuration.

### Step 7.6.7 — Verify the production container image

List the image tags:

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

Verify the image digests:

```powershell
$versionDigest = az acr repository show `
    --name $acr `
    --image "skillpulse:$commitSha" `
    --query digest `
    --output tsv

$activeDigest = az acr repository show `
    --name $acr `
    --image "skillpulse:active" `
    --query digest `
    --output tsv

[PSCustomObject]@{
    VersionImage = $versionDigest
    ActiveImage  = $activeDigest
    SameImage    = ($versionDigest -eq $activeDigest)
} | Format-List
```

Expected result:

```text
SameImage : True
```

**Why?**

This confirms that the image associated with the main branch commit is also the image referenced by the `active` deployment tag.

## Step 7.7 — Start production App Service in bootstrap mode

We will temporarily start the App Service without starting the actual SkillPulse application.

This allows us to access its container environment and prepare the private PostgreSQL database and Key Vault before exposing the website to users.

![Step 7.7 — Start production App Service in bootstrap mode — reference image (original page 257)](../images/app-service-migration/page-257-image-01.png)

### Step 7.7.1 — Update the production Terraform variables

Open:

```text
D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service\production.tfvars
```

Change:

```hcl
postgres_zone = null
```

To:

```hcl
postgres_zone = "1"
```

Change:

```hcl
app_enabled = false
```

To:

```hcl
app_enabled = true
```

Confirm the following settings remain unchanged:

```hcl
app_image          = "skillpulse:active"
app_bootstrap_mode = true
github_cd_enabled  = false
```

**Why?**

There are three important considerations:

- We record the availability zone already assigned by Azure to maintain Terraform configuration consistency.
- We enable App Service so that the container can start.
- We retain bootstrap mode so public application traffic remains denied and the SkillPulse application does not initialize prematurely.

Production CD remains disabled until the data migration and functional testing are completed.

### Step 7.7.2 — Validate the updated configuration

Run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

terraform fmt

terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

### Step 7.7.3 — Generate the bootstrap execution plan

```powershell
$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -input=false `
        -var-file="production.tfvars" `
        -out="production-bootstrap.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform plan failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

**Why?**

We need to review the configuration changes before starting the production App Service.

The expected changes are:

| **Resource** | **Expected action** |
| --- | --- |
| Production App Service | Enable in-place |
| App Service diagnostic setting | Possible in-place update |
| PostgreSQL server | No replacement or destruction |
| Key Vault | No change |
| ACR | No change |
| Virtual network | No change |

The plan should contain **zero resources added and zero resources destroyed**.

## Step 7.8 — Start Production App Service in Bootstrap Mode

We will use the same initialization approach that worked successfully for Adam DEV.

Bootstrap mode allows the container to run without starting the SkillPulse application before its production database is ready.

### Step 7.8.1 — Apply the reviewed Terraform plan

In PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "production-bootstrap.tfplan"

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

**Why?**

- Enable the production App Service.
- Allow App Service to pull the SkillPulse container image from production ACR.
- Start the container in bootstrap mode.
- Keep the operation consistent with Terraform's reviewed execution plan.

Expected result:

```text
Apply complete! Resources: 0 added, 2 changed, 0 destroyed.
```

### Step 7.8.2 — Verify Production App Service

```powershell
$rg = terraform output -raw resource_group_name
$app = terraform output -raw app_service_name

az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,State:state,Enabled:enabled,HttpsOnly:httpsOnly}" `
    --output table
```

Expected result:

| **State** | **Enabled** | **HttpsOnly** |
| --- | --- | --- |
| Running | True | True |

### Step 7.8.3 — Verify container configuration

```powershell
az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{Image:linuxFxVersion,MainAccess:ipSecurityRestrictionsDefaultAction,ManagedIdentityPull:acrUseManagedIdentityCreds,StartupCommand:appCommandLine}" `
    --output json
```

Expected configuration:

| **Setting** | **Expected value** |
| --- | --- |
| Image | `DOCKER\\|acrspproduction67eb19668882.azurecr.io/skillpulse:active` |
| MainAccess | Deny |
| ManagedIdentityPull | True |
| StartupCommand | Python HTTP server |

**Why?**

We need to confirm that the container is running with the correct production image while preventing public access during database initialization and migration.

### Step 7.8.4 — Connect to the production container

```powershell
az webapp exec `
    --name $app `
    --resource-group $rg `
    --mode shell `
    --shell /bin/sh
```

Once connected, run:

```bash
pwd
python --version
```

Expected working directory:

```text
/app
```

## Step 7.9 — Verify Production Database and Key Vault Connectivity

Before migrating the existing data, we need to ensure that the new production App Service can communicate with its own PostgreSQL server and Key Vault.

![Step 7.9 — Verify Production Database and Key Vault Connectivity — reference image (original page 263)](../images/app-service-migration/page-263-image-01.png)

### Step 7.9.1 — Verify PostgreSQL connectivity

Continue inside the production App Service container (`$` prompt).

```bash
python -c '
import getpass
import psycopg
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

print("Database host:", config.host)

with psycopg.connect(
    host=config.host,
    port=config.port,
    dbname=config.dbname,
    user="skillpulse_admin",
    password=getpass.getpass("Enter Production PostgreSQL admin password: "),
    sslmode="verify-full",
    sslrootcert=config.sslrootcert,
    connect_timeout=10
) as conn:
    print("Connected:", conn.execute("SELECT current_database(), current_user").fetchone())
    print("Application user exists:", conn.execute("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = %s)", (config.user,)).fetchone()[0])
    print("Application schema exists:", conn.execute("SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = %s)", ("skillpulse",)).fetchone()[0])
'
```

Expected result:

```text
Database host: pg-sp-production-67eb19668882.postgres.database.azure.com
Connected: ('skillpulse', 'skillpulse_admin')
Application user exists: False
Application schema exists: False
```

**Why?**

- Confirm private network connectivity between App Service and PostgreSQL.

- Verify TLS certificate validation and database authentication.
- Confirm that we are connecting to production, not Adam DEV or the original database.
- Confirm that the destination application schema has not been initialized.

### Step 7.9.2 — Verify Key Vault connectivity

```bash
python -c '
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.core.exceptions import ResourceNotFoundError
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

print("Key Vault:", config.vault_url)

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
Key Vault: https://kvspproducti67eb19668882.vault.azure.net
Key Vault access: OK
Application password secret does not exist yet.
```

**Why?**

We need to confirm that the production App Service can use its Managed Identity to access its own private Key Vault without storing credentials in the application code.

### Step 7.9.3 — Understand the database migration approach

Unlike Adam DEV, we will migrate existing data instead of starting with a fresh application database.

| **Component** | **Migration approach** |
| --- | --- |
| PostgreSQL application user | Create new |
| PostgreSQL application password | Generate new |
| Key Vault secret | Create new |
| Database schema | Migrate existing |
| Database records | Migrate existing |
| Website user accounts | Preserve existing |
| Website administrator account | Preserve existing |

I recommend reusing the existing VM as our temporary database migration host, rather than creating another administration VM. We will verify the source database and network configuration before proceeding.

---

[← Previous: Step 6](step-06-multi-environment-architecture.md) | [Table of Contents](README.md) | [Next: Step 7 (continued) →](step-07b-database-migration.md)
