# SkillPulse SG — Azure Cloud Architecture

SkillPulse SG runs as a Docker container on an Azure Virtual Machine, with managed PostgreSQL for persistent data and Key Vault for secure credential storage.

![SkillPulse SG Azure architecture](images/azure-architecture.png)

## 1. Azure infrastructure

| Component | Main function | Why we use it |
| --- | --- | --- |
| Azure Virtual Machine (VM) | Hosts Nginx and Docker. | Provides control over the application environment. |
| Azure Container Registry (ACR) | Stores versioned Docker images. | Enables authenticated, consistent deployments. |
| Azure Database for PostgreSQL Flexible Server | Stores user accounts and business data. | Provides persistent storage with reduced database administration. |
| Azure Key Vault | Stores the database password. | Keeps credentials out of source code and images. |
| Managed Identity & Azure RBAC | Authorise the VM to pull images and read secrets. | Avoid storing Azure credentials and limit permissions. |
| Virtual Network (VNet) & Subnets | Separate application and database resources. | Provide network isolation and private connectivity. |
| Network Security Group (NSG) | Controls network traffic. | Restricts access to authorised ports and sources. |
| Private Endpoint & Private DNS | Enable private Key Vault access and private service name resolution. | Keep database and vault connections private. |
| Public IP & Network Interface | Connect the VM to the internet and VNet. | Enable public website access and private network communication. |
| Managed Disk & Docker Volume | Store the VM operating system and local application files. | Preserve storage across container replacement. |
| Resource Group | Groups Azure resources. | Simplifies resource management. |

Key Vault and ACR are managed services outside the VNet. The Key Vault private endpoint is in the application subnet; PostgreSQL uses a dedicated delegated subnet. ACR uses authenticated access through its public service endpoint.

## 2. Application access

| Component | Main function | Why we use it |
| --- | --- | --- |
| Cloudflare DNS | Resolves the website domain to the Azure public endpoint (DNS-only). | Simplifies custom domain management. |
| HTTPS / TLS | Encrypts browser traffic and database connections. | Protects data in transit. |
| Nginx | Handles HTTPS and forwards requests to localhost:8080. | Keeps the application port off the public internet. |
| Docker Container | Runs SkillPulse SG as a non-root process. | Provides isolation and consistent application releases. |

## 3. Development & DevOps

| Tool | Main function | Why we use it |
| --- | --- | --- |
| GitHub | Stores source code and infrastructure configuration. | Supports version control and collaboration. |
| GitHub Actions | Runs automated CI tests and container checks. | Detects regressions before deployment. |
| Docker | Builds application images. | Keeps development and deployment environments consistent. |
| Docker Scout | Scans container images for vulnerabilities. | Identifies known security risks. |
| Terraform | Provisions Azure infrastructure as code. | Supports repeatable, configurable deployments. |

**Deployment flow:** GitHub → GitHub Actions (automated CI) → local Docker build and scan → ACR → Azure VM (manual CD).

The application uses a single VM, with PostgreSQL backups for recovery preparation.

## Related documentation

- [Azure Deployment Guide](../infra/AZURE-DEPLOYMENT.md)
- [Back to README](../README.md)
