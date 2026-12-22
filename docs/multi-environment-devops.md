# SkillPulse SG — Fully Isolated Multi-Environment DevOps Architecture

## 1. Overview

SkillPulse SG uses a fully isolated multi-environment architecture to support collaborative development, independent testing and controlled production deployment.

All team members share one GitHub repository, but each member can deploy the application to a separate development environment without modifying the live application or another member's infrastructure.

![Fully Isolated Multi-Environment DevOps Architecture](.images/SkillPulse_SG_Presentation_Multi_Environment_DevOps.png)

## 2. Why We Chose This Architecture

When multiple developers work on a shared application, changes to code, database configurations or cloud resources can interrupt other developers or affect existing users.

We designed separate environments to address this problem. Each developer can test application features and infrastructure changes independently before submitting them for team review.

The production environment remains separate and is reserved for reviewed application releases.

## 3. Environment Structure

| Environment | Source branch | Purpose |
|---|---|---|
| Member 1 DEV | Assigned development branch | Independent application development and testing |
| Member 2 DEV | Assigned development branch | Independent application development and testing |
| Member 3 DEV | Assigned development branch | Independent application development and testing |
| Production | `main` | Live application deployment |

The development environments are independent deployment targets. Each member provisions their own Azure resources and configures their GitHub environment before deploying.

The member numbers in the diagram are illustrative labels for the configured developer branches; they do not require renaming the actual GitHub branches.

## 4. Independent Azure Infrastructure

Each environment is designed to use its own Azure resources rather than sharing the production infrastructure.

| Resource | Purpose |
|---|---|
| Azure App Service and App Service Plan | Host and run the application |
| Azure Container Registry | Store container images for that environment |
| PostgreSQL Flexible Server | Store environment-specific application data |
| Azure Key Vault | Protect environment-specific credentials |
| Virtual Network and security resources | Provide controlled private connectivity |
| Deployment managed identity | Authorize deployments to the designated environment |
| Monitoring resources | Monitor and troubleshoot the environment |
| Terraform state storage | Track and manage that environment's infrastructure independently |

This separation reduces the risk of development mistakes affecting production or other developers. Development and production do not use the same databases or credentials.

## 5. Shared GitHub Repository and Branching Strategy

All team members collaborate through a single GitHub repository. Each member works on their assigned development branch while the `main` branch contains the code intended for production.

The GitHub Actions workflow explicitly maps each configured branch to its corresponding deployment environment.

Changes made to a development branch are deployed to that member's testing environment rather than the production website.

Once development and testing are complete, the member submits a pull request to propose changes to `main`.

## 6. Automated CI/CD Workflow

We use one shared GitHub Actions workflow across all configured environments. This provides a consistent deployment process without requiring a separate pipeline for each team member.

The workflow performs the following operations:

1. Run automated application and integration tests.
2. Determine the target environment for a configured branch push.
3. Build a Docker image and identify it using the Git commit SHA.
4. Authenticate to Azure using the target environment's deployment identity and OpenID Connect (OIDC).
5. Verify that the target App Service is configured to use the correct registry and active image tag.
6. Push the versioned image to that environment's container registry.
7. Promote the current branch revision to the `active` image tag if it is still the latest commit.
8. Restart the target App Service and verify application health.

The environment-specific configuration determines where the image is stored and which App Service is deployed. The deployment identity is scoped to the required Azure resources.

Pull requests run CI tests, while deployment is triggered by a push to a configured deployment branch.

## 7. Production Release Process

Our intended release process is:

1. Develop and test changes in a member's independent DEV environment.
2. Submit a pull request to the `main` branch.
3. Review the proposed changes and resolve any issues.
4. Merge the approved pull request into `main`.
5. Allow GitHub Actions to test and deploy the updated application to production.
6. Verify that the production application is healthy after deployment.

This separates experimental development work from live application releases and reduces the risk of unreviewed changes reaching production.

## 8. Infrastructure Management with Terraform

All environments use the same shared Terraform configuration with environment-specific settings.

Each environment has its own Azure resources and remote Terraform state. This allows team members to manage their own infrastructure independently and reduces the risk of changing another environment accidentally.

The shared infrastructure configuration also makes the environment setup repeatable when a new collaborator joins the project.

## 9. Key Design Benefits

| Design decision | Benefit |
|---|---|
| Independent DEV environments | Allows team members to develop and test without disrupting one another |
| Separate production resources | Protects the live application and production data from development changes |
| Shared code repository | Supports team collaboration and version control |
| Shared CI/CD workflow | Provides a consistent automated deployment process |
| Environment-specific deployment identities | Limits deployment access to the appropriate Azure resources |
| Pull requests and code review | Supports controlled production releases |
| Shared Terraform configuration and separate state | Improves reproducibility and infrastructure management |

## 10. Conclusion

The fully isolated multi-environment architecture allows SkillPulse SG to combine independent development with coordinated team collaboration.

By separating Azure infrastructure while sharing the source code, Terraform configuration and CI/CD workflow, the team can test changes safely, maintain a consistent deployment process and protect the production environment.

This architecture also provides a repeatable foundation for onboarding new collaborators and supporting future project growth.
