# Step 4 (continued) — Remote State and Adam DEV Infrastructure (4.14–4.21)

[← Previous: Step 4](step-04a-terraform-resources.md) | [Table of Contents](README.md) | [Next: Step 4 (continued) →](step-04c-initialize-dev-application.md)

**In this chapter**

- [Step 4.14 — Configure Terraform Remote State](#step-414--configure-terraform-remote-state)
- [Step 4.15 — Connect Terraform to the Remote Backend](#step-415--connect-terraform-to-the-remote-backend)
- [Step 4.16 — Configure Adam DEV Deployment Variables](#step-416--configure-adam-dev-deployment-variables)
- [Step 4.17 — Verify Azure Deployment Prerequisites](#step-417--verify-azure-deployment-prerequisites)
- [Step 4.18 — Generate and Review the First Terraform Execution Plan](#step-418--generate-and-review-the-first-terraform-execution-plan)
- [Step 4.20 — Deploy Adam DEV Infrastructure](#step-420--deploy-adam-dev-infrastructure)
- [Step 4.21 — Post-Deployment Infrastructure and Security Verification](#step-421--post-deployment-infrastructure-and-security-verification)

---

## Step 4.14 — Configure Terraform Remote State

Currently, our existing VM architecture stores Terraform state locally in a `terraform.tfstate` file.

This works for an individual developer, but it is unsuitable for our future multi-environment CI/CD architecture.

![Step 4.14 — Configure Terraform Remote State — reference image (original page 78)](../images/app-service-migration/page-078-image-01.png)

**Why:** GitHub Actions runners are temporary computing environments. Local Terraform state stored on a runner would not automatically persist after the workflow finishes.

Azure Blob Storage provides persistent Terraform state storage and supports state locking, which helps prevent simultaneous Terraform operations from corrupting the state.

### 4.14.1 Plan the remote state architecture

We will create a separate Storage Account for each deployment environment.

![4.14.1 Plan the remote state architecture — reference image (original page 79)](../images/app-service-migration/page-079-image-01.png)

Each state Storage Account will be located in a separate resource group from the application infrastructure.

For Adam DEV:

| **Resource Group** | **Purpose** |
| --- | --- |
| `rg-skillpulse-adam-dev` | Application infrastructure |
| `rg-skillpulse-tfstate-adam-dev` | Terraform remote state |

**Why:** When we destroy our development application resources in the future, the Storage Account holding Terraform state must remain available.

### 4.14.2 Verify the Azure Subscription

Run:

```powershell
az account show --output table
```

Confirm that the selected subscription is your intended Azure Subscription.

Then check whether the Storage resource provider is registered:

```powershell
az provider show --namespace Microsoft.Storage --query registrationState -o tsv
```

Expected output:

```text
Registered
```

If it is not registered, run:

```powershell
az provider register --namespace Microsoft.Storage --wait
```

**Why:** Azure resource providers must be registered before their corresponding resources can be provisioned.

### 4.14.3 Define the backend resource names

In PowerShell, execute:

```powershell
$environmentName = "adam-dev"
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
$stateStorage = "stspadamtf$suffix"

$hash.Dispose()
```

Display the generated names:

```powershell
$stateGroup
$stateStorage
```

**Why:** Azure Storage Account names must be globally unique. Using a hash derived from the Azure Subscription ID and deployment name generates a predictable identifier, avoiding the need to hardcode a random resource name.

### 4.14.4 Create the backend Resource Group

**From this step onward, we are creating actual Azure resources.** These resources may incur storage and transaction charges.

First, check Storage Account name availability:

```powershell
az storage account check-name --name $stateStorage --output table
```

If the name is unavailable, stop and investigate before continuing.

Create the resource group:

```powershell
az group create `
    --name $stateGroup `
    --location $location
```

**Why:** The remote state backend needs its own resource group, independent of the application infrastructure.

This is called **Backend Bootstrapping**. The backend must exist before Terraform can use it to manage other resources.

### 4.14.5 Create the Storage Account

Execute:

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

#### Why these configurations?

| **Configuration** | **Purpose** |
| --- | --- |
| `Standard_LRS` | Locally redundant storage suitable for our initial development backend. |
| `StorageV2` | General-purpose Azure Storage Account. |
| `TLS1_2` | Enforces the minimum TLS version. |
| `--https-only true` | Requires encrypted connections. |
| `--allow-blob-public-access false` | Prevents anonymous access to blobs. |
| `--allow-shared-key-access false` | Prevents authentication using shared storage account keys. |
| `--public-network-access Enabled` | Allows authorized developers and future GitHub-hosted runners to reach the storage endpoint. |

We will use Microsoft Entra ID and Azure RBAC for authentication and authorization, rather than storing access keys in GitHub or Terraform configuration.

### 4.14.6 Configure backend access permissions

Retrieve your Microsoft Entra Object ID and the Storage Account resource ID:

```powershell
$operatorObjectId = az ad signed-in-user show --query id -o tsv

$storageId = az storage account show `
    --name $stateStorage `
    --resource-group $stateGroup `
    --query id `
    -o tsv
```

Assign the necessary permission:

```powershell
az role assignment create `
    --assignee-object-id $operatorObjectId `
    --assignee-principal-type User `
    --role "Storage Blob Data Contributor" `
    --scope $storageId `
    --output none
```

**Why:** Terraform needs permission to read, write and lock the state blob.

Assigning `Storage Blob Data Contributor` at the dedicated Storage Account scope provides access to this backend without granting access to other environments.

Azure RBAC changes may take a few minutes to propagate. If you do not have permission to create role assignments, stop and resolve the authorization issue before continuing.

### 4.14.7 Create the state container

Execute:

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

**Why:** The Blob Container provides the logical storage location for our Terraform state file.

The `--auth-mode login` option uses our authenticated Azure CLI identity instead of a storage account access key.

### 4.14.8 Enable state recovery protection

Execute:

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

**Why:** Blob versioning retains previous versions of the Terraform state file, while soft delete provides a recovery mechanism if a blob or container is accidentally deleted.

These features strengthen our infrastructure recovery capability.

### 4.14.9 Verify the backend resources

Run:

```powershell
az storage account show `
    --name $stateStorage `
    --resource-group $stateGroup `
    --query "{Name:name,SKU:sku.name,Location:location,SharedKey:allowSharedKeyAccess,PublicBlob:allowBlobPublicAccess}" `
    --output table
```

Then:

```powershell
az storage container list `
    --account-name $stateStorage `
    --auth-mode login `
    --output table
```

Expected container:

```text
Name
-------
tfstate
```

## Step 4.15 — Connect Terraform to the Remote Backend

We will now configure Terraform to store its state in the Azure Storage Account instead of your local computer.

![Step 4.15 — Connect Terraform to the Remote Backend — reference image (original page 86)](../images/app-service-migration/page-086-image-01.png)

### 4.15.1 Verify that no existing state needs migration

From your current `app-service` directory, execute:

```powershell
Get-ChildItem -Force -File -Filter "terraform.tfstate*"
```

We expect no output because we have not deployed any application infrastructure from this directory.

Next, check the remote container:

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

**Why:** We must ensure that neither the new local Terraform directory nor the remote container contains an existing deployment state.

If either contains a state file, stop and investigate before continuing.

### 4.15.2 Create backend.tf

Inside `infra/terraform/app-service/`, create a new file named `backend.tf`.

```hcl
terraform {
  backend "azurerm" {}
}
```

**Why:** This tells Terraform to use Azure Blob Storage as its remote backend.

We intentionally leave the backend configuration empty because Adam, Arun, Hanita and Production will each use different Storage Accounts.

This is known as **Partial Backend Configuration**.

### 4.15.3 Update .gitignore

Open the `.gitignore` file inside the `app-service` directory and append:

```text
# Environment-specific backend configuration
*.tfbackend
```

**Why:** Backend configuration files contain environment-specific Azure resource identifiers. They should remain separate from our shared Terraform code.

The existing `.gitignore` already protects Terraform state and plan files.

### 4.15.4 Create Adam's backend configuration file

Execute the following PowerShell command:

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
"@ | Set-Content -Path adam-dev.tfbackend -Encoding ascii
```

This creates a file named:

```text
adam-dev.tfbackend
```

The PowerShell variables are automatically replaced with the values from our previous backend bootstrapping step.

#### Understanding the backend settings

| **Parameter** | **Purpose** |
| --- | --- |
| `resource_group_name` | Identifies the backend resource group. |
| `storage_account_name` | Identifies the dedicated Storage Account. |
| `container_name` | Identifies the Blob Container. |
| `key` | Specifies the remote Terraform state blob name. |
| `subscription_id` | Identifies the Azure Subscription. |
| `tenant_id` | Identifies the Microsoft Entra tenant. |
| `use_azuread_auth` | Enables Microsoft Entra ID authentication to Blob Storage. |
| `use_cli` | Uses the current authenticated Azure CLI session. |

Later, GitHub Actions will use OIDC authentication with its own backend configuration instead of relying on our local Azure CLI session.

### 4.15.5 Verify the Git exclusion

Run:

```powershell
git check-ignore -v adam-dev.tfbackend
```

Expected result:

```text
.gitignore:...:*.tfbackend  adam-dev.tfbackend
```

**Why:** We must verify that the environment-specific backend configuration file will not be accidentally committed to GitHub.

### 4.15.6 Reinitialize Terraform

Execute:

```powershell
terraform init -reconfigure -backend-config="adam-dev.tfbackend"
```

**Why:** Terraform was previously initialized using its default local backend.

The `-reconfigure` option tells Terraform to initialize using the new remote backend without migrating existing state. This is appropriate because our new App Service infrastructure has not been deployed yet.

Expected result:

```text
Initializing the backend...

Successfully configured the backend "azurerm"!

Initializing provider plugins...

Terraform has been successfully initialized!
```

We are intentionally **not** using `-migrate-state`, because we do not want to transfer any existing VM infrastructure state into our new environment.

### 4.15.7 Validate and verify the backend

Execute:

```powershell
terraform validate
terraform workspace show
terraform state list
```

The expected workspace is:

```text
default
```

Our architecture uses separate Storage Accounts rather than Terraform workspaces to isolate environments.

Since no application resources have been deployed, `terraform state list` should return no resources. Terraform may also report that no state file exists yet, which is normal for this new, empty backend.

### 4.15.8 Understand the final state isolation

| **Environment** | **Backend Configuration** | **State Blob** |
| --- | --- | --- |
| Adam DEV | `adam-dev.tfbackend` | `skillpulse.tfstate` |
| Arun DEV | `arun-dev.tfbackend` | `skillpulse.tfstate` |
| Hanita DEV | `hanita-dev.tfbackend` | `skillpulse.tfstate` |
| Production | `production.tfbackend` | `skillpulse.tfstate` |

Although every environment uses the same state blob filename, each blob resides in a completely separate Storage Account.

This maintains full Terraform state isolation.

## Step 4.16 — Configure Adam DEV Deployment Variables

We have developed the Terraform configuration to support all four environments. Now we need to provide the specific deployment parameters for Adam DEV.

### 4.16.1 Understand Terraform configuration separation

![4.16.1 Understand Terraform configuration separation — reference image (original page 92)](../images/app-service-migration/page-092-image-01.png)

| **File type** | **Purpose** |
| --- | --- |
| `.tf` | Defines infrastructure resources and logic. |
| `.tfvars` | Supplies environment-specific deployment values. |
| `.tfbackend` | Defines where Terraform state is stored. |

**Why:** Separating infrastructure code from deployment configuration allows all team members to reuse the same Terraform code while deploying to their own Azure environments.

### 4.16.2 Retrieve Azure account identifiers

Execute:

```powershell
$subscriptionId = az account show --query id -o tsv
$tenantId = az account show --query tenantId -o tsv
$operatorObjectId = az ad signed-in-user show --query id -o tsv
```

**Why:** Terraform needs these identifiers to target the correct Azure Subscription, authenticate with Microsoft Entra ID and assign permissions to the authorized development operator.

### 4.16.3 Create adam-dev.tfvars

From your current `app-service` directory, execute the following PowerShell command:

```powershell
@"
# Azure account configuration
subscription_id = "$subscriptionId"
tenant_id       = "$tenantId"

# Environment configuration
deployment_name = "adam-dev"
location        = "eastasia"
use_oidc        = false

# Network
vnet_cidr = "10.10.0.0/16"

# Container Registry
acr_sku = "Basic"

# PostgreSQL
postgres_sku                    = "B_Standard_B1ms"
postgres_zone                   = null
postgres_storage_mb             = 32768
postgres_storage_tier           = "P4"
postgres_auto_grow              = false
postgres_backup_retention_days  = 7
postgres_admin_password_version = 1

# Key Vault
key_vault_sku = "standard"

# App Service
app_service_sku = "B1"
app_image       = "skillpulse:bootstrap"
app_enabled     = false
app_public_url  = null

# RBAC
bootstrap_operator_object_id = "$operatorObjectId"

# Monitoring
log_retention_days = 30
log_daily_quota_gb = 0.5
"@ | Set-Content -Path adam-dev.tfvars -Encoding ascii
```

**Why:** This file contains all the environment-specific configuration required for our initial Adam DEV deployment.

#### Selected infrastructure configuration

| **Azure Resource** | **Configuration** |
| --- | --- |
| Resource Group | `rg-skillpulse-adam-dev` |
| Region | East Asia |
| Virtual Network | `10.10.0.0/16` |
| ACR | Basic |
| PostgreSQL | B_Standard_B1ms, 32 GiB |
| Key Vault | Standard |
| App Service Plan | Linux B1 |
| App Service | Initially disabled |
| Log Retention | 30 days |

These are our initial development specifications. We will verify regional availability, subscription restrictions and costs before deployment.

**Important:** Do not add the PostgreSQL administrator password to this file. We will supply that password securely at runtime using our ephemeral Terraform variable.

### 4.16.4 Create outputs.tf

Create a new file named `outputs.tf`.

```hcl
output "resource_group_name" {
  description = "Application infrastructure resource group."
  value       = azurerm_resource_group.main.name
}

output "virtual_network_name" {
  description = "Virtual network name."
  value       = azurerm_virtual_network.main.name
}

output "administration_subnet_id" {
  description = "Subnet reserved for private administration."
  value       = azurerm_subnet.administration.id
}

output "deployment_environment" {
  description = "Current SkillPulse deployment environment."
  value       = var.deployment_name
}
```

**Why:** These general outputs will simplify future infrastructure management, database initialization and GitHub Actions automation.

### 4.16.5 Verify Git exclusion

Execute:

```powershell
git check-ignore -v adam-dev.tfvars adam-dev.tfbackend
```

Both files should be excluded by `.gitignore`.

**Why:** The GitHub Repository should contain reusable infrastructure code, while environment-specific configurations are maintained separately.

### 4.16.6 Format and validate the configuration

Execute:

```powershell
terraform fmt
terraform validate
```

Then check the Git status:

```powershell
git status --short
```

Verify that no state files, private configuration files or backend metadata are listed as files to be committed.

## Step 4.17 — Verify Azure Deployment Prerequisites

Before running our first Terraform plan, we need to check whether your Azure subscription supports the resources we intend to deploy.

### 4.17.1 — Verify the Git working directory

Run:

```powershell
git status --short --untracked-files=all
```

**Why?**

We want to confirm that only the reusable Terraform configuration files are visible to Git, and that environment-specific files, Terraform state and local provider files remain excluded.

### 4.17.2 — Verify environment isolation

Run:

```powershell
az account show --output table

az group exists --name rg-skillpulse-adam-dev

az group exists --name rg-skillpulse-dev
```

Expected results for the two resource groups:

| **Resource group** | **Expected result** |
| --- | --- |
| `rg-skillpulse-adam-dev` | `false` |
| `rg-skillpulse-dev` | `true` |

**Why?**

We are building a completely independent environment rather than modifying the existing VM infrastructure.

![4.17.2 — Verify environment isolation — reference image (original page 99)](../images/app-service-migration/page-099-image-01.png)

### 4.17.3 — Check Azure Resource Provider registration

Run:

```powershell
$providers = @(
    "Microsoft.Resources",
    "Microsoft.Network",
    "Microsoft.Storage",
    "Microsoft.ContainerRegistry",
    "Microsoft.DBforPostgreSQL",
    "Microsoft.KeyVault",
    "Microsoft.Web",
    "Microsoft.ManagedIdentity",
    "Microsoft.Authorization",
    "Microsoft.OperationalInsights",
    "Microsoft.Insights"
)

$providerStatus = foreach ($provider in $providers) {
    [PSCustomObject]@{
        Provider = $provider
        Status = (az provider show `
            --namespace $provider `
            --query registrationState `
            --output tsv)
    }
}

$providerStatus | Format-Table -AutoSize
```

**Why?**

An Azure Resource Provider allows Azure Resource Manager to manage a particular category of resources within your subscription.

For example:

| **Resource Provider** | **Purpose** |
| --- | --- |
| Microsoft.Web | App Service |
| Microsoft.Network | Virtual networks and private endpoints |
| Microsoft.DBforPostgreSQL | PostgreSQL Flexible Server |
| Microsoft.ContainerRegistry | Container Registry |
| Microsoft.KeyVault | Secrets management |
| Microsoft.Authorization | RBAC |
| Microsoft.ManagedIdentity | Managed identities |
| Microsoft.OperationalInsights | Log Analytics |
| Microsoft.Insights | Application Insights and monitoring |

We previously configured Terraform with `resource_provider_registrations = "none"` because we want explicit control over which Azure services are registered.

If any provider is `NotRegistered`, we will review it before registering it.

### 4.17.4 — Check App Service availability

Run:

```powershell
az appservice list-locations `
    --sku B1 `
    --linux-workers-enabled `
    --output table
```

Check whether **East Asia** appears in the results. This command lists regions supporting the selected App Service plan SKU.

**Why?**

We selected Linux Basic B1 for hosting our Docker container with VNet integration. We need to check its regional availability before attempting deployment.

### 4.17.5 — Check PostgreSQL availability

Run:

```powershell
az postgres flexible-server list-skus `
    --location eastasia `
    --output json |
    Select-String -SimpleMatch "B1ms" -Context 2,4
```

**Why?**

We selected `B_Standard_B1ms` as our PostgreSQL compute SKU to keep development costs low.

This command checks the available PostgreSQL SKUs in East Asia.

Regional availability does not, however, guarantee sufficient capacity or quota for your subscription.

### Step 4.17.7 — Register Missing Azure Resource Providers

Two required providers have not been registered in your Azure subscription.

| **Resource Provider** | **Required for** |
| --- | --- |
| `Microsoft.Web` | App Service Plan and Web App |
| `Microsoft.OperationalInsights` | Log Analytics Workspace |

#### 1. Register Microsoft.Web

```powershell
az provider register `
    --namespace Microsoft.Web `
    --wait
```

#### 2. Register Microsoft.OperationalInsights

```powershell
az provider register `
    --namespace Microsoft.OperationalInsights `
    --wait
```

The `--wait` parameter instructs Azure CLI to wait until registration finishes.

**Why are we doing this?**

Azure needs the relevant Resource Providers registered before Terraform can provision their resources.

Previously, SkillPulse used a Virtual Machine, so your subscription did not necessarily require `Microsoft.Web`.

Now that we are migrating to Azure App Service and introducing centralized logging, we need both providers.

Registering them does not create billable App Service or Log Analytics resources, and it does not modify your existing VM deployment.

#### 3. Verify the registration status

```powershell
az provider show `
    --namespace Microsoft.Web `
    --query registrationState `
    --output tsv

az provider show `
    --namespace Microsoft.OperationalInsights `
    --query registrationState `
    --output tsv
```

Expected output:

```text
Registered
Registered
```

## Step 4.18 — Generate and Review the First Terraform Execution Plan

We are now ready to prepare the deployment of the new Adam DEV environment.

### 4.18.1 — Confirm the Terraform remote backend

Run:

```powershell
$backend = (Get-Content .terraform/terraform.tfstate -Raw |
    ConvertFrom-Json).backend

$backend.type
$backend.config.storage_account_name
$backend.config.container_name
$backend.config.key
```

Expected output:

```text
azurerm
stspadamtfd5b4a7241873
tfstate
skillpulse.tfstate
```

**Why?**

Before generating an execution plan, we must ensure Terraform is connected to the correct environment's state storage.

Using the wrong Terraform backend could cause unintended modifications to another environment.

### 4.18.2 — Generate the Terraform plan with a secure PostgreSQL password

Prepare a new, strong PostgreSQL administrator password and save it securely in your password manager.

Do not reuse your existing VM environment's database password.

Run:

```powershell
$securePassword = Read-Host `
    "Enter the new Adam DEV PostgreSQL admin password" `
    -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new(
            "",
            $securePassword
        ).Password

    terraform plan `
        -var-file="adam-dev.tfvars" `
        -out="adam-dev.tfplan" `
        -input=false

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform plan failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password `
        -ErrorAction SilentlyContinue

    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

**Why?**

Our Terraform configuration uses an ephemeral variable and a write-only argument for the PostgreSQL administrator password.

```hcl
variable "postgres_admin_password" {
  type      = string
  sensitive = true
  ephemeral = true
  nullable  = false
}
```

This design prevents the password from being persisted in Terraform state and plan files.

The PowerShell script:

- Accepts the password without displaying it.
- Temporarily passes it to Terraform through an environment variable.
- Generates the execution plan.
- Removes the temporary environment variable after execution.

Keep the password securely because we will need to supply it again during `terraform apply`.

Note that the environment variable temporarily contains the plaintext password during execution. We should avoid debugging or logging sensitive environment variables.

### 4.18.3 — Understand the Terraform execution plan

Terraform follows this process:

![4.18.3 — Understand the Terraform execution plan — reference image (original page 108)](../images/app-service-migration/page-108-image-01.png)

The `terraform plan` command previews the infrastructure changes without provisioning the planned application resources.

Because this is a completely new environment, we expect a result similar to:

```text
Plan: XX to add, 0 to change, 0 to destroy.
```

| **Terraform action** | **Expected** |
| --- | --- |
| `+` Create | Yes |
| `~` Modify | No |
| `-` Destroy | No |
| `-/+` Replace | No |

### 4.18.4 — Review the saved plan

If the plan succeeds, run:

```powershell
terraform show -no-color adam-dev.tfplan |
    Select-String -Pattern "^\s+# ","^Plan:"
```

This displays the proposed resource actions and the plan summary without displaying every resource property.

Also verify that the plan file is excluded from Git:

```powershell
git check-ignore -v adam-dev.tfplan
```

**Why?**

Saved Terraform plan files can contain sensitive configuration information, even when particular values are hidden from terminal output. They should not be committed to GitHub.

## Step 4.20 — Deploy Adam DEV Infrastructure

### 4.20.1 — Final pre-deployment verification

Run:

```powershell
git branch --show-current

az group exists --name rg-skillpulse-adam-dev

terraform show -no-color adam-dev.tfplan |
    Select-String -Pattern "^Plan:"
```

Expected output:

```text
feature/adam/app-service-migration
false
Plan: 36 to add, 0 to change, 0 to destroy.
```

**Why?**

This is our final safety check to ensure we are working on the correct feature branch and deploying a new environment without modifying existing infrastructure.

If the results differ, stop before proceeding.

### 4.20.2 — Apply the reviewed Terraform plan

Run:

```powershell
$securePassword = Read-Host `
    "Enter your Adam DEV PostgreSQL admin password" `
    -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new(
            "",
            $securePassword
        ).Password

    terraform apply `
        -input=false `
        "adam-dev.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform apply failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password `
        -ErrorAction SilentlyContinue

    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Enter the PostgreSQL administrator password you prepared during the planning stage.

**Why are we supplying the password again?**

Because we configured the password as an ephemeral variable, Terraform intentionally does not retain its value in the saved plan. It must be supplied again during the apply stage.

**Why use the saved plan instead of a normal** `terraform apply`**?**

A saved plan ensures Terraform executes the changes that we have already reviewed, rather than generating a new execution plan. Applying a saved plan does not require another interactive confirmation.

### 4.20.3 — Understand the deployment sequence

Terraform automatically determines resource dependencies and creates independent resources in parallel.

![4.20.3 — Understand the deployment sequence — reference image (original page 112)](../images/app-service-migration/page-112-image-01.png)

The deployment may take several minutes or longer, particularly when provisioning PostgreSQL Flexible Server and App Service.

Expected final result:

```text
Apply complete! Resources: 36 added, 0 changed, 0 destroyed.
```

If Azure encounters an error, do not immediately rerun the saved plan. Some resources may already have been created, and we will need to review the updated Terraform state.

### 4.20.4 — Verify deployed Azure resources

After a successful apply, run:

```powershell
az group exists --name rg-skillpulse-adam-dev
```

Expected result:

```text
true
```

Next, list the new resources:

```powershell
az resource list `
    --resource-group rg-skillpulse-adam-dev `
    --output table
```

Finally, verify the Terraform state:

```powershell
terraform state list
```

**Why?**

We are verifying the deployment from two perspectives:

- **Azure CLI:** confirms which resources actually exist in Azure.
- **Terraform state:** confirms which resources Terraform manages.

The Azure resource list may contain a different number of entries from Terraform state because Terraform also manages objects such as subnet associations, databases and RBAC assignments.

## Step 4.21 — Post-Deployment Infrastructure and Security Verification

Before deploying the application, we need to verify that Azure has implemented our intended security architecture.

### 4.21.1 — Retrieve resource names from Terraform

Run:

```powershell
$rg = terraform output -raw resource_group_name
$app = terraform output -raw app_service_name
$acr = terraform output -raw acr_name
$vault = terraform output -raw key_vault_name
$pg = terraform output -raw postgres_server_name
$appPrincipalId = terraform output -raw app_service_principal_id
```

**Why?**

We retrieve resource names dynamically instead of hardcoding them.

This allows Arun and Hanita to reuse the same commands in their own independently deployed environments.

### 4.21.2 — Verify Azure App Service

Run:

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,State:state,Enabled:enabled,HttpsOnly:httpsOnly,Identity:identity.type}" `
    --output table
```

Then verify VNet integration:

```powershell
az webapp vnet-integration list `
    --name $app `
    --resource-group $rg `
    --output table
```

**Why?**

We want to confirm that App Service has:

- HTTPS enforcement enabled.
- A system-assigned managed identity.
- Integration with the new Adam DEV virtual network.
- The application disabled until initialization is complete.

VNet integration allows our App Service to access private backend resources.

### 4.21.3 — Verify PostgreSQL security

Run:

```powershell
az postgres flexible-server show `
    --name $pg `
    --resource-group $rg `
    --query "{Name:name,State:state,Version:version,SKU:sku.name,PublicAccess:network.publicNetworkAccess}" `
    --output table
```

Expected configuration:

| **Property** | **Expected value** |
| --- | --- |
| State | Ready |
| Version | 16 |
| SKU | Standard_B1ms |
| PublicAccess | Disabled |

**Why?**

Our PostgreSQL server should not be directly accessible from the public Internet. SkillPulse will communicate with it through the private virtual network.

### 4.21.4 — Verify Key Vault security

Run:

```powershell
az keyvault show `
    --name $vault `
    --resource-group $rg `
    --query "{Name:name,PublicAccess:properties.publicNetworkAccess,RBAC:properties.enableRbacAuthorization}" `
    --output table
```

Then verify the private endpoint:

```powershell
az network private-endpoint show `
    --name pe-skillpulse-vault-adam-dev `
    --resource-group $rg `
    --query "privateLinkServiceConnections[0].privateLinkServiceConnectionState.status" `
    --output tsv
```

Expected configuration:

| **Property** | **Expected value** |
| --- | --- |
| Public access | Disabled |
| RBAC | True |
| Private endpoint connection | Approved |

**Why?**

Key Vault stores sensitive application credentials. We want access controlled through Microsoft Entra ID, Azure RBAC and private networking.

### 4.21.5 — Verify Container Registry security

Run:

```powershell
az acr show `
    --name $acr `
    --resource-group $rg `
    --query "{Name:name,SKU:sku.name,AdminEnabled:adminUserEnabled,RoleMode:roleAssignmentMode}" `
    --output table
```

**Why?**

We configured App Service to pull Docker images using its managed identity rather than using a registry username and password.

We also need to verify the registry's role assignment mode. Azure Container Registry does not honor the traditional `AcrPull` and `AcrPush` roles when ABAC repository permissions are enabled.

Our current Terraform configuration uses these traditional RBAC roles, so we must confirm compatibility before pushing the Docker image.

### 4.21.6 — Verify managed identity permissions

Run:

```powershell
$acrId = terraform output -raw acr_id
$vaultId = terraform output -raw key_vault_id

az role assignment list `
    --scope $acrId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output tsv

az role assignment list `
    --scope $vaultId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output tsv
```

Expected output:

```text
AcrPull
Key Vault Secrets User
```

**Why?**

We are implementing the principle of least privilege.

![4.21.6 — Verify managed identity permissions — reference image (original page 119)](../images/app-service-migration/page-119-image-01.png)

App Service is intended to have permission to pull container images and read secrets, without granting it permission to administer either resource.

---

[← Previous: Step 4](step-04a-terraform-resources.md) | [Table of Contents](README.md) | [Next: Step 4 (continued) →](step-04c-initialize-dev-application.md)
