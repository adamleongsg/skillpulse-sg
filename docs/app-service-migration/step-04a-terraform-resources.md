# Step 4 — Develop the App Service Terraform Configuration

[← Previous: Step 3](step-03-infrastructure-design.md) | [Table of Contents](README.md) | [Next: Step 4 (continued) →](step-04b-backend-and-dev-deployment.md)

**In this chapter**

- [4.1 Copy the reusable configuration files](#41-copy-the-reusable-configuration-files)
- [4.2 Create providers.tf](#42-create-providerstf)
- [4.3 Create variables.tf](#43-create-variablestf)
- [4.4 Create main.tf](#44-create-maintf)
- [4.5 Initialize and validate Terraform](#45-initialize-and-validate-terraform)
- [Step 4.6 — Configure the Virtual Network and Subnets](#step-46--configure-the-virtual-network-and-subnets)
- [Step 4.7 — Configure Azure Container Registry (ACR)](#step-47--configure-azure-container-registry-acr)
- [Step 4.8 — Configure Azure PostgreSQL Flexible Server](#step-48--configure-azure-postgresql-flexible-server)
- [Step 4.9 — Configure Azure Key Vault, Private Endpoint and Private DNS](#step-49--configure-azure-key-vault-private-endpoint-and-private-dns)
- [Step 4.10 — Configure Azure App Service and App Service Plan](#step-410--configure-azure-app-service-and-app-service-plan)
- [Step 4.11 — Configure Managed Identity and Azure RBAC](#step-411--configure-managed-identity-and-azure-rbac)
- [Step 4.12 — Configure Network Security Groups (NSGs)](#step-412--configure-network-security-groups-nsgs)
- [Step 4.13 — Configure Azure Monitor and Log Analytics](#step-413--configure-azure-monitor-and-log-analytics)

---

We will build the new Terraform configuration incrementally rather than writing all the resources at once.

## 4.1 Copy the reusable configuration files

From the project root, run:

```powershell
Copy-Item infra/terraform/foundation/versions.tf infra/terraform/app-service/
Copy-Item infra/terraform/foundation/.gitignore infra/terraform/app-service/
Copy-Item infra/terraform/foundation/.terraform.lock.hcl infra/terraform/app-service/
```

**Why:**

- `versions.tf` defines the required Terraform and Azure provider versions.
- `.gitignore` prevents sensitive state files, variable files and Terraform plans from being committed to GitHub.
- `.terraform.lock.hcl` preserves provider dependency versions for consistent deployments across team members.

Reusing these files avoids unnecessary configuration changes.

## 4.2 Create providers.tf

Inside `infra/terraform/app-service/`, create a file named `providers.tf`.

```hcl
provider "azurerm" {
  features {
    key_vault {
      purge_soft_delete_on_destroy    = false
      recover_soft_deleted_key_vaults = false
    }
  }

  subscription_id = var.subscription_id
  tenant_id       = var.tenant_id

  resource_provider_registrations = "none"

  use_cli  = !var.use_oidc
  use_oidc = var.use_oidc
  use_msi  = false
}
```

**Why:** The AzureRM provider allows Terraform to communicate with Azure Resource Manager and manage Azure resources.

Unlike our existing VM configuration, this provider supports two authentication methods:

| **Authentication** | **Usage** |
| --- | --- |
| Azure CLI | Local development and manual deployment |
| OIDC | Future GitHub Actions automated deployment |

When `use_oidc` is `false`, Terraform uses our local Azure CLI authentication. Later, GitHub Actions will use OIDC with a separately configured Azure deployment identity.

Automatic resource provider registration is disabled, as in your existing configuration. We will verify the required Azure resource providers before deployment.

## 4.3 Create variables.tf

Create another file named `variables.tf`.

```hcl
variable "subscription_id" {
  description = "Azure subscription ID."
  type        = string
  nullable    = false
}

variable "tenant_id" {
  description = "Microsoft Entra tenant ID."
  type        = string
  nullable    = false
}

variable "location" {
  description = "Azure deployment region."
  type        = string
  default     = "eastasia"
}

variable "deployment_name" {
  description = "Unique deployment environment name."
  type        = string

  validation {
    condition = contains([
      "adam-dev",
      "arun-dev",
      "hanita-dev",
      "production"
    ], var.deployment_name)

    error_message = "Select a valid SkillPulse environment."
  }
}

variable "use_oidc" {
  description = "Enable OIDC authentication for CI/CD."
  type        = bool
  default     = false
}
```

**Why:** Variables allow us to reuse the same Terraform code across multiple environments without hardcoding environment-specific information.

For example:

| **Environment** | `deployment_name` |
| --- | --- |
| Adam DEV | `adam-dev` |
| Arun DEV | `arun-dev` |
| Hanita DEV | `hanita-dev` |
| Adam PROD | `production` |

Each environment will supply its own Azure Subscription ID, Tenant ID and deployment parameters.

This is the foundation of our future **Fully Isolated Multi-Environment Architecture**.

## 4.4 Create main.tf

Create a file named `main.tf`.

```hcl
locals {
  name_prefix = "skillpulse-${var.deployment_name}"

  name_suffix = substr(
    sha256("${var.subscription_id}:${var.deployment_name}"),
    0,
    12
  )

  tags = {
    Project     = "SkillPulse-SG"
    Environment = var.deployment_name
    ManagedBy   = "Terraform"
    Purpose     = "Generation-Capstone"
  }
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${local.name_prefix}"
  location = var.location
  tags     = local.tags
}
```

**Why:** This file establishes centralized resource naming, resource tagging and an independent Azure Resource Group for each environment.

The `name_suffix` generates a consistent identifier based on the subscription and deployment name. We will use it later for resources that require globally unique names, such as ACR, Key Vault and App Service.

### Planned Resource Groups

![Planned Resource Groups — reference image (original page 20)](../images/app-service-migration/page-020-image-01.png)

Notice that the new Adam development resource group has a different name from our existing VM resource group. This prevents accidental resource naming conflicts.

## 4.5 Initialize and validate Terraform

Your new directory should now contain:

```text
app-service/
├── .gitignore
├── .terraform.lock.hcl
├── versions.tf
├── providers.tf
├── variables.tf
└── main.tf
```

Navigate into the directory:

```powershell
cd infra/terraform/app-service
```

Initialize Terraform:

```powershell
terraform init
```

**Why:** Terraform initialization downloads the required providers and prepares the working directory. It does not create Azure infrastructure.

Format the configuration:

```powershell
terraform fmt
```

**Why:** This ensures that our Terraform code follows consistent formatting standards.

Validate the configuration:

```powershell
terraform validate
```

**Why:** This checks the Terraform syntax and configuration for errors before we attempt to provision any Azure resources.

Expected result:

```text
Success! The configuration is valid.
```

## Step 4.6 — Configure the Virtual Network and Subnets

Unlike our previous VM architecture, Azure App Service requires VNet Integration to communicate privately with resources inside our virtual network.

We will create three dedicated subnets.

![Step 4.6 — Configure the Virtual Network and Subnets — reference image (original page 23)](../images/app-service-migration/page-023-image-01.png)

### 4.6.1 Plan the IP address ranges

Our existing VM environment uses `10.0.0.0/16`.

For the new architecture, we will assign a different address space to each environment.

| **Environment** | **VNet CIDR** |
| --- | --- |
| Existing VM | `10.0.0.0/16` |
| Adam DEV | `10.10.0.0/16` |
| Arun DEV | `10.20.0.0/16` |
| Hanita DEV | `10.30.0.0/16` |
| Production | `10.40.0.0/16` |

**Why:** Using non-overlapping IP address ranges makes troubleshooting easier and avoids address conflicts if we need to establish controlled network connectivity between environments in the future.

We will not configure VNet Peering between these environments. They will remain independent.

### 4.6.2 Update variables.tf

Open the existing `variables.tf` and append:

```hcl
variable "vnet_cidr" {
  description = "Private IPv4 address space for the environment."
  type        = string
  nullable    = false

  validation {
    condition = (
      can(cidrnetmask(var.vnet_cidr)) &&
      startswith(var.vnet_cidr, "10.") &&
      endswith(var.vnet_cidr, "/16")
    )

    error_message = "Use a valid private 10.x.x.x/16 IPv4 CIDR."
  }
}
```

**Why:** Instead of hardcoding the network address, we define it as an input variable. This allows all four environments to reuse the same Terraform configuration while maintaining separate IP address ranges.

### 4.6.3 Create network.tf

Inside `infra/terraform/app-service/`, create `network.tf`.

```hcl
resource "azurerm_virtual_network" "main" {
  name                = "vnet-${local.name_prefix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  address_space       = [var.vnet_cidr]
  tags                = local.tags
}

resource "azurerm_subnet" "app_service" {
  name                 = "snet-app-service"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 10, 4)]

  delegation {
    name = "app-service-delegation"

    service_delegation {
      name    = "Microsoft.Web/serverFarms"
      actions = ["Microsoft.Network/virtualNetworks/subnets/action"]
    }
  }
}

resource "azurerm_subnet" "database" {
  name                 = "snet-postgresql"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 8, 2)]

  service_endpoints = ["Microsoft.Storage"]

  delegation {
    name = "postgresql-delegation"

    service_delegation {
      name    = "Microsoft.DBforPostgreSQL/flexibleServers"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}

resource "azurerm_subnet" "private_endpoint" {
  name                 = "snet-private-endpoints"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 8, 3)]

  private_endpoint_network_policies = "Disabled"
}
```

#### Why do we need three subnets?

| **Subnet** | **Purpose** |
| --- | --- |
| `snet-app-service` | Provides outbound private network connectivity for App Service. |
| `snet-postgresql` | Hosts PostgreSQL Flexible Server using private VNet access. |
| `snet-private-endpoints` | Hosts private endpoint network interfaces for services such as Key Vault. |

App Service and PostgreSQL require their respective subnet delegations. Keeping these subnets separate also allows us to manage networking and security independently.

#### Understanding cidrsubnet()

The Terraform `cidrsubnet()` function calculates subnet address ranges automatically from the parent network.

For example:

```text
cidrsubnet("10.10.0.0/16", 8, 2)
```

Result:

```text
10.10.2.0/24
```

| **Argument** | **Meaning** |
| --- | --- |
| `10.10.0.0/16` | Parent network |
| `8` | Additional network prefix bits: 16 + 8 = 24 |
| `2` | Subnet number |

This is more reusable than manually defining every subnet address for each environment.

![Understanding cidrsubnet() — reference image (original page 29)](../images/app-service-migration/page-029-image-01.png)

![Understanding cidrsubnet() — reference image (original page 29)](../images/app-service-migration/page-029-image-02.png)

![Understanding cidrsubnet() — reference image (original page 30)](../images/app-service-migration/page-030-image-01.png)

![Understanding cidrsubnet() — reference image (original page 30)](../images/app-service-migration/page-030-image-02.png)

### 4.6.4 Validate the configuration

Your directory should now contain:

```text
app-service/
├── .gitignore
├── .terraform.lock.hcl
├── versions.tf
├── providers.tf
├── variables.tf
├── main.tf
└── network.tf
```

Run:

```powershell
terraform fmt
terraform validate
```

**Why:** We validate each infrastructure component immediately after adding it. This makes troubleshooting easier because any new errors can be isolated to the latest code changes.

This is known as **incremental infrastructure development**.

We have deliberately selected non-overlapping private networks and a dedicated `/26` App Service integration subnet. These are design choices for our project, not mandatory address ranges.

## Step 4.7 — Configure Azure Container Registry (ACR)

ACR stores and distributes Docker images. Instead of building the SkillPulse application directly on an Azure VM, we will build a Docker image, publish it to ACR and deploy it to Azure App Service.

![Step 4.7 — Configure Azure Container Registry (ACR) — reference image (original page 32)](../images/app-service-migration/page-032-image-01.png)

**Why:** A container registry ensures that application images can be stored, versioned and consistently deployed. If a new version fails, we can redeploy an earlier image, provided its database changes remain compatible.

### 4.7.1 Update variables.tf

Append the following variable:

```hcl
variable "acr_sku" {
  description = "Azure Container Registry pricing tier."
  type        = string
  default     = "Basic"

  validation {
    condition = contains([
      "Basic",
      "Standard",
      "Premium"
    ], var.acr_sku)

    error_message = "Choose Basic, Standard or Premium."
  }
}
```

**Why:** Different environments may have different cost and performance requirements. Making the ACR pricing tier configurable allows us to reuse the same Terraform configuration without hardcoding the SKU.

| **Feature** | **Basic** | **Standard** | **Premium** |
| --- | --- | --- | --- |
| Included storage | 10 GiB | 100 GiB | 500 GiB |
| Managed Identity authentication | Yes | Yes | Yes |
| Private Endpoint | No | No | Yes |
| Suitable for our Capstone | Yes | Yes | Optional |

I have selected Basic as the default to reduce development costs. We can select Standard instead if your Azure subscription's free allowances make it more economical.

### 4.7.2 Create acr.tf

Inside `infra/terraform/app-service/`, create `acr.tf`.

```hcl
resource "azurerm_container_registry" "main" {
  name = "acrsp${replace(var.deployment_name, "-", "")}${local.name_suffix}"

  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = var.acr_sku

  admin_enabled                 = false
  anonymous_pull_enabled        = false
  public_network_access_enabled = true

  tags = local.tags
}
```

#### Understanding the configuration

| **Parameter** | **Purpose** |
| --- | --- |
| `name` | Generates a globally unique registry name. |
| `resource_group_name` | Places ACR inside the appropriate environment's resource group. |
| `location` | Deploys ACR in the selected Azure region. |
| `sku` | Determines the registry pricing tier. |
| `admin_enabled = false` | Disables shared administrator credentials. |
| `anonymous_pull_enabled = false` | Prevents unauthenticated image downloads. |
| `public_network_access_enabled = true` | Allows authenticated access through the public registry endpoint. |
| `tags` | Supports resource organization and management. |

The `replace()` function removes hyphens from our deployment name because ACR names must be alphanumeric.

For example:

```text
adam-dev → adamdev
```

#### Why enable public network access?

GitHub-hosted runners will need to publish Docker images to ACR.

A publicly reachable ACR endpoint does **not** mean that our container images are publicly accessible. Authentication and authorization are still required.

Using ACR Private Link would require the Premium tier and additional network connectivity for our deployment runners. For this project, we will retain authenticated public connectivity to reduce costs and complexity.

### 4.7.3 Create acr-outputs.tf

```hcl
output "acr_name" {
  description = "Azure Container Registry name."
  value       = azurerm_container_registry.main.name
}

output "acr_login_server" {
  description = "Azure Container Registry login server."
  value       = azurerm_container_registry.main.login_server
}

output "acr_id" {
  description = "Azure Container Registry resource ID."
  value       = azurerm_container_registry.main.id
}
```

**Why:** Terraform outputs allow us to retrieve important resource attributes after deployment.

Later, our GitHub Actions pipeline can use these outputs to identify the correct ACR, rather than hardcoding registry names in the workflow.

### 4.7.4 Understand the future access permissions

We will configure separate permissions for publishing and downloading container images.

| **Identity** | **Permission** | **Purpose** |
| --- | --- | --- |
| Local developer | `AcrPush` | Publish images during manual deployment |
| GitHub Actions deployment identity | `AcrPush` | Publish images during automated deployment |
| App Service Managed Identity | `AcrPull` | Download images to run the application |

These roles assume the registry uses RBAC Registry Permissions mode. We will verify the registry's authorization mode after provisioning and use the appropriate roles if ABAC repository permissions are enabled.

We will configure these role assignments later, after defining the relevant identities.

### 4.7.5 Validate the configuration

Our Terraform directory should now contain:

```text
app-service/
├── .gitignore
├── .terraform.lock.hcl
├── versions.tf
├── providers.tf
├── variables.tf
├── main.tf
├── network.tf
├── acr.tf
└── acr-outputs.tf
```

Run:

```powershell
terraform fmt
terraform validate
```

## Step 4.8 — Configure Azure PostgreSQL Flexible Server

PostgreSQL is responsible for storing persistent SkillPulse SG data, including user accounts, courses, jobs, applications and audit logs.

Unlike the hosting infrastructure, our database architecture does not require major changes when migrating from Azure VM to Azure App Service.

![Step 4.8 — Configure Azure PostgreSQL Flexible Server — reference image (original page 37)](../images/app-service-migration/page-037-image-01.png)

### 4.8.1 Reuse the existing database configuration

Our existing Terraform database configuration already includes:

- PostgreSQL 16 Flexible Server.
- Private DNS Zone.
- Private network connectivity.
- Automated database backups.
- Secure administrator password handling.
- Database deletion protection.

Therefore, we do not need to rewrite it.

From your current `app-service` directory, execute:

```powershell
Copy-Item ../foundation/database.tf .
Copy-Item ../foundation/database-outputs.tf .
```

**Why:** Reusing existing, previously validated infrastructure code reduces development time, maintains consistency and minimizes configuration errors.

This is an example of **Infrastructure as Code Reusability**.

We are copying only configuration files, not Terraform state files or database data.

### 4.8.2 Update variables.tf

Append the following variables:

```hcl
variable "postgres_sku" {
  description = "PostgreSQL Flexible Server compute SKU."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_zone" {
  description = "PostgreSQL availability zone."
  type        = string
  default     = null
}

variable "postgres_storage_mb" {
  description = "PostgreSQL storage capacity in MB."
  type        = number
  default     = 32768
}

variable "postgres_storage_tier" {
  description = "PostgreSQL storage performance tier."
  type        = string
  default     = "P4"
}

variable "postgres_auto_grow" {
  description = "Enable automatic database storage expansion."
  type        = bool
  default     = false
}

variable "postgres_backup_retention_days" {
  description = "Database backup retention period."
  type        = number
  default     = 7

  validation {
    condition = (
      var.postgres_backup_retention_days >= 7 &&
      var.postgres_backup_retention_days <= 35 &&
      floor(var.postgres_backup_retention_days) ==
      var.postgres_backup_retention_days
    )

    error_message = "Choose a whole number from 7 to 35."
  }
}

variable "postgres_admin_password_version" {
  description = "Write-only database password rotation version."
  type        = number
  default     = 1
}
```

**Why:** These variables allow each environment to configure its database capacity, availability and backup requirements independently.

Our initial development database configuration will be:

| **Configuration** | **Selected value** |
| --- | --- |
| PostgreSQL Version | 16 |
| Compute SKU | B_Standard_B1ms |
| Compute Tier | Burstable |
| Storage | 32 GiB |
| Storage Tier | P4 |
| Storage Auto-grow | Disabled |
| Backup Retention | 7 days |
| Availability Zone | Azure-selected |
| Public Access | Disabled |

The Burstable tier is appropriate for a small development or proof-of-concept database. For production workloads, we should reassess capacity and consider a General Purpose tier. SKU availability, quota and free allowances must also be verified before deployment.

### 4.8.3 Update the Private DNS Zone

Open the newly copied `database.tf`.

Find:

```hcl
name = "skillpulse.private.postgres.database.azure.com"
```

Replace it with:

```hcl
name = "skillpulse-${var.deployment_name}.private.postgres.database.azure.com"
```

**Why:** Private DNS resolves the PostgreSQL server hostname to its private network address, allowing App Service to connect to the database without exposing it to the public internet.

We are including the environment name to make the DNS zones easier to distinguish.

| **Environment** | **Private DNS Zone** |
| --- | --- |
| Adam DEV | `skillpulse-adam-dev.private.postgres.database.azure.com` |
| Arun DEV | `skillpulse-arun-dev.private.postgres.database.azure.com` |
| Hanita DEV | `skillpulse-hanita-dev.private.postgres.database.azure.com` |
| Production | `skillpulse-production.private.postgres.database.azure.com` |

Azure PostgreSQL Flexible Server private DNS zones must use the required `.postgres.database.azure.com` suffix for this deployment method.

### 4.8.4 Update the password rotation configuration

In the same `database.tf`, find:

```hcl
administrator_password_wo_version = 1
```

Replace it with:

```text
administrator_password_wo_version = var.postgres_admin_password_version
```

**Why:** Making the password version configurable allows us to perform controlled password rotation independently for each environment.

Your existing database configuration already contains an important security feature:

```hcl
variable "postgres_admin_password" {
  description = "Temporary runtime input from the operator's password manager. Never save in tfvars."
  type        = string
  sensitive   = true
  ephemeral   = true
  nullable    = false
}
```

It also uses:

```text
administrator_password_wo = var.postgres_admin_password
```

We will retain both configurations.

Terraform's ephemeral inputs and write-only resource arguments are designed to prevent these password values from being persisted in Terraform plan and state files.

This is particularly important because we will later store Terraform state remotely.

### 4.8.5 Understand the database security model

We will use two separate database accounts.

| **Account** | **Responsibility** |
| --- | --- |
| `skillpulse_admin` | Database administration and initial configuration |
| `skillpulse_app` | Application access to its own database schema |

The SkillPulse application will not use the database administrator account.

![4.8.5 Understand the database security model — reference image (original page 42)](../images/app-service-migration/page-042-image-01.png)

**Why:** This follows the **Principle of Least Privilege**. If the application is compromised, its database account should not have unnecessary server administration permissions.

Because there will no longer be a VM hosting the application, we must establish a secure database initialization mechanism with private network access in a later step. We will not open the database to the internet just to simplify administration.

### 4.8.6 Validate the configuration

Our directory should now contain:

```text
app-service/
├── .gitignore
├── .terraform.lock.hcl
├── versions.tf
├── providers.tf
├── variables.tf
├── main.tf
├── network.tf
├── acr.tf
├── acr-outputs.tf
├── database.tf
└── database-outputs.tf
```

Run:

```powershell
terraform fmt
terraform validate
```

#### Important design consideration

The copied database configuration includes:

```text
lifecycle {
  prevent_destroy = true
}
```

For now, keep this protection enabled.

Since our future development environments should support controlled resource cleanup, we will revisit the deletion protection strategy before implementing the automated destruction workflow. Production database protection must not be compromised.

No database passwords need to be entered at this validation stage.

## Step 4.9 — Configure Azure Key Vault, Private Endpoint and Private DNS

Azure Key Vault allows the application to retrieve sensitive information securely without storing database passwords in source code, Docker images or application environment files.

![Step 4.9 — Configure Azure Key Vault, Private Endpoint and Private DNS — reference image (original page 44)](../images/app-service-migration/page-044-image-01.png)

### 4.9.1 Copy the existing configuration

From your current `app-service` directory, execute:

```powershell
Copy-Item ../foundation/keyvault.tf .
Copy-Item ../foundation/keyvault-outputs.tf .
Copy-Item ../foundation/vault-private.tf .
Copy-Item ../foundation/vault-private-outputs.tf .
```

**Why:** Our previous VM architecture already uses Key Vault with Private Link. Most of this configuration can be reused because the Key Vault service itself does not depend on whether the application runs on a VM or App Service.

### 4.9.2 Update variables.tf

Append:

```hcl
variable "key_vault_sku" {
  description = "Azure Key Vault pricing tier."
  type        = string
  default     = "standard"

  validation {
    condition = contains([
      "standard",
      "premium"
    ], var.key_vault_sku)

    error_message = "Choose standard or premium."
  }
}
```

**Why:** The Standard tier meets our current requirements because SkillPulse uses Key Vault primarily for secret management. We do not currently require Premium hardware-protected key capabilities.

### 4.9.3 Update keyvault.tf

Replace the entire contents of the newly copied `keyvault.tf` with:

```hcl
resource "azurerm_key_vault" "main" {
  name = "kvsp${substr(replace(var.deployment_name, "-", ""), 0, 8)}${local.name_suffix}"

  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tenant_id           = var.tenant_id
  sku_name            = var.key_vault_sku

  rbac_authorization_enabled    = true
  soft_delete_retention_days    = var.deployment_name == "production" ? 90 : 7
  purge_protection_enabled      = var.deployment_name == "production"
  public_network_access_enabled = false

  network_acls {
    bypass         = "None"
    default_action = "Deny"
  }

  tags = local.tags
}
```

#### Why did we change the resource name?

Azure Key Vault names have a maximum length of 24 characters and must be globally unique.

Our previous naming convention would be too long when using environment names such as `hanita-dev` or `production`.

The new naming expression ensures that the generated name does not exceed this limit.

#### Why configure different deletion protection?

| **Security Configuration** | **DEV** | **Production** |
| --- | --- | --- |
| RBAC | Enabled | Enabled |
| Public network access | Disabled | Disabled |
| Soft-delete retention | 7 days | 90 days |
| Purge protection | Disabled | Enabled |
| Default network access | Deny | Deny |

Our development environments are intended for testing and controlled cleanup, while production requires stronger recovery protection.

However, even with purge protection disabled, a deleted DEV Key Vault retains its name during the soft-delete period unless it is deliberately purged. We will account for this in our future environment cleanup and recreation workflow.

We have also removed the existing role assignment that assumes deployment by an interactive Azure user. Our new architecture must support both local Azure CLI authentication and GitHub Actions OIDC identities.

We will configure those permissions separately.

### 4.9.4 Update vault-private.tf

Open the newly copied `vault-private.tf`.

Find:

```text
subnet_id = azurerm_subnet.app.id
```

Replace it with:

```text
subnet_id = azurerm_subnet.private_endpoint.id
```

**Why:** In our previous VM architecture, the Key Vault Private Endpoint was placed in the application subnet.

In the new architecture, App Service requires a dedicated integration subnet. Therefore, the Key Vault Private Endpoint must use our separate private endpoint subnet.

#### Retain the existing Private DNS configuration

Do not change this DNS zone name:

```hcl
name = "privatelink.vaultcore.azure.net"
```

Unlike our PostgreSQL private DNS zone, this is the service-specific DNS zone used by Azure Key Vault Private Link.

Each environment will have its own instance of this DNS zone, linked only to its respective virtual network.

### 4.9.5 Understand the security layers

Our architecture uses multiple security controls to protect database credentials.

| **Security Layer** | **Implementation** |
| --- | --- |
| Authentication | Microsoft Entra ID and Managed Identity |
| Authorization | Azure RBAC |
| Network Security | Private Endpoint |
| Public Access | Disabled |
| DNS Resolution | Private DNS Zone |
| Data Recovery | Soft Delete |
| Production Deletion Protection | Purge Protection |

**Why:** Network security alone is not sufficient. Even if a resource can connect to the private endpoint, it must still have the appropriate identity and permissions to retrieve secrets.

This is known as **Defense in Depth**.

### 4.9.6 Validate the configuration

Our directory structure should now look like this:

```text
app-service/
├── .gitignore
├── .terraform.lock.hcl
├── versions.tf
├── providers.tf
├── variables.tf
├── main.tf
├── network.tf
├── acr.tf
├── acr-outputs.tf
├── database.tf
├── database-outputs.tf
├── keyvault.tf
├── keyvault-outputs.tf
├── vault-private.tf
└── vault-private-outputs.tf
```

Execute:

```powershell
terraform fmt
terraform validate
```

For now, we have only defined an empty Key Vault and its private networking configuration. Secret creation, identity permissions and secure database initialization are still pending.

## Step 4.10 — Configure Azure App Service and App Service Plan

Before writing the Terraform configuration, it is important to understand the difference between these two Azure resources.

| **Azure Resource** | **Purpose** |
| --- | --- |
| App Service Plan | Provides the underlying compute resources, including CPU, memory and scaling capacity. |
| Azure App Service | Hosts and runs our SkillPulse SG application using those compute resources. |

![Step 4.10 — Configure Azure App Service and App Service Plan — reference image (original page 50)](../images/app-service-migration/page-050-image-01.png)

### 4.10.1 Update variables.tf

Append the following variables:

```hcl
variable "app_service_sku" {
  description = "Azure App Service Plan pricing tier."
  type        = string
  default     = "B1"

  validation {
    condition = contains([
      "B1", "B2", "B3",
      "S1", "S2", "S3"
    ], var.app_service_sku)

    error_message = "Choose a supported Basic or Standard SKU."
  }
}

variable "app_image" {
  description = "Container repository and image tag."
  type        = string
  default     = "skillpulse:bootstrap"
}

variable "app_enabled" {
  description = "Enable the application after deployment preparation."
  type        = bool
  default     = false
}

variable "app_public_url" {
  description = "Optional custom HTTPS application URL."
  type        = string
  default     = null
}
```

**Why:** We want to control the compute capacity, Docker image version, application startup and public URL independently for each environment.

The Basic B1 tier supports VNet Integration, which is essential for connecting to our private PostgreSQL database and Key Vault. The Free tier does not support this requirement.

The `bootstrap` image tag is a temporary placeholder. We will replace it with a real image version after publishing our first Docker image to ACR.

We also set `app_enabled` to `false` initially because the application image, database user and secrets are not ready yet.

### 4.10.2 Update main.tf

Inside the existing `locals` block, add:

```hcl
app_service_name = "app-${local.name_prefix}-${local.name_suffix}"
```

**Why:** Azure App Service requires a globally unique application name. Defining it centrally allows us to reuse the same value when configuring the application and its public URL.

### 4.10.3 Create app-service.tf

Create a new file named `app-service.tf`.

First, define the App Service Plan:

```hcl
resource "azurerm_service_plan" "main" {
  name                = "asp-${local.name_prefix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  os_type = "Linux"
  sku_name = var.app_service_sku

  tags = local.tags
}
```

**Why:** Our Dockerfile uses a Linux-based Python image, so we need a Linux App Service Plan.

Next, in the same file, add the App Service configuration:

```hcl
resource "azurerm_linux_web_app" "main" {
  name                = local.app_service_name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  service_plan_id     = azurerm_service_plan.main.id

  enabled                       = var.app_enabled
  https_only                    = true
  public_network_access_enabled = true

  ftp_publish_basic_authentication_enabled       = false
  webdeploy_publish_basic_authentication_enabled = false

  virtual_network_subnet_id = azurerm_subnet.app_service.id

  identity {
    type = "SystemAssigned"
  }

  site_config {
    always_on     = true
    http2_enabled = true
    ftps_state    = "Disabled"

    minimum_tls_version     = "1.2"
    scm_minimum_tls_version = "1.2"

    vnet_route_all_enabled = true

    health_check_path                 = "/api/health"
    health_check_eviction_time_in_min = 5

    container_registry_use_managed_identity = true

    application_stack {
      docker_image_name   = var.app_image
      docker_registry_url = "https://${azurerm_container_registry.main.login_server}"
    }
  }

  app_settings = {
    WEBSITES_PORT = "8080"

    SKILLPULSE_ENV = "azure"

    KEY_VAULT_URL = azurerm_key_vault.main.vault_uri

    DB_PASSWORD_SECRET_NAME = "postgres-password"
    DB_HOST                 = azurerm_postgresql_flexible_server.main.fqdn
    DB_PORT                 = "5432"
    DB_NAME                 = azurerm_postgresql_flexible_server_database.skillpulse.name
    DB_USER                 = "skillpulse_app"

    DB_SSLROOTCERT = "/etc/ssl/certs/ca-certificates.crt"

    SKILLPULSE_SECURE_COOKIE = "1"

    SKILLPULSE_PUBLIC_URL = coalesce(
      var.app_public_url,
      "https://${local.app_service_name}.azurewebsites.net/"
    )
  }

  tags = local.tags
}
```

#### Understanding the configuration

| **Configuration** | **Purpose** |
| --- | --- |
| `service_plan_id` | Connects the application to its compute resources. |
| `enabled` | Controls whether the application can run. |
| `https_only` | Enforces encrypted website access. |
| `virtual_network_subnet_id` | Integrates App Service with the dedicated VNet subnet. |
| `SystemAssigned` | Creates an Azure Managed Identity for the application. |
| `always_on` | Keeps the running application loaded instead of allowing it to become idle. |
| `minimum_tls_version` | Requires TLS 1.2 or later. |
| `ftps_state` | Disables unnecessary FTP deployment access. |
| `health_check_path` | Allows App Service to monitor application health. |
| `application_stack` | Specifies the Docker container image and registry. |
| `app_settings` | Supplies runtime configuration to the application. |

### 4.10.4 Understand the container port configuration

Our existing Dockerfile contains:

```text
ENV HOST=0.0.0.0 \
    PORT=8080

EXPOSE 8080
```

We therefore configured:

```hcl
WEBSITES_PORT = "8080"
```

**Why:** App Service must know which internal container port receives HTTP requests. For the classic custom-container configuration we are using, this setting routes those requests to port 8080.

![4.10.4 Understand the container port configuration — reference image (original page 56)](../images/app-service-migration/page-056-image-01.png)

We no longer need to configure and maintain Nginx as the reverse proxy on our own VM.

### 4.10.5 Understand the database certificate configuration

Previously, our VM supplied a trusted CA bundle using a Docker bind mount:

```text
/run/certs/azure-postgres-root.pem
```

The proposed App Service configuration instead uses the container's operating system CA bundle:

```text
/etc/ssl/certs/ca-certificates.crt
```

**Why:** We no longer have the same VM filesystem and bind-mount configuration.

We will verify that this certificate bundle exists inside the built Docker image and contains the required trusted roots before deployment. PostgreSQL TLS hostname and certificate verification will remain enabled.

We must also test the application's trusted-proxy behaviour because App Service's managed frontend differs from our previous Nginx configuration.

### 4.10.6 Create app-service-outputs.tf

```hcl
output "app_service_name" {
  description = "Azure App Service name."
  value       = azurerm_linux_web_app.main.name
}

output "app_service_url" {
  description = "Default HTTPS endpoint of the application."
  value       = "https://${azurerm_linux_web_app.main.default_hostname}"
}

output "app_service_id" {
  description = "Azure App Service resource ID."
  value       = azurerm_linux_web_app.main.id
}

output "app_service_principal_id" {
  description = "System-assigned Managed Identity principal ID."
  value       = azurerm_linux_web_app.main.identity[0].principal_id
}

output "app_service_plan_id" {
  description = "App Service Plan resource ID."
  value       = azurerm_service_plan.main.id
}
```

**Why:** These outputs will provide the application endpoint, deployment target and Managed Identity identifier needed for subsequent RBAC configuration and CI/CD automation.

We will also use the actual `app_service_url` output to verify our configured public URL before enabling the application.

### 4.10.7 Validate the configuration

Run:

```powershell
terraform fmt
terraform validate
```

## Step 4.11 — Configure Managed Identity and Azure RBAC

In the previous step, we configured:

```text
identity {
  type = "SystemAssigned"
}
```

This tells Azure to create a Managed Identity associated with our App Service.

However, simply creating an identity does not automatically grant permissions to access other Azure resources. We must explicitly assign the necessary roles.

![Step 4.11 — Configure Managed Identity and Azure RBAC — reference image (original page 58)](../images/app-service-migration/page-058-image-01.png)

**Why:** Managed Identity allows Azure services to authenticate with Microsoft Entra ID without storing application passwords, client secrets or service account credentials.

Azure RBAC determines what the authenticated identity is permitted to do.

### 4.11.1 Update variables.tf

Append:

```hcl
variable "bootstrap_operator_object_id" {
  description = "Microsoft Entra object ID of the authorised development operator."
  type        = string
  default     = null
}
```

**Why:** During our initial manual deployment, the development operator needs permission to publish Docker images and configure application secrets.

Instead of hardcoding Adam's Microsoft Entra Object ID, we define it as a variable so that Arun and Hanita can reuse the same configuration.

Using an explicit variable also prevents the operator's permissions from changing automatically when Terraform is subsequently executed by GitHub Actions.

### 4.11.2 Create rbac.tf

Create a new file named `rbac.tf`.

First, grant the App Service Managed Identity permission to pull container images from ACR.

```hcl
resource "azurerm_role_assignment" "app_acr_pull" {
  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_linux_web_app.main.identity[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}
```

**Why:** The App Service needs to download Docker images from our private container registry.

The `AcrPull` role allows the application to pull images without giving it permission to publish or delete images, assuming the registry uses RBAC Registry Permissions mode.

The role is assigned at the individual ACR resource scope, not the subscription scope.

Next, grant permission to retrieve Key Vault secrets.

```hcl
resource "azurerm_role_assignment" "app_vault_read" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_linux_web_app.main.identity[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}
```

**Why:** The application needs to retrieve the PostgreSQL password stored in Key Vault. It does not need to create, modify or delete secrets.

Specifying the principal type and skipping the preliminary Entra service-principal check helps avoid certain identity replication delays when assigning permissions to a newly created Managed Identity.

### 4.11.3 Configure development operator permissions

In the same `rbac.tf`, append:

```hcl
resource "azurerm_role_assignment" "operator_acr_push" {
  count = var.bootstrap_operator_object_id != null ? 1 : 0

  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPush"
  principal_id         = var.bootstrap_operator_object_id
  principal_type       = "User"
}
```

**Why:** During manual deployment, the authorised operator needs permission to upload the SkillPulse Docker image to ACR.

Then append:

```hcl
resource "azurerm_role_assignment" "operator_vault_secrets" {
  count = var.bootstrap_operator_object_id != null ? 1 : 0

  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = var.bootstrap_operator_object_id
  principal_type       = "User"
}
```

**Why:** The authorised operator needs permission to create and manage the application database password in Key Vault.

Unlike the application identity, which only reads secrets, the operator requires secret management permissions.

#### Understanding conditional resource creation

```text
count = var.bootstrap_operator_object_id != null ? 1 : 0
```

This expression tells Terraform to create the role assignment only if an operator Object ID is provided.

When we prepare the deployment variables, we will supply and retain the correct Object ID for each environment.

### 4.11.4 Understand our identity architecture

Our planned architecture will distinguish between three types of identity.

| **Identity** | **Authentication method** | **Responsibility** |
| --- | --- | --- |
| Human Operator | Azure CLI / Microsoft Entra ID | Manual deployment and initial configuration |
| App Service | Managed Identity | Access application resources at runtime |
| GitHub Actions | OIDC | Automated infrastructure and application deployment |

![4.11.4 Understand our identity architecture — reference image (original page 62)](../images/app-service-migration/page-062-image-01.png)

**Why:** Separating these identities reduces security risks and ensures that each identity receives only the permissions required for its responsibilities.

This implements the **Principle of Least Privilege**.

#### ACR permission mode

The `AcrPush` and `AcrPull` roles are intended for RBAC Registry Permissions mode.

After provisioning, we will verify the new registry's authorization mode. If it uses ABAC repository permissions, we must configure the matching repository roles or deliberately select registry-level RBAC for our dedicated registry.

#### Key Vault network access

Remember that granting the operator `Key Vault Secrets Officer` does not bypass Key Vault's network restrictions.

Our database and Key Vault remain private. We will establish an authorized private-network administration method during deployment.

### 4.11.5 Validate the configuration

Execute:

```powershell
terraform fmt
terraform validate
```

Our new `rbac.tf` should contain four role assignment definitions:

| **Role Assignment** | **Scope** |
| --- | --- |
| `app_acr_pull` | ACR |
| `app_vault_read` | Key Vault |
| `operator_acr_push` | ACR |
| `operator_vault_secrets` | Key Vault |

The last two are created only when the operator Object ID is supplied.

We will redesign the network security rules for App Service rather than reusing the existing VM's SSH, HTTP and HTTPS inbound rules.

## Step 4.12 — Configure Network Security Groups (NSGs)

An NSG acts as a network traffic filter that controls which connections are allowed or denied based on their source, destination, protocol and port.

In our previous VM architecture, we needed inbound rules for SSH, HTTP and HTTPS.

With Azure App Service, we no longer need those VM-specific inbound rules. App Service VNet Integration handles outbound connectivity into our private network. It does not control incoming website traffic.

### 4.12.1 Plan the network security rules

![4.12.1 Plan the network security rules — reference image (original page 64)](../images/app-service-migration/page-064-image-01.png)

Our initial security rules will be:

| **Source** | **Destination** | **Port** | **Action** |
| --- | --- | --- | --- |
| App Service Subnet | Database Subnet | 5432 | Allow |
| App Service Subnet | Private Endpoint Subnet | 443 | Allow |
| App Service Subnet | Database Subnet | Other ports | Deny |
| App Service Subnet | Private Endpoint Subnet | Other ports | Deny |
| Administration Subnet | Database Subnet | 5432 | Allow |
| Database Subnet | Database Subnet | 5432 | Allow |
| Other VNet traffic | Database Subnet | All | Deny |

### 4.12.2 Update network.tf

Append a fourth subnet:

```hcl
resource "azurerm_subnet" "administration" {
  name                 = "snet-administration"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = [cidrsubnet(var.vnet_cidr, 8, 4)]
}
```

**Why:** Since both PostgreSQL and Key Vault are privately accessible, we need an authorized network location for initial database configuration and future administrative maintenance.

Our old VM performed this responsibility. After migration, we need a separate method.

For now, we are only reserving a subnet. We are not deploying another VM or administrative compute resource.

Adam DEV will now use:

| **Subnet** | **CIDR** |
| --- | --- |
| App Service Integration | `10.10.1.0/26` |
| PostgreSQL | `10.10.2.0/24` |
| Private Endpoints | `10.10.3.0/24` |
| Administration | `10.10.4.0/24` |

### 4.12.3 Create security.tf

Create a new file named `security.tf`.

First, define two independent Network Security Groups.

```hcl
resource "azurerm_network_security_group" "app_service" {
  name                = "nsg-app-${local.name_prefix}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}

resource "azurerm_network_security_group" "database" {
  name                = "nsg-db-${local.name_prefix}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}
```

**Why:** By separating the application and database NSGs, we can apply security rules appropriate to each workload.

### 4.12.4 Configure application outbound rules

Append the following to `security.tf`:

```hcl
resource "azurerm_network_security_rule" "app_outbound" {
  for_each = {
    AllowPostgreSQL = {
      priority    = 100
      access      = "Allow"
      protocol    = "Tcp"
      port        = "5432"
      destination = azurerm_subnet.database.address_prefixes[0]
    }

    AllowKeyVaultHTTPS = {
      priority    = 110
      access      = "Allow"
      protocol    = "Tcp"
      port        = "443"
      destination = azurerm_subnet.private_endpoint.address_prefixes[0]
    }

    DenyOtherDatabaseTraffic = {
      priority    = 200
      access      = "Deny"
      protocol    = "*"
      port        = "*"
      destination = azurerm_subnet.database.address_prefixes[0]
    }

    DenyOtherEndpointTraffic = {
      priority    = 210
      access      = "Deny"
      protocol    = "*"
      port        = "*"
      destination = azurerm_subnet.private_endpoint.address_prefixes[0]
    }
  }

  name                        = each.key
  priority                    = each.value.priority
  direction                   = "Outbound"
  access                      = each.value.access
  protocol                    = each.value.protocol
  source_port_range           = "*"
  destination_port_range      = each.value.port
  source_address_prefix       = "*"
  destination_address_prefix  = each.value.destination
  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.app_service.name
}
```

#### Understanding for_each

**Why:** Instead of writing four almost identical Terraform resource blocks, we use `for_each` to create multiple rules from a map of configuration values.

Terraform will create one security rule for each entry in the map.

#### Understanding rule priority

Azure NSG evaluates rules in ascending numerical priority. The first matching rule determines whether traffic is allowed or denied.

![Understanding rule priority — reference image (original page 68)](../images/app-service-migration/page-068-image-01.png)

We are deliberately restricting traffic to the database and private endpoint subnets without denying all other outbound traffic. Azure platform services, authentication, DNS and other required dependencies must remain reachable.

### 4.12.5 Configure database inbound rules

Append:

```hcl
resource "azurerm_network_security_rule" "database_allow_postgres" {
  name      = "AllowPostgreSQL"
  priority  = 100
  direction = "Inbound"
  access    = "Allow"
  protocol  = "Tcp"

  source_port_range      = "*"
  destination_port_range = "5432"

  source_address_prefixes = [
    azurerm_subnet.app_service.address_prefixes[0],
    azurerm_subnet.administration.address_prefixes[0],
    azurerm_subnet.database.address_prefixes[0]
  ]

  destination_address_prefix = "*"

  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.database.name
}

resource "azurerm_network_security_rule" "database_deny_other_vnet" {
  name      = "DenyOtherVNetInbound"
  priority  = 200
  direction = "Inbound"
  access    = "Deny"
  protocol  = "*"

  source_port_range          = "*"
  destination_port_range     = "*"
  source_address_prefix      = "VirtualNetwork"
  destination_address_prefix = "*"

  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.database.name
}
```

**Why:** Azure NSGs include a default rule permitting traffic within a virtual network. Our custom rules override that default for the database subnet and permit PostgreSQL connectivity only from designated subnets.

We also allow TCP 5432 within the PostgreSQL subnet itself because Azure PostgreSQL requires certain internal communications for managed database operations. Required outbound Azure Storage connectivity remains available.

### 4.12.6 Associate the NSGs with the subnets

Append:

```hcl
resource "azurerm_subnet_network_security_group_association" "app_service" {
  subnet_id                 = azurerm_subnet.app_service.id
  network_security_group_id = azurerm_network_security_group.app_service.id

  depends_on = [
    azurerm_network_security_rule.app_outbound
  ]
}

resource "azurerm_subnet_network_security_group_association" "database" {
  subnet_id                 = azurerm_subnet.database.id
  network_security_group_id = azurerm_network_security_group.database.id

  depends_on = [
    azurerm_network_security_rule.database_allow_postgres,
    azurerm_network_security_rule.database_deny_other_vnet
  ]
}
```

**Why:** Creating an NSG does not automatically protect a subnet. The association applies the security policy to that subnet.

### 4.12.7 Configure Terraform resource dependencies

Open `app-service.tf`.

Inside the `azurerm_linux_web_app.main` resource, add:

```hcl
depends_on = [
  azurerm_subnet_network_security_group_association.app_service
]
```

Then open `database.tf`.

Find:

```hcl
depends_on = [
  azurerm_private_dns_zone_virtual_network_link.postgres
]
```

Replace it with:

```hcl
depends_on = [
  azurerm_private_dns_zone_virtual_network_link.postgres,
  azurerm_subnet_network_security_group_association.database
]
```

**Why:** Terraform normally determines resource creation order automatically through references between resources.

However, App Service and PostgreSQL reference their respective subnets, not the NSG associations themselves. These explicit dependencies ensure the security policies are associated before the application and database resources are provisioned.

This is an example of **Infrastructure Dependency Management**.

### 4.12.8 Validate the configuration

Execute:

```powershell
terraform fmt
terraform validate
```

## Step 4.13 — Configure Azure Monitor and Log Analytics

Deploying an application is only part of Cloud Engineering. We also need to monitor its behaviour, detect failures, investigate errors and understand resource utilization.

This is known as **Observability**.

![Step 4.13 — Configure Azure Monitor and Log Analytics — reference image (original page 72)](../images/app-service-migration/page-072-image-01.png)

### 4.13.1 Understand the monitoring services

| **Azure Service** | **Purpose** |
| --- | --- |
| Azure Monitor | Monitors cloud resource health, performance and availability. |
| Log Analytics Workspace | Stores collected logs and supports analysis using Kusto Query Language (KQL). |
| Diagnostic Settings | Routes logs from Azure resources to monitoring destinations. |
| Application Insights | Provides application-level performance monitoring and tracing when connected to an instrumented application. |

Azure Monitor is the overall monitoring platform. We do not need to create a separate Terraform resource named Azure Monitor.

Instead, we configure its supporting resources and monitoring settings.

### 4.13.2 Update variables.tf

Append:

```hcl
variable "log_retention_days" {
  description = "Log Analytics data retention period."
  type        = number
  default     = 30
}

variable "log_daily_quota_gb" {
  description = "Daily Log Analytics ingestion cap in GB."
  type        = number
  default     = 0.5
}
```

**Why:** Monitoring generates data ingestion and storage costs. Making these settings configurable allows us to manage monitoring costs independently across our four environments.

The daily cap is a safeguard against unexpected log volume, not a guaranteed spending limit. When the cap is reached, affected log collection can stop, reducing monitoring visibility.

### 4.13.3 Create monitoring.tf

Create a new file named `monitoring.tf`.

First, configure the Log Analytics Workspace.

```hcl
resource "azurerm_log_analytics_workspace" "main" {
  name                = "law-${local.name_prefix}-${local.name_suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  sku               = "PerGB2018"
  retention_in_days = var.log_retention_days
  daily_quota_gb    = var.log_daily_quota_gb

  tags = local.tags
}
```

**Why:** A centralized workspace allows us to analyze application, database and security logs together without inspecting each Azure resource separately.

Each environment will have its own workspace.

| **Environment** | **Log Analytics Workspace** |
| --- | --- |
| Adam DEV | Independent |
| Arun DEV | Independent |
| Hanita DEV | Independent |
| Production | Independent |

This maintains our Fully Isolated Multi-Environment Architecture.

### 4.13.4 Configure Application Insights

Append the following to `monitoring.tf`:

```hcl
resource "azurerm_application_insights" "main" {
  name                = "ai-${local.name_prefix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  application_type = "web"
  workspace_id     = azurerm_log_analytics_workspace.main.id

  tags = local.tags
}
```

**Why:** Application Insights will allow us to monitor application performance, dependencies, exceptions and request traces when the application is instrumented.

For now, we are provisioning the Application Insights resource. We will need to configure appropriate Python telemetry instrumentation later before it can collect detailed application performance data.

Creating Application Insights alone does not automatically instrument our custom Python container.

### 4.13.5 Configure App Service Diagnostic Settings

Append:

```hcl
resource "azurerm_monitor_diagnostic_setting" "app_service" {
  name                       = "diagnostics-app-service"
  target_resource_id         = azurerm_linux_web_app.main.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  log_analytics_destination_type = "Dedicated"

  enabled_log {
    category = "AppServiceConsoleLogs"
  }

  enabled_log {
    category = "AppServicePlatformLogs"
  }
}
```

**Why:** When our Docker container fails to start, we need to determine whether the failure is caused by the application, image retrieval, configuration or the hosting platform.

| **Log Category** | **Purpose** |
| --- | --- |
| `AppServiceConsoleLogs` | Collects container console output and application errors. |
| `AppServicePlatformLogs` | Collects App Service platform events. |

This is particularly useful because we will no longer have direct access to a VM where we can execute `docker logs`.

### 4.13.6 Configure PostgreSQL Diagnostic Settings

Append:

```hcl
resource "azurerm_monitor_diagnostic_setting" "postgresql" {
  name                       = "diagnostics-postgresql"
  target_resource_id         = azurerm_postgresql_flexible_server.main.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  enabled_log {
    category = "PostgreSQLLogs"
  }
}
```

**Why:** Database logs help us investigate authentication failures, database errors and other server-side issues. PostgreSQL Flexible Server supports forwarding these logs to Log Analytics.

We will initially collect essential server logs rather than enabling every available diagnostic category.

### 4.13.7 Configure Key Vault Diagnostic Settings

Append:

```hcl
resource "azurerm_monitor_diagnostic_setting" "key_vault" {
  name                       = "diagnostics-key-vault"
  target_resource_id         = azurerm_key_vault.main.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  enabled_log {
    category = "AuditEvent"
  }
}
```

**Why:** Key Vault audit logs help us investigate secret access attempts, authorization failures and security-related operations.

For example, if SkillPulse fails to retrieve its database password, we can investigate whether its Managed Identity has the correct permissions and whether the request was authorized.

### 4.13.8 Create monitoring-outputs.tf

```hcl
output "log_analytics_workspace_id" {
  description = "Log Analytics Workspace resource ID."
  value       = azurerm_log_analytics_workspace.main.id
}

output "application_insights_id" {
  description = "Application Insights resource ID."
  value       = azurerm_application_insights.main.id
}
```

**Why:** These outputs allow us to reference the monitoring resources in future automation, troubleshooting and configuration tasks.

### 4.13.9 Validate the configuration

Execute:

```powershell
terraform fmt
terraform validate
```

We are approaching the end of the initial App Service infrastructure configuration.

Once validation succeeds, we will proceed to **Step 4.14 — Configure Terraform Remote State using Azure Storage Account**.

This is particularly important for future GitHub Actions automation because GitHub-hosted runners are temporary environments. Terraform state must persist independently of individual computers and pipeline executions.

For now, we have selected essential diagnostic categories and 30-day retention to limit monitoring overhead. Application telemetry, alert rules, log privacy controls and actual log collection still require configuration and testing.

---

[← Previous: Step 3](step-03-infrastructure-design.md) | [Table of Contents](README.md) | [Next: Step 4 (continued) →](step-04b-backend-and-dev-deployment.md)
