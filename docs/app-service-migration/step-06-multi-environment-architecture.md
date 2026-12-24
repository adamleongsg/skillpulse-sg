# Step 6 — Implement Fully Isolated Multi-Environment DevOps Architecture

[← Previous: Step 5](step-05-multi-environment-cicd.md) | [Table of Contents](README.md) | [Next: Step 7 →](step-07a-production-infrastructure.md)

**In this chapter**

- [Step 6.1 — Define the team deployment branches and environments](#step-61--define-the-team-deployment-branches-and-environments)
- [Step 6.2 — Implement a shared multi-environment CI/CD workflow](#step-62--implement-a-shared-multi-environment-cicd-workflow)
- [Step 6.3 — Prepare the shared development baseline](#step-63--prepare-the-shared-development-baseline)

---

Now that Adam DEV has been successfully tested, we can extend the architecture to support the entire team.

![Step 6 — Implement Fully Isolated Multi-Environment DevOps Architecture — reference image (original page 208)](../images/app-service-migration/page-208-image-01.png)

## Step 6.1 — Define the team deployment branches and environments

| **Team member** | **GitHub branch** | **GitHub Environment** |
| --- | --- | --- |
| Adam | `feature/adam/dev` | `adam-dev` |
| Arun | `feature/arun/dev` | `arun-dev` |
| Hanita | `feature/hanita/dev` | `hanita-dev` |
| Production | `main` | `production` |

**Why?**

- Consistent branch naming across all team members.
- Easier CI/CD workflow configuration.
- Clear separation between development and production.
- No dependency on a specific feature or migration task.

### What happens to the existing migration branch?

We will transition it as follows:

![What happens to the existing migration branch? — reference image (original page 209)](../images/app-service-migration/page-209-image-01.png)

We only need to update the GitHub Actions branch condition and the GitHub Environment deployment branch restriction.

**No changes to Terraform, Azure managed identities, OIDC federation, PostgreSQL, Key Vault or other Azure resources are required.**

Do not rename or delete the existing migration branch yet. We will create `feature/adam/dev` from the tested migration code, verify its CI/CD pipeline, and then retire the old branch when it is no longer needed.

## Step 6.2 — Implement a shared multi-environment CI/CD workflow

Currently, our GitHub Actions deployment job is specifically configured for Adam DEV.

We will now modify the workflow so that the same deployment job automatically selects the correct Azure environment based on the branch receiving a push.

![Step 6.2 — Implement a shared multi-environment CI/CD workflow — reference image (original page 210)](../images/app-service-migration/page-210-image-01.png)

### Step 6.2.1 — Update the Adam DEV GitHub Environment branch rule

Open [GitHub Environments](https://github.com/adamleongsg/skillpulse-sg/settings/environments).

Select `adam-dev`.

Under **Deployment branches and tags**, add a new branch rule:

```text
feature/adam/dev
```

For now, keep the existing branch rule:

```text
feature/adam/app-service-migration
```

Ensure the other two environments are also configured with their designated branch rules.

| **GitHub Environment** | **Allowed deployment branches** |
| --- | --- |
| `adam-dev` | `feature/adam/dev` and `feature/adam/app-service-migration` (temporary) |
| `arun-dev` | `feature/arun/dev` |
| `hanita-dev` | `feature/hanita/dev` |

**Why?**

We need to authorize the new Adam development branch to use the existing environment's secrets and variables.

Keeping the migration branch temporarily allows us to preserve the previously tested deployment route until the new branch has been verified.

### Step 6.2.2 — Create the new Adam development branch

Run in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

git status --short

git switch feature/adam/app-service-migration

git pull --ff-only origin feature/adam/app-service-migration
```

Ensure the working directory is clean.

Create the new branch:

```powershell
git switch -c feature/adam/dev
```

Verify:

```powershell
git branch --show-current
```

Expected result:

```text
feature/adam/dev
```

**Why?**

Instead of creating the new development branch from the existing `main` branch, we create it from the migration branch because it contains our latest tested App Service infrastructure and working CI/CD configuration.

### Step 6.2.3 — Add a deployment environment selection job

Open:

```text
.github/workflows/ci.yml
```

Find the existing deployment job beginning with:

```yaml
  deploy-adam-dev:
```

Immediately before this job, insert:

```yaml
  deployment_target:
    name: Determine deployment environment
    runs-on: ubuntu-latest

    if: github.event_name == 'push'

    permissions: {}

    outputs:
      target_environment: ${{ steps.select.outputs.target_environment }}

    steps:
      - name: Select deployment environment
        id: select
        shell: bash
        run: |
          case "$GITHUB_REF" in
            refs/heads/feature/adam/dev)
              target_environment="adam-dev"
              ;;
            refs/heads/feature/arun/dev)
              target_environment="arun-dev"
              ;;
            refs/heads/feature/hanita/dev)
              target_environment="hanita-dev"
              ;;
            *)
              target_environment=""
              ;;
          esac

          echo "target_environment=$target_environment" >> "$GITHUB_OUTPUT"
          echo "Target environment: $target_environment"
