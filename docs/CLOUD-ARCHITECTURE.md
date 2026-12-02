# SkillPulse SG v3.2 — Azure Cloud Architecture

SkillPulse SG v3.2 connects job seekers, employers, training providers and administrators through a containerised web application hosted on Microsoft Azure. The following tables explain the core components shown in the simplified architecture diagram.

![SkillPulse SG Azure architecture](images/azure-architecture.png)

The diagram separates DNS resolution, HTTPS traffic, private database and vault access, and the manual release flow. It is a simplified logical view, not a live Azure resource inventory.

## 1. User access & development workflow

| Component | Main function | Why we use it |
| --- | --- | --- |
| Users / Web browser | Access role-specific workspaces through the public website. | Provides a single browser-based platform without installing client software. |
| Cloudflare DNS | Resolves skillpulse.adamleong.sg to the Azure public endpoint. DNS-only mode. | Provides a memorable custom domain and keeps DNS management separate from the VM. |
| HTTPS / TLS | Encrypts browser traffic to Nginx over port 443. | Protects credentials and application data in transit. |
| GitHub | Stores application code, Git history and infrastructure configuration. | Supports collaboration, version control, pull requests and traceable releases. |
| GitHub Actions | Automatically runs CI checks, including application tests and container build validation. | Detects regressions before release and provides repeatable test evidence. |
| Docker | Packages the application and its dependencies into a container image. | Keeps local and cloud environments consistent and simplifies release replacement. |
| Azure Container Registry (ACR) | Stores versioned Docker images for the VM to pull. | Provides a private central image repository, immutable digest-based deployment and image access control. |

### Release approach

Automated CI + manual CD: after CI verification, the team builds and scans the release image locally, pushes it to ACR, then pulls and deploys the approved image on the Azure VM. This keeps the production cutover and database backup under team control.

## 2. Azure production environment

| Component | Main function | Why we use it |
| --- | --- | --- |
| Microsoft Azure | Hosts the application, networking, registry, database and secret-management resources. | Combines managed cloud services with hands-on infrastructure and DevOps experience. |
| Virtual Network (VNet) | Provides a private network for the application and database. | Separates internal traffic from public access and supports private service connectivity. |
| App subnet | Hosts the VM network interface and the Key Vault private endpoint. | Groups application-side resources and supports network isolation. |
| Database subnet | Dedicated delegated subnet for PostgreSQL Flexible Server. | Keeps database access private and separates the data tier from the application tier. |
| Azure Virtual Machine | Runs Ubuntu, Nginx and Docker Engine. | Provides control over Linux administration, networking, container operation and deployment. |
| Nginx | Terminates HTTPS and forwards requests to the application on localhost:8080. | Keeps the application port off the public internet and centralises TLS handling. |
| Docker container | Runs SkillPulse SG v3.2 as a non-root application process. | Provides reproducible releases, process isolation and controlled resource usage. |
| Azure Database for PostgreSQL | Flexible Server stores accounts, jobs, courses, bookings and other business data. | Separates persistent data from replaceable containers; managed database service reduces maintenance. |
| Azure Key Vault | Stores the database password securely. | Avoids hardcoding database secrets into source code or container images. |
| Managed Identity | Authenticates the VM to ACR and authorises Key Vault secret access through Azure RBAC. | Avoids storing long-lived Azure credentials and supports least-privilege access. |
| Private Endpoint | Provides a private IP connection to Key Vault from the app subnet. | Keeps secret retrieval on private connectivity instead of exposing the vault publicly. |

> Architecture clarification: Key Vault is a managed service outside the VNet; its private endpoint is in the app subnet, not the delegated database subnet. ACR is also an Azure managed service outside the VNet. The database connection uses private networking and TLS certificate verification.

## 3. Supporting Azure resources and tools

| Component | Main function | Why we use it |
| --- | --- | --- |
| Resource group | Groups the project Azure resources. | Simplifies resource management and cost review. |
| Public IP / network interface | Connects the VM to its public endpoint and private subnet. | Supports HTTPS ingress while keeping the application bound to loopback. |
| Network Security Group (NSG) | Controls network traffic to the application subnet. | Restricts access to intended web and administrative ports. |
| Private DNS zones and VNet links | Resolve PostgreSQL and Key Vault service names on the private network. | Enables private connectivity using service FQDNs and supports TLS hostname verification. |
| Managed OS disk and Docker data volume | Store the VM OS and local application files. | Keep the host and application storage available across container replacement. |
| Azure RBAC | Grants the VM identity AcrPull and Key Vault Secrets User; authorised operators manage resources separately. | Limits Azure service permissions. It is distinct from application user-role permissions. |
| Terraform | Defines Azure infrastructure as code. | Makes the infrastructure configuration reviewable and repeatable. |
| Docker Scout | Scans release images locally. | Identifies known package vulnerabilities before deployment. |
| PostgreSQL logical backup | Creates and validates pre-deployment database archives. | Supports recovery preparation during schema changes. |

## 4. Deployed release and scope

- Release: `3.2-d5334ac` (2 December 2026).
- Azure for Students, East Asia; resource group `rg-skillpulse-dev` (Terraform configuration).
- VM `vm-skillpulse-dev`; ACR `acrspdev12a66522db31`; database and application schema `skillpulse`.
- PostgreSQL Flexible Server 16 is configured for private access; Key Vault uses a private endpoint in the application subnet.
- ACR requires authentication; its service endpoint is public-network-enabled in the Terraform configuration, not a private endpoint.
- The public site and PostgreSQL health, both additive database migrations, and container health were confirmed in the deployment logs. No fresh Azure resource inventory was performed.
- This is a single-VM capstone deployment, not a high-availability or autoscaling design. DNS-only Cloudflare does not proxy or terminate application TLS.

For operational procedures, see the [Azure deployment guide](../infra/AZURE-DEPLOYMENT.md).

[Back to README](../README.md)
