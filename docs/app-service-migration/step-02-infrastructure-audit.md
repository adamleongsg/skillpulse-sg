# Step 2 — Audit Existing Azure Resources and Terraform State

[← Previous: Step 1](step-01-feature-branch.md) | [Table of Contents](README.md) | [Next: Step 3 →](step-03-infrastructure-design.md)

**In this chapter**

- [2.1 Verify Azure CLI installation](#21-verify-azure-cli-installation)
- [2.2 Verify your Azure account](#22-verify-your-azure-account)
- [2.3 List existing Resource Groups](#23-list-existing-resource-groups)
- [2.4 Inspect existing Azure resources](#24-inspect-existing-azure-resources)
- [2.5 Verify Terraform installation](#25-verify-terraform-installation)
- [2.6 Inspect existing Terraform files](#26-inspect-existing-terraform-files)
- [2.7 Inspect Terraform State](#27-inspect-terraform-state)

---

Before migrating from Azure VM to Azure App Service, we need to understand the existing infrastructure and how Terraform manages it.

This is known as an **Infrastructure Audit**.

The purpose is to prevent accidental resource deletion, identify existing dependencies and determine which infrastructure components can be reused in our new architecture.

## 2.1 Verify Azure CLI installation

Run the following command in your PowerShell terminal:

```powershell
az --version
```

**Why:** Azure CLI allows us to interact with Azure resources directly from the terminal instead of manually navigating through the Azure Portal.

We will use Azure CLI to inspect resources, verify permissions and troubleshoot deployments.

## 2.2 Verify your Azure account

```powershell
az account show --output table
```

**Why:** Before performing any infrastructure operation, we must confirm that we are connected to the correct Azure Subscription.

This is particularly important because our future architecture will involve three separate Azure subscriptions.

If you are not logged in, execute:

```powershell
az login
```

To display all available subscriptions:

```powershell
az account list --output table
```

If necessary, select the correct subscription:

```powershell
az account set --subscription "<subscription-id>"
```

## 2.3 List existing Resource Groups

```powershell
az group list --output table
```

**Why:** An Azure Resource Group is a logical container used to organize and manage related Azure resources.

We need to identify the Resource Group containing the existing SkillPulse SG infrastructure before designing our new development environment.

## 2.4 Inspect existing Azure resources

```powershell
az resource list --output table
```

**Why:** This command retrieves the existing resources in the selected Azure Subscription.

We need to understand which resources are currently deployed, rather than relying only on the Terraform configuration.

Based on our existing architecture, we expect to find some of the following resources:

| **Azure Resource** | **Current purpose** | **Planned migration** |
| --- | --- | --- |
| Virtual Machine | Hosts Docker application | Replace |
| Network Interface | VM network connectivity | Remove from new design |
| Public IP Address | Public website access | Remove from new design |
| Managed Disk | VM operating system and storage | Remove from new design |
| Network Security Group | Network traffic control | Redesign |
| Virtual Network | Network isolation | Adapt |
| PostgreSQL | Application database | Retain service type |
| Container Registry | Docker image storage | Retain service type |
| Key Vault | Secrets management | Retain service type |
| Private DNS Zone | Private network name resolution | Adapt |
| Private Endpoint | Private resource connectivity | Adapt |

Retaining a service type does not mean sharing the existing resource. Our new development environment will have its own independent resources.

## 2.5 Verify Terraform installation

```powershell
terraform version
```

**Why:** Terraform is our Infrastructure as Code (IaC) tool. It allows us to define, provision and manage Azure infrastructure using configuration files.

## 2.6 Inspect existing Terraform files

From your current project directory, execute:

```powershell
cd infra/terraform/foundation
```

Then:

```powershell
Get-ChildItem -Force | Select-Object Name
```

**Why:** We need to identify the existing Terraform configuration files, deployment variable files and state files.

The `-Force` option also displays hidden files and directories.

Pay particular attention to:

| **File or directory** | **Purpose** |
| --- | --- |
| `main.tf` | Main infrastructure configuration |
| `providers.tf` | Azure provider configuration |
| `variables.tf` | Input variable definitions |
| `network.tf` | Network infrastructure |
| `vm.tf` | Virtual Machine configuration |
| `database.tf` | PostgreSQL configuration |
| `acr.tf` | Container Registry configuration |
| `keyvault.tf` | Key Vault configuration |
| `terraform.tfstate` | Local Terraform state, if present |
| `terraform.tfstate.backup` | Previous local Terraform state, if present |
| `.terraform` | Terraform working directory |
| `.terraform.lock.hcl` | Provider dependency lock file |

## 2.7 Inspect Terraform State

```powershell
terraform state list
```

**Why:** Terraform State records the relationship between Terraform configuration and actual deployed infrastructure.

Terraform uses this information to determine which resources need to be created, updated or deleted.

![2.7 Inspect Terraform State — reference image (original page 8)](../images/app-service-migration/page-008-image-01.png)

For example, if we remove the Virtual Machine configuration from Terraform and apply it using the existing production state, Terraform may attempt to destroy the existing Virtual Machine.

This is why we must establish a separate Terraform State for our new App Service development environment.

Our future state isolation will look like this:

| **Environment** | **Independent Terraform State** |
| --- | --- |
| Adam DEV | `adam-dev.tfstate` |
| Arun DEV | `arun-dev.tfstate` |
| Hanita DEV | `hanita-dev.tfstate` |
| Adam PROD | `production.tfstate` |

These are proposed state names. We will configure remote state storage later.

**Important:** If `terraform state list` returns an error such as `No state file was found`, stop there. Do not initialize a new backend or create a new state yet. We must first locate the existing state.

**Step 2 — Successfully completed.**

Your results confirm that the existing SkillPulse SG infrastructure is deployed in the East Asia region and managed by Terraform using local state.

## Step 2 — Audit Findings

| **Component** | **Status** |
| --- | --- |
| Azure VM infrastructure | Deployed |
| PostgreSQL Flexible Server | Deployed |
| Azure Container Registry | Deployed |
| Azure Key Vault | Deployed |
| Private networking and DNS | Configured |
| Managed Identity and RBAC | Recorded in Terraform state |
| Terraform local state | Available |
| Terraform state backup | Available |
| Azure App Service | Not yet deployed |

An important finding is that your existing `rg-skillpulse-dev` resource group is hosting your current website.

Although it is named `dev`, we will treat it as the existing production environment until the migration is completed.

**We must not reuse its Terraform state for the new development environment.**

---

[← Previous: Step 1](step-01-feature-branch.md) | [Table of Contents](README.md) | [Next: Step 3 →](step-03-infrastructure-design.md)
