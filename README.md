# SkillPulse SG v3.2

SkillPulse SG is a skills-based recruitment and training platform connecting job seekers, employers and training providers.

Developed for the Generation Singapore Cloud Support & DevOps Capstone Project, the application is hosted on Microsoft Azure using Docker containers, Terraform and automated CI/CD, with separate development and production environments.

**Live demo:** [skillpulse.adamleong.sg](https://skillpulse.adamleong.sg)

## Features

| Role | Main functions |
| --- | --- |
| Candidate | Job matching, skills gap analysis, training recommendations, applications, bookings and invitations. |
| Employer | Job postings, applicant management, talent search, candidate invitations and training requests (RFQs). |
| Vendor | Course management, training bookings and quotations. |
| Administrator | Account approval, user management and audit logs. |

All roles have notifications, profile management, light/dark mode and role-based access control.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript |
| Backend | Python 3.12, built-in HTTP server (`http.server`), JSON API |
| Database | Azure Database for PostgreSQL Flexible Server (PostgreSQL 16), SQLite (local option) |
| Containerisation | Docker, Docker Compose |
| Cloud hosting | Azure App Service, App Service Plan |
| Container registry | Azure Container Registry (ACR) |
| Infrastructure as Code | Terraform, Azure Storage (remote state) |
| CI/CD | GitHub Actions |
| Security and identity | Azure Key Vault, Managed Identity, Azure RBAC, GitHub OIDC, HTTPS |
| Networking | Azure Virtual Network, NSGs, Private DNS, Private Endpoint |
| Monitoring | Azure Monitor, Log Analytics, Application Insights, Azure Monitor Workbooks |

## Azure Cloud Architecture

SkillPulse SG is hosted on Azure App Service in the East Asia region. The application runs in a Docker container and connects to PostgreSQL and Key Vault through private networking. Terraform manages the cloud infrastructure, and Azure Monitor provides visibility into its health and performance.

![SkillPulse SG production infrastructure](docs/images/azure-architecture.png)

For more details, see the [Azure Cloud Architecture](docs/CLOUD-ARCHITECTURE.md).

## Fully Isolated Multi-Environment DevOps Architecture

Team members share one GitHub repository, Terraform configuration and CI/CD workflow. Each member can provision independent Azure resources, including a separate App Service, container registry, database, Key Vault, network and Terraform state. This allows members to develop and test changes without modifying other members' environments or production.

![Fully isolated multi-environment DevOps architecture](docs/images/SkillPulse_SG_Presentation_Multi_Environment_DevOps.png)

### Git Branching and CI/CD

| Branch | Deployment environment |
| --- | --- |
| `main` | Production |
| `feature/adam/dev` | Adam DEV |
| `feature/arun/dev` | Arun DEV |
| `feature/hanita/dev` | Hanita DEV |
| Other branches | CI checks only |

GitHub Actions runs automated tests on pushes and pull requests. A successful push to a configured deployment branch builds and deploys the application to its assigned Azure environment. Each developer's Azure resources and GitHub Environment must be configured before automated deployment can work.

Developers can create feature branches from their own DEV branch, test changes locally, and merge them into that DEV branch for Azure testing. After team review, approved changes can be merged into `main` for production deployment.

![Git branching and CI/CD workflow](docs/images/SkillPulse_SG_Branch_CICD_Workflow.png)

For more details, see the [Multi-Environment DevOps Architecture](docs/multi-environment-devops.md). New team members should start with the [New Collaborator Onboarding Guide](docs/collaborator-onboarding.md).

## Local Setup

Clone the repository:

```bash
git clone https://github.com/adamleongsg/skillpulse-sg.git
cd skillpulse-sg
```

### Option A — Docker Compose (Recommended)

Requires Docker with Compose v2. For a fresh installation, copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` to a long random password. Do not overwrite an existing `.env` or change the password of an existing database volume without a password migration.

```bash
docker compose up --build -d --wait
# First run only, on an empty local database:
docker compose exec app python app.py --demo
```

Open [http://localhost:8080](http://localhost:8080).

Rebuild using the same `docker compose up` command after code changes. View logs with `docker compose logs -f app` and stop with `docker compose down`.

### Option B — Python & SQLite

Requires Python 3.12. Activate a virtual environment and use a terminal without Azure or PostgreSQL environment overrides.

```bash
python -m pip install -r requirements.txt
# First run only, on an empty local database:
python app.py --db data/demo.db --demo
python app.py --db data/demo.db
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

### Local Demo Accounts

| Role | Email |
| --- | --- |
| Candidate | `candidate@demo.skillpulse.test` |
| Employer | `employer@demo.skillpulse.test` |
| Vendor | `vendor@demo.skillpulse.test` |
| Administrator | `admin@demo.skillpulse.test` |

All accounts use the password (at least 12 characters) chosen during `--demo` setup. These accounts are for local use only.

## Testing

With Python dependencies and Node.js installed:

```bash
python -m unittest discover -s tests -v
node --check static/app.js
node --test tests/test_markdown.js
```

[GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions) runs automated CI checks. Python tests use SQLite by default; for PostgreSQL tests, set `SKILLPULSE_TEST_DATABASE_URL` to a dedicated empty disposable database.

Never run tests or demo seeding against production. Do not commit secrets, `.env` files, private keys, database files or dumps, personal data, or Terraform state.

## Documentation

### Application

- [Quick User Guide](docs/USER-GUIDE.md)
- [Application Improvements — V1 to V3](docs/APPLICATION-IMPROVEMENTS.md)

### Cloud Infrastructure and DevOps

- [Azure Cloud Architecture](docs/CLOUD-ARCHITECTURE.md) — current production infrastructure.
- [Fully Isolated Multi-Environment DevOps Architecture](docs/multi-environment-devops.md) — environment isolation and CI/CD workflow.
- [New Collaborator Onboarding Guide](docs/collaborator-onboarding.md) — set up your own DEV environment using the shared Terraform and CI/CD configuration.
- [App Service Migration Guide](docs/app-service-migration/README.md) — step-by-step record of the migration from the original VM to App Service and the development of the multi-environment architecture.

### Legacy Infrastructure

- [Original VM-Based Azure Deployment Guide](infra/AZURE-DEPLOYMENT.md) — historical reference for the original VM architecture, not the current deployment procedure.
