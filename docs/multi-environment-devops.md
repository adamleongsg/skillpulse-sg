# SkillPulse SG — Fully Isolated Multi-Environment DevOps Architecture

## 1. Overview

SkillPulse SG uses a fully isolated multi-environment architecture to support collaborative development, independent testing and controlled production deployment.

All team members share one GitHub repository, but each member can deploy the application to a separate development environment without modifying the live application or another member's infrastructure.

![Fully Isolated Multi-Environment DevOps Architecture](images/SkillPulse_SG_Presentation_Multi_Environment_DevOps.png)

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

## 5. Git Branching and CI/CD Workflow

All team members share one GitHub repository. Each member has a separate development branch and can work on new features without affecting the Production environment or another member's DEV environment.

![Git Branching and CI/CD Workflow](images/SkillPulse_SG_Branch_CICD_Workflow.png)

The diagram shows how Member 1 develops and tests changes before merging them into the shared Production branch. Members 2 and 3 can follow the same workflow once their environments are configured.

### 5.1 Main Branch

The `main` branch is the shared Production branch. It contains application code intended for production.

When changes are merged into `main`, GitHub Actions automatically runs the CI tests and deploys the application to the Production Azure environment if the tests and deployment checks pass.

### 5.2 Individual Development Branches

Each team member has a separate development and deployment branch.

| Git branch (example) | Deployment environment |
|---|---|
| `feature/member1/dev` | Member 1 DEV |
| `feature/member2/dev` | Member 2 DEV |
| `feature/member3/dev` | Member 3 DEV |
| `main` | Production |

The member numbers are used in the diagram as examples. In our repository, the assigned branches are `feature/adam/dev`, `feature/arun/dev` and `feature/hanita/dev`. Each member configures their own GitHub environment and Azure resources before deploying.

Each member's DEV branch acts as their personal integration branch. GitHub Actions maps each configured deployment branch to its own environment.

### 5.3 Feature and Testing Branches

Team members can create additional branches from their own DEV branch to work on new features, bug fixes or experiments.

For example, Member 1 creates:

- `feature/member1/testing1`
- `feature/member1/testing2`

Changes pushed to these testing branches do not automatically deploy to Azure under our current workflow. This allows Member 1 to continue developing without changing the application already running in their DEV environment.

Use separate branch names such as `feature/member1/testing1`, not `feature/member1/dev/testing1`. Git does not allow the latter to coexist with `feature/member1/dev`.

### 5.4 Merge into the Development Branch

When Testing1 is ready, Member 1 merges `feature/member1/testing1` into `feature/member1/dev` and pushes the changes to GitHub.

GitHub Actions automatically:

1. Runs the application tests.
2. Builds the Docker image.
3. Pushes the image to Member 1's Azure Container Registry.
4. Deploys the application to Member 1's Azure App Service if the tests, build and deployment checks pass.

Member 1 can then test the updated application in their own Azure environment while continuing to work on Testing2.

### 5.5 Merge into the Main Branch

After testing is complete, Member 1 creates a pull request to merge `feature/member1/dev` into `main`.

Once the required reviews and checks have passed, the changes can be merged. The push to `main` triggers GitHub Actions to test, build and deploy the updated application to the Production Azure environment.

The same process applies to Members 2 and 3. Their work is tested in their own DEV environments before it is proposed for release to Production.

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

To smoke-test the Hanita development pipeline, push a documentation-only commit to `feature/hanita/dev`. It runs the full checks and deploys to `hanita-dev`; do not use `main` for this test.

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
