# SkillPulse SG — App Service Migration Guide

## Purpose of this guide

This is the step-by-step record of how SkillPulse SG migrated from the original Azure VM-based environment to Azure App Service and built its fully isolated multi-environment DevOps architecture. It is intended to help team members understand and reproduce the infrastructure and CI/CD setup, not only use the completed platform.

Follow Steps 1–10 in order. The numbered instructions, commands, Why explanations and reference images come from the original migration guide. The long Steps 4 and 7 are divided into parts without renumbering the steps.

> **Before you start:** This is a historical migration guide, not an instruction to dismantle the current production environment. Work in a separate lab subscription or isolated lab resource groups with permission and your own backups. Replace example subscription IDs, account details, IP addresses, resource names, domains, paths and sample outputs with your own. Verify every Terraform plan before applying it. Do not run source database migration, DNS cutover or deletion commands against the live system. Never commit passwords, state files, plans, secrets or database dumps to GitHub.

## Starting architecture and target architecture

![VM-based architecture compared with App Service architecture](../images/app-service-migration/page-010-image-01.png)

The original application ran on a VM with Docker. The target uses a shared GitHub repository and Terraform configuration, independent Azure resources and Terraform state, and one shared CI/CD workflow that routes configured branches to the correct environment.

![Independent developer environments and shared repository](../images/app-service-migration/page-208-image-01.png)

See also [Cloud Architecture](../CLOUD-ARCHITECTURE.md), [Multi-Environment DevOps Architecture](../multi-environment-devops.md), and [New Collaborator Onboarding](../collaborator-onboarding.md).

## Prerequisites

- The original VM-based SkillPulse SG project and its infrastructure configuration, or a disposable lab copy.
- Git, GitHub repository access, VS Code and PowerShell.
- Azure CLI, Terraform and Docker Desktop.
- An Azure subscription with the necessary permissions, available credits or budget, and a separate lab configuration.
- Access to the original database and a verified backup before testing any data migration.

## Implementation roadmap

```mermaid
flowchart TD
    A["1. Create feature branch"] --> B["2. Audit existing infrastructure"]
    B --> C["3. Design App Service architecture"]
    C --> D["4. Build Terraform and deploy Adam DEV"]
    D --> E["5. Implement multi-environment CI/CD"]
    E --> F["6. Establish independent development architecture"]
    F --> G["7. Deploy production and migrate database"]
    G --> H["8. Configure production CI/CD"]
    H --> I["9. Migrate custom domain and TLS"]
    I --> J["10. Retire legacy VM; configure monitoring and budget"]
    J --> K["Migration complete"]
```

## Table of contents

| Step | Chapter |
| --- | --- |
| 1 | [Create a feature branch](step-01-feature-branch.md) |
| 2 | [Audit existing Azure resources and state](step-02-infrastructure-audit.md) |
| 3 | [Design App Service infrastructure](step-03-infrastructure-design.md) |
| 4A | [Develop Terraform resource definitions (4.1–4.13)](step-04a-terraform-resources.md) |
| 4B | [Configure remote state and deploy Adam DEV (4.14–4.21)](step-04b-backend-and-dev-deployment.md) |
| 4C | [Initialize the DEV application (4.22–4.29)](step-04c-initialize-dev-application.md) |
| 5 | [Implement multi-environment CI/CD](step-05-multi-environment-cicd.md) |
| 6 | [Implement isolated multi-environment architecture](step-06-multi-environment-architecture.md) |
| 7A | [Provision and initialize independent Production (7.1–7.9)](step-07a-production-infrastructure.md) |
| 7B | [Migrate database and activate Production (7.10–7.20)](step-07b-database-migration.md) |
| 8 | [Configure Production CI/CD](step-08-production-cicd.md) |
| 9 | [Migrate the custom domain and TLS](step-09-custom-domain-migration.md) |
| 10 | [Decommission legacy VM; monitoring and cost management](step-10-legacy-decommissioning.md) |

## How to use the guide

- Read the Why explanation before executing a command. Use the verification results to confirm each step before continuing.
- The examples are the original migration sequence. Early branch routing patterns and settings are design stages; the final CI/CD branch mapping is established later in the guide.
- Where the original document contains repeated checks or a gap in numbering, the original order is retained.
- If you only need to join the existing project and deploy a personal DEV environment, start with the [New Collaborator Onboarding Guide](../collaborator-onboarding.md) instead.

[Start at Step 1 →](step-01-feature-branch.md)
