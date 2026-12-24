# Step 3 — Design the Azure App Service Infrastructure

[← Previous: Step 2](step-02-infrastructure-audit.md) | [Table of Contents](README.md) | [Next: Step 4 →](step-04a-terraform-resources.md)

**In this chapter**

- [3.1 Understand the architecture changes](#31-understand-the-architecture-changes)
- [3.2 Plan the new Azure resources](#32-plan-the-new-azure-resources)
- [3.3 Create a new Terraform directory](#33-create-a-new-terraform-directory)
- [3.4 Inspect the existing Docker configuration](#34-inspect-the-existing-docker-configuration)

---

## 3.1 Understand the architecture changes

We are replacing the VM-based hosting infrastructure with a managed Platform as a Service (PaaS) solution, while retaining Docker as our application packaging technology.

![3.1 Understand the architecture changes — reference image (original page 10)](../images/app-service-migration/page-010-image-01.png)

**Why:** App Service reduces the infrastructure management responsibilities of our team. We no longer need to maintain the VM operating system, manually install Docker, configure Nginx or manage the VM's public IP address.

## 3.2 Plan the new Azure resources

| **Azure Resource** | **Action** |
| --- | --- |
| Virtual Machine | Remove from new architecture |
| Public IP | Remove from new architecture |
| VM Network Interface | Remove from new architecture |
| VM Managed Disk | Remove from new architecture |
| Nginx | Replace with App Service managed web hosting |
| App Service | Add |
| App Service Plan | Add |
| Virtual Network | Redesign |
| Network Security Group | Adapt |
| PostgreSQL Flexible Server | Retain service type |
| Azure Container Registry | Retain service type |
| Azure Key Vault | Retain service type |
| Private Endpoint | Retain for Key Vault |
| Private DNS Zones | Retain and adapt |
| Managed Identity | Configure for App Service |
| Application Insights | Add |
| Log Analytics Workspace | Add |

All resources in the new development environment will be independent of the existing environment.

Since we want to maintain private connectivity to PostgreSQL and Key Vault, we will use App Service VNet Integration. This requires a supported App Service Plan, such as Basic B1 or above, rather than the Free tier.

## 3.3 Create a new Terraform directory

You are currently in:

```text
D:\Projects\SkillPulse_SG_2.0\infra\terraform\foundation
```

Run:

```powershell
cd ..
New-Item -ItemType Directory -Name app-service
```

Verify the directory:

```powershell
Get-ChildItem -Directory
```

Expected result:

```text
app-service
foundation
```

Our Terraform directory structure will now look like this:

```text
infra/
└── terraform/
    ├── foundation/
    │   ├── Existing VM Terraform files
    │   └── terraform.tfstate
    │
    └── app-service/
        └── New App Service Terraform files
```

**Why:** Terraform treats each working directory as a separate root module. By creating a new directory, we can develop the App Service infrastructure independently without using the existing VM's local state.

This allows both architectures to coexist during migration.

Do not copy the `.terraform` directory, `.tfstate` files or `.tfplan` files into the new directory.

## 3.4 Inspect the existing Docker configuration

Return to the project root:

```powershell
cd ../..
```

Display the Dockerfile:

```powershell
Get-Content Dockerfile
```

Then inspect the example Azure environment variables:

```powershell
Get-Content .env.azure.example
```

**Why:** Before configuring Azure App Service, we need to understand how the existing SkillPulse container starts, which port it listens on, how it connects to PostgreSQL and how it retrieves secrets from Azure Key Vault.

This will help us reuse the existing application with minimal code changes.

**Step 3 — Successfully completed.**

Your Dockerfile is already well suited for Azure App Service:

| **Configuration** | **Purpose** |
| --- | --- |
| `HOST=0.0.0.0` | Allows external requests to reach the application |
| `PORT=8080` | Defines the application listening port |
| `USER appuser` | Runs the container as a non-root user |
| Multi-stage build | Separates application building from runtime |
| `/api/health` | Provides an application health check |
| `ManagedIdentityCredential` | Allows the application to authenticate with Azure Key Vault |

I also checked your existing `secrets_manager.py`. It already supports Azure Managed Identity, so we can retain most of the existing application code.

However, `DB_SSLROOTCERT=/run/certs/azure-postgres-root.pem` currently refers to a certificate file configured for the VM deployment. We will need to adapt this for App Service while preserving PostgreSQL TLS certificate verification.

---

[← Previous: Step 2](step-02-infrastructure-audit.md) | [Table of Contents](README.md) | [Next: Step 4 →](step-04a-terraform-resources.md)