```

**Why?**

This job identifies the target deployment environment based on the branch that triggered the workflow.

We use `GITHUB_OUTPUT` to pass the selected environment to the deployment job. GitHub Actions supports passing job outputs to dependent jobs through the `needs` context.

If the push comes from another branch, no deployment target is selected.

### Step 6.2.4 — Modify the existing deployment job

Find the following section:

```yaml
  deploy-adam-dev:
    name: Deploy to Adam DEV
    needs: test

    if: github.event_name == 'push' && github.ref == 'refs/heads/feature/adam/app-service-migration'

    runs-on: ubuntu-latest
    timeout-minutes: 30

    environment: adam-dev

    concurrency:
      group: deploy-adam-dev
      cancel-in-progress: false
```

Replace that section with:

```yaml
  deploy:
    name: Deploy to ${{ needs.deployment_target.outputs.target_environment }}

    needs:
      - test
      - deployment_target

    if: github.event_name == 'push' && needs.deployment_target.outputs.target_environment != ''

    runs-on: ubuntu-latest
    timeout-minutes: 30

    environment: ${{ needs.deployment_target.outputs.target_environment }}

    concurrency:
      group: deploy-${{ needs.deployment_target.outputs.target_environment }}
      cancel-in-progress: false
```

Keep everything below this section unchanged, including:

- Permissions
- Environment variables
- Docker image build
- Azure OIDC authentication
- ACR authentication and image push
- Image promotion
- App Service restart
- Application health check

**Why?**

We are converting a deployment job dedicated to Adam into a shared deployment job that can be reused by every team member.

| **Configuration** | **Purpose** |
| --- | --- |
| `needs: test` | Requires successful CI testing. |
| `needs: deployment_target` | Requires a deployment environment to be selected. |
| Dynamic `environment` | Loads the selected environment's secrets and variables. |
| Dynamic `concurrency` | Prevents simultaneous deployments to the same environment while allowing separate environments to deploy independently. |

### Step 6.2.5 — Review the updated workflow

Save `ci.yml`, then run:

```powershell
git branch --show-current

git status --short

git --no-pager diff -- .github/workflows/ci.yml

git --no-pager diff --check
```

The workflow should now contain three jobs:

| **Job** | **Responsibility** |
| --- | --- |
| `test` | Application testing |
| `deployment_target` | Select the deployment environment |
| `deploy` | Deploy the application to the selected Azure environment |

**Why?**

We deliberately separate application testing, environment selection and deployment responsibilities. This avoids duplicating the entire deployment job for every team member.

### Step 6.2.6 — Commit the shared CI/CD workflow

Run:

```powershell
git add .github/workflows/ci.yml

git --no-pager diff --cached --check

git --no-pager diff --cached --stat

git commit -m "Generalize CI/CD workflow for isolated development environments"
```

**Why?**

This commit records our transition from an Adam-specific deployment workflow to a shared multi-environment workflow.

### Step 6.2.7 — Push the new Adam DEV branch

Run:

```powershell
git push -u origin feature/adam/dev
```

**Why?**

The `-u` option establishes the upstream tracking relationship between your local branch and the remote GitHub branch.

Subsequent updates can simply be pushed using:

```powershell
git push
```

This first push will also trigger our updated CI/CD workflow.

### Step 6.2.8 — Verify the shared CI/CD workflow

Open the [SkillPulse SG GitHub Actions page](https://github.com/adamleongsg/skillpulse-sg/actions).

Select the latest workflow execution for `feature/adam/dev`.

The expected workflow structure is:

![Step 6.2.8 — Verify the shared CI/CD workflow — reference image (original page 219)](../images/app-service-migration/page-219-image-01.png)

Open the **Determine deployment environment** job and verify that the output contains:

```text
Target environment: adam-dev
```

**Why?**

We need to confirm that the new workflow correctly identifies the deployment environment based on the Git branch and continues to deploy to the existing Adam DEV infrastructure.

### Step 6.2.9 — Remove the old deployment branch rule

Open [GitHub Environments](https://github.com/adamleongsg/skillpulse-sg/settings/environments).

Select `adam-dev`.

Under **Deployment branches and tags**, remove:

```text
feature/adam/app-service-migration
```

Retain:

```text
feature/adam/dev
```

Your environment rules should now be:

| **GitHub Environment** | **Allowed deployment branch** |
| --- | --- |
| `adam-dev` | `feature/adam/dev` |
| `arun-dev` | `feature/arun/dev` |
| `hanita-dev` | `feature/hanita/dev` |

**Why?**

Now that the standardized Adam DEV branch is operational, we should prevent the old migration branch from deploying to the same environment.

Keep the old Git branch itself as a historical reference.

## Step 6.3 — Prepare the shared development baseline

Before Arun and Hanita begin development, we should establish a common, tested starting point in the `main` branch containing the shared Terraform infrastructure and CI/CD configuration.

### Step 6.3.1 — Review differences between Adam DEV and main

Run in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

git branch --show-current

git status --short

git fetch origin
```

Review the commits:

```powershell
git --no-pager log --oneline origin/main..HEAD
```

Review the changed files:

```powershell
git --no-pager diff --name-status origin/main...HEAD
```

Review the change statistics:

```powershell
git --no-pager diff --stat origin/main...HEAD
```

**Why?**

Before merging our tested App Service architecture into the main branch, we need to verify exactly which changes will be introduced.

This will allow our teammates to start from a common infrastructure and application codebase instead of relying on Adam's personal development branch.

At this stage, merging the shared configuration into `main` will not trigger an Azure production deployment because our new workflow has no deployment route for `main`.

### Step 6.3.2 — Configure main branch protection

We will protect the `main` branch while allowing the repository owner to retain administrative control over the project.

Team members must submit pull requests, pass CI tests and obtain approval before merging their changes.

#### 1. Open GitHub branch protection settings

Navigate to:

[SkillPulse SG — Branch settings](https://github.com/adamleongsg/skillpulse-sg/settings/branches)

Select **Add classic branch protection rule**.

Under **Branch name pattern**, enter:

```text
main
```

**Why?**

This ensures that the protection rules apply specifically to the main branch, without restricting the normal development activities of individual team members.

#### 2. Configure pull request requirements

Configure the following settings:

| **Setting** | **Configuration** |
| --- | --- |
| Require a pull request before merging | Enabled |
| Require approvals | Enabled |
| Required number of approvals before merging | 1 |
| Dismiss stale pull request approvals when new commits are pushed | Enabled |
| Require conversation resolution before merging | Enabled |

**Why?**

Pull requests allow team members to review, discuss and validate code changes before integrating them into the main branch.

Requiring approval helps prevent unreviewed changes from entering the shared codebase.

#### 3. Configure required CI status checks

Enable:

- **Require status checks to pass before merging**
- **Require branches to be up to date before merging**

Search for and select the following status check:

```text
test
```

Do not select `Determine deployment environment` or the deployment job as required status checks.

**Why?**

The `test` job verifies Python, PostgreSQL, JavaScript and Docker functionality.

The deployment jobs run only when code is pushed to authorized deployment branches. They are not required during pull request validation.

#### 4. Configure administrator bypass

Configure the following settings:

| **Setting** | **Configuration** |
| --- | --- |
| Do not allow bypassing the above settings | **Disabled (unchecked)** |
| Allow force pushes | Disabled |
| Allow deletions | Disabled |

**Why?**

Leaving administrator bypass available allows the repository owner to merge their own pull requests without requiring another team member's approval.

Ordinary collaborators must still comply with the main branch protection requirements.

The repository owner remains responsible for reviewing their changes and ensuring CI tests pass before merging.

#### 5. Save the branch protection rule

Click **Create** to save the configuration.

The resulting collaboration process will be:

![5. Save the branch protection rule — reference image (original page 224)](../images/app-service-migration/page-224-image-01.png)

### Step 6.3.3 — Create the App Service architecture pull request

Open:

[Create Pull Request — Adam DEV to main](https://github.com/adamleongsg/skillpulse-sg/compare/main...feature/adam/dev?expand=1)

Configure the branches:

| **Property** | **Value** |
| --- | --- |
| Base branch | `main` |
| Compare branch | `feature/adam/dev` |

**Why?**

We want to integrate our successfully tested App Service infrastructure and shared CI/CD configuration into the main branch, establishing a common codebase for the entire team.

#### Pull request title

```text
Implement isolated Azure App Service architecture and multi-environment CI/CD
```

Click **Create pull request**.

#### Expected behavior

GitHub Actions will automatically execute the CI tests.

| **Job** | **Expected result** |
| --- | --- |
| `test` | Passed |
| `Determine deployment environment` | Skipped |
| `deploy` | Skipped |

**Why?**

A pull request should test the proposed changes before merging, without deploying them to Azure.

### Step 6.3.5 — Synchronize the local main branch

After merging successfully, run:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

git switch main

git pull --ff-only origin main
```

Verify the latest commits:

```powershell
git --no-pager log --oneline -6
```

Verify that the App Service Terraform configuration exists:

```powershell
Get-ChildItem infra/terraform/app-service -File |
    Select-Object Name
```

**Why?**

We need to synchronize our local main branch with the updated GitHub repository.

The main branch will now contain the shared application code, reusable App Service Terraform configuration and multi-environment CI/CD workflow.

### Step 6.3.6 — Verify GitHub Actions on the main branch

Open [GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions) and check the workflow triggered by merging into `main`.

Expected results:

| **Job** | **Expected result** |
| --- | --- |
| `test` | Passed |
| Determine deployment environment | Passed |
| Deploy | Skipped |

The deployment environment selection job should return an empty target because production deployment has not yet been enabled.

**Why?**

We are integrating the shared infrastructure configuration into the main branch without deploying anything to production or modifying the existing VM environment.

We will now deploy the production environment.

---

[← Previous: Step 5](step-05-multi-environment-cicd.md) | [Table of Contents](README.md) | [Next: Step 7 →](step-07a-production-infrastructure.md)
