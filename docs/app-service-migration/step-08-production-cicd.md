# Step 8 — Configure Production CI/CD

[← Previous: Step 7 (continued)](step-07b-database-migration.md) | [Table of Contents](README.md) | [Next: Step 9 →](step-09-custom-domain-migration.md)

**In this chapter**

- [Step 8.1 — Create the GitHub Production Environment](#step-81--create-the-github-production-environment)
- [Step 8.2 — Create the Production GitHub Actions Deployment Identity](#step-82--create-the-production-github-actions-deployment-identity)
- [Step 8.3 — Provision and Verify the Production Deployment Identity](#step-83--provision-and-verify-the-production-deployment-identity)
- [Step 8.4 — Configure Production GitHub Environment Secrets and Variables](#step-84--configure-production-github-environment-secrets-and-variables)
- [Step 8.5 — Enable Automatic Production Deployment](#step-85--enable-automatic-production-deployment)
- [Step 8.6 — Merge into Main and Trigger the First Production CI/CD Deployment](#step-86--merge-into-main-and-trigger-the-first-production-cicd-deployment)
- [Step 8.7 — Verify Production Release and Synchronize Local Repository](#step-87--verify-production-release-and-synchronize-local-repository)

---

Our next objective is to make production deployments automatic whenever changes are merged into `main` and CI tests pass.

![Step 8 — Configure Production CI/CD — reference image (original page 315)](../images/app-service-migration/page-315-image-01.png)

I have checked our current GitHub repository. The reusable Terraform OIDC configuration and shared CI/CD workflow are already available in `main`. We only need to configure the production environment, enable its deployment identity and add the `main` branch deployment mapping.

## Step 8.1 — Create the GitHub Production Environment

### Step 8.1.1 — Create a new environment

1. Open your SkillPulse SG repository environments settings.
2. Select **New environment**.
3. Enter the environment name:

```text
production
```

4. Select **Configure environment**.

### Step 8.1.2 — Restrict deployment branches

Under **Deployment branches and tags**:

1. Select **Selected branches and tags**.
2. Select **Add deployment branch or tag rule**.
3. Configure the following:

| **Setting** | **Value** |
| --- | --- |
| Ref type | Branch |
| Name pattern | `main` |

4. Click **Add rule**.

**Why?**

The production environment must only accept deployments from `main`. GitHub's deployment branch rules provide an additional restriction beyond the branch selection logic in our workflow.

### Step 8.1.3 — Configure deployment protection

Use the following configuration:

| **Setting** | **Configuration** |
| --- | --- |
| Required reviewers | Disabled |
| Wait timer | Disabled |
| Allowed deployment branch | `main` only |
| Environment secrets | Configure later |
| Environment variables | Configure later |

**Why disable required reviewers at the environment level?**

We already have pull request reviews and required CI checks protecting `main`. You requested automatic deployment after merging, so we will not introduce an additional manual deployment approval.

Any permitted push to `main`, including a merge or a direct push by an administrator with bypass permission, will trigger the production workflow once we configure it.

### Step 8.1.4 — Verify all GitHub environments

Your repository should now contain these four environments:

| **GitHub environment** | **Allowed deployment branch** |
| --- | --- |
| `adam-dev` | `feature/adam/dev` |
| `arun-dev` | `feature/arun/dev` |
| `hanita-dev` | `feature/hanita/dev` |
| `production` | `main` |

Each environment will use its own Azure identity, resource group, container registry, App Service and database.

## Step 8.2 — Create the Production GitHub Actions Deployment Identity

We will reuse the Terraform OIDC configuration that we previously implemented for Adam DEV. No new Terraform files are required.

### Step 8.2.1 — Verify the production deployment branch

Click the `production` environment and confirm:

- Deployment branches and tags: **Selected branches and tags**
- Ref type: **Branch**
- Allowed branch: `main` **only**

**Why?**

Our Azure federated identity trusts the GitHub `production` environment. We must ensure that feature branches cannot use that identity to deploy into production.

### Step 8.2.2 — Enable production GitHub Actions identity

Open PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

notepad production.tfvars
```

Change:

```hcl
github_cd_enabled = false
```

To:

```hcl
github_cd_enabled = true
```

Save the file.

**Why?**

Our existing Terraform configuration uses this variable to provision all the Azure identity resources required for GitHub Actions deployment.

The following five resources will be created:

| **Resource** | **Purpose** |
| --- | --- |
| User-assigned Managed Identity | GitHub Actions deployment identity |
| Federated Identity Credential | Establish OIDC trust with GitHub |
| AcrPush role assignment | Push images into production ACR |
| Reader role assignment | Read production ACR configuration |
| Website Contributor role assignment | Manage and restart production App Service |

![Step 8.2.2 — Enable production GitHub Actions identity — reference image (original page 319)](../images/app-service-migration/page-319-image-01.png)

This deployment identity is separate from the App Service's system-assigned Managed Identity, which handles runtime Key Vault access.

### Step 8.2.3 — Verify the existing OIDC configuration

```powershell
Get-Content github-oidc.tf
```

Confirm that it contains the immutable GitHub OIDC subject we configured previously:

```hcl
subject = "repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:${var.deployment_name}"
```

Because `deployment_name` is `production`, Terraform will configure the following subject:

```text
repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:production
```

**Why?**

The same Terraform code can support every isolated environment by using the environment name as part of the federated identity subject.

### Step 8.2.4 — Format and validate Terraform

```powershell
terraform fmt

terraform validate

git status --short
```

Expected result:

```text
Success! The configuration is valid.
```

`git status --short` should remain empty because `production.tfvars` is excluded from Git.

### Step 8.2.5 — Generate the production OIDC Terraform plan

```powershell
$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -input=false `
        -var-file="production.tfvars" `
        -out="production-github-oidc.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform plan failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Expected plan:

```text
Plan: 5 to add, 1 to change, 0 to destroy.
```

The one in-place change may be the recurring App Service diagnostic setting update.

**The running production website and its database should not be modified by this identity provisioning operation.**

## Step 8.3 — Provision and Verify the Production Deployment Identity

### Step 8.3.1 — Apply the reviewed Terraform plan

Ensure the GitHub `production` environment allows deployments from `main` only, then run:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "production-github-oidc.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform apply failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Expected result:

```text
Apply complete! Resources: 5 added, 1 changed, 0 destroyed.
```

**Why?**

This provisions the Azure resources required for GitHub Actions to authenticate and deploy application images into production without using a stored Azure client password.

### Step 8.3.2 — Verify the Managed Identity

```powershell
$rg = terraform output -raw resource_group_name
$identityName = terraform output -raw github_actions_identity_name
$githubPrincipalId = terraform output -raw github_actions_principal_id

az identity show `
    --name $identityName `
    --resource-group $rg `
    --query "{Name:name,ClientId:clientId,PrincipalId:principalId}" `
    --output table
```

Expected identity name:

```text
id-skillpulse-production-github
```

**Why?**

This verifies that production has its own dedicated deployment identity, independent of the Adam DEV deployment identity.

### Step 8.3.3 — Verify the Federated Identity Credential

```powershell
az identity federated-credential list `
    --identity-name $identityName `
    --resource-group $rg `
    --query "[].{Name:name,Issuer:issuer,Subject:subject,Audience:audiences[0]}" `
    --output table
```

Expected configuration:

| **Property** | **Expected value** |
| --- | --- |
| Name | `github-production` |
| Issuer | `https://token.actions.githubusercontent.com` |
| Subject | `repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:production` |
| Audience | `api://AzureADTokenExchange` |

**Why?**

We need to confirm that Azure trusts the correct GitHub repository and production environment rather than the Adam DEV environment.

### Step 8.3.4 — Verify Azure RBAC permissions

Retrieve the production resource IDs:

```powershell
$acrId = terraform output -raw acr_id
$appId = terraform output -raw app_service_id
```

Verify ACR permissions:

```powershell
az role assignment list `
    --scope $acrId `
    --query "[?principalId=='$githubPrincipalId'].roleDefinitionName" `
    --output table
```

Expected result:

```text
Result
--------
Reader
AcrPush
```

Verify App Service permissions:

```powershell
az role assignment list `
    --scope $appId `
    --query "[?principalId=='$githubPrincipalId'].roleDefinitionName" `
    --output table
```

Expected result:

```text
Result
-------------------
Website Contributor
```

**Why?**

We are applying the principle of least privilege by scoping the deployment identity's Azure RBAC roles to the production ACR and App Service rather than granting subscription-wide Contributor access.

The deployment identity is not directly granted PostgreSQL or Key Vault permissions.

### Step 8.3.5 — Verify that production is still healthy

```powershell
$appUrl = terraform output -raw app_service_url

Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

**Why?**

Provisioning a deployment identity should not interrupt the existing production website.

## Step 8.4 — Configure Production GitHub Environment Secrets and Variables

We will now connect the GitHub `production` environment to the newly created Azure deployment identity and production resources.

Our existing CI/CD workflow already supports environment-specific secrets and variables.

### Step 8.4.1 — Retrieve Azure authentication values

In PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$rg = terraform output -raw resource_group_name
$identityName = terraform output -raw github_actions_identity_name

$identity = az identity show `
    --name $identityName `
    --resource-group $rg `
    --output json | ConvertFrom-Json

[PSCustomObject]@{
    AZURE_CLIENT_ID       = $identity.clientId
    AZURE_TENANT_ID       = $identity.tenantId
    AZURE_SUBSCRIPTION_ID = ($identity.id -split '/')[2]
} | Format-List
```

**Why?**

These three identifiers tell the Azure Login GitHub Action which identity, Microsoft Entra tenant and subscription to authenticate against.

We retrieve them directly from the production deployment identity to avoid accidentally using Adam DEV's identity.

### Step 8.4.2 — Configure GitHub environment secrets

Open the [production GitHub environment settings](https://github.com/adamleongsg/skillpulse-sg/settings/environments).

Click **production → Environment secrets → Add secret**.

Create these three environment secrets using the values retrieved above:

| **Secret name** | **Value** |
| --- | --- |
| `AZURE_CLIENT_ID` | Production Managed Identity client ID |
| `AZURE_TENANT_ID` | Microsoft Entra tenant ID |
| `AZURE_SUBSCRIPTION_ID` | Azure subscription ID |

Your production client ID should be:

```text
<YOUR_PRODUCTION_MANAGED_IDENTITY_CLIENT_ID>
```

**Why?**

Environment-level secrets allow us to use the same workflow for every deployment environment while keeping authentication configurations separate. Microsoft also recommends environment secrets for OIDC authentication in public GitHub repositories.

**Important:** No Azure client password, PostgreSQL administrator password or database application password is required in GitHub.

### Step 8.4.3 — Retrieve the production environment variables

```powershell
[PSCustomObject]@{
    AZURE_RESOURCE_GROUP = (terraform output -raw resource_group_name)
    ACR_NAME             = (terraform output -raw acr_name)
    ACR_LOGIN_SERVER     = (terraform output -raw acr_login_server)
    APP_SERVICE_NAME     = (terraform output -raw app_service_name)
    APP_SERVICE_URL      = (terraform output -raw app_service_url)
} | Format-List
```

**Why?**

These values identify the exact production resources that the shared CI/CD workflow must deploy to.

### Step 8.4.4 — Configure GitHub environment variables

Under the GitHub `production` environment, locate **Environment variables → Add variable**.

Create the following five variables:

| **Variable name** | **Value** |
| --- | --- |
| `AZURE_RESOURCE_GROUP` | `rg-skillpulse-production` |
| `ACR_NAME` | `acrspproduction67eb19668882` |
| `ACR_LOGIN_SERVER` | `acrspproduction67eb19668882.azurecr.io` |
| `APP_SERVICE_NAME` | `app-skillpulse-production-67eb19668882` |
| `APP_SERVICE_URL` | `https://app-skillpulse-production-67eb19668882.azurewebsites.net` |

**Why?**

We do not need to hardcode production resource names inside `ci.yml`. GitHub Actions dynamically obtains the appropriate values from the selected GitHub environment.

This allows us to maintain one reusable workflow for all team members and production.

![Step 8.4.4 — Configure GitHub environment variables — reference image (original page 329)](../images/app-service-migration/page-329-image-01.png)

### Step 8.4.5 — Verify GitHub environment configuration

Your GitHub Environments page should now show:

| **Environment** | **Protection rules** | **Secrets** | **Variables** |
| --- | --- | --- | --- |
| production | 1 | 3 | 5 |
| adam-dev | 1 | 3 | 5 |

At this stage, production CI/CD is prepared but not yet activated. The existing workflow still does not map `main` to the production environment.

Both GitHub environments now have their own protection rule, three secrets and five variables.

## Step 8.5 — Enable Automatic Production Deployment

We will modify the existing CI/CD workflow to include the `main` branch as a production deployment target.

Importantly, we will make this change in **Adam DEV first**, not directly in `main`.

### Step 8.5.1 — Switch to Adam's development project

Open PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

git status --short
```

Ensure the working directory has no uncommitted changes.

```powershell
git switch feature/adam/dev

git pull --ff-only origin feature/adam/dev

git fetch origin

git merge --ff-only origin/main
```

Verify the current branch:

```powershell
git branch --show-current
```

Expected result:

```text
feature/adam/dev
```

**Why?**

We should develop and test CI/CD changes through the same development process that we expect our team members to follow. The production checkout is reserved for production infrastructure administration.

### Step 8.5.2 — Modify the CI/CD workflow

Open the workflow file:

```powershell
notepad .github/workflows/ci.yml
```

Locate the `Select deployment environment` step.

Replace its existing `case` statement with:

```yaml
        run: |
          case "$GITHUB_REF" in
            refs/heads/main)
              target_environment="production"
              ;;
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

The only new branch mapping is:

```text
refs/heads/main)
  target_environment="production"
  ;;
```

**Why?**

Our CI/CD workflow already handles environment-specific Azure authentication, Docker builds, ACR image pushes, App Service restarts and health checks.

Adding this mapping enables production deployment without duplicating the deployment job.

### Step 8.5.3 — Understand the deployment routing

![Step 8.5.3 — Understand the deployment routing — reference image (original page 332)](../images/app-service-migration/page-332-image-01.png)

Other feature branches and pull request events continue to run CI tests without triggering deployment.

### Step 8.5.4 — Review the workflow changes

Save the file, then run:

```powershell
git --no-pager diff -- .github/workflows/ci.yml

git --no-pager diff --check

git status --short
```

Expected difference:

```text
           case "$GITHUB_REF" in
+            refs/heads/main)
+              target_environment="production"
+              ;;
             refs/heads/feature/adam/dev)
               target_environment="adam-dev"
               ;;
```

Expected status:

```text
 M .github/workflows/ci.yml
```

**Why?**

We want to ensure that only the production branch mapping has changed. The existing, successfully tested CI/CD deployment logic should remain unchanged.

### Step 8.5.5 — Commit and push to Adam DEV

```powershell
git add .github/workflows/ci.yml

git commit -m "Enable automated production deployment from main"

git push origin feature/adam/dev
```

**Why?**

The push will trigger the updated workflow, but because the branch is `feature/adam/dev`, GitHub Actions will deploy only to Adam DEV.

Production will remain unchanged until we merge this update into `main`.

### Step 8.5.6 — Verify the development CI/CD run

Open your [GitHub Actions page](https://github.com/adamleongsg/skillpulse-sg/actions).

The new workflow run should show:

![Step 8.5.6 — Verify the development CI/CD run — reference image (original page 334)](../images/app-service-migration/page-334-image-01.png)

## Step 8.6 — Merge into Main and Trigger the First Production CI/CD Deployment

### Step 8.6.1 — Create a pull request

Open [Create Pull Request](https://github.com/adamleongsg/skillpulse-sg/compare/main...feature/adam/dev).

Verify the branch selection:

| **Setting** | **Branch** |
| --- | --- |
| Base | `main` |
| Compare | `feature/adam/dev` |

**Pull request title:**

```text
Enable automated production deployment from main
```

**Description:**

```text
Enable automatic production deployment through the existing shared CI/CD workflow.

- Map the main branch to the production GitHub environment.
- Reuse the existing OIDC-based Azure deployment process.
- Preserve isolated development environment deployments.
- Verify CI tests and Adam DEV deployment before production release.

No application code or infrastructure configuration changes.
```

Click **Create pull request**.

**Why?**

Even changes to CI/CD configuration should follow the same pull request and review process as application code changes.

### Step 8.6.2 — Verify pull request checks

Wait until all required CI checks pass.

The deployment job may appear as skipped for the pull request event. This is expected because our workflow only deploys when code is pushed to a mapped branch.

### Step 8.6.3 — Merge the pull request

As we previously agreed, you may use your repository owner bypass permission if the only outstanding requirement is an approving review.

Before using it, ensure:

- All required CI checks have passed.
- The pull request contains only the three expected workflow additions.
- There are no unresolved merge conflicts.

Select **Merge pull request → Confirm merge**.

Do not delete `feature/adam/dev` after merging. It is your permanent development branch.

**Why?**

Merging the pull request produces a new push event on `main`. Our updated workflow will automatically select the `production` GitHub environment.

### Step 8.6.4 — Monitor the production deployment

Open the [GitHub Actions page](https://github.com/adamleongsg/skillpulse-sg/actions).

Select the latest workflow run for the `main` branch.

The expected execution flow is:

![Step 8.6.4 — Monitor the production deployment — reference image (original page 336)](../images/app-service-migration/page-336-image-01.png)

Inside the deployment job, verify that the following steps pass:

1. Build deployment image.
2. Authenticate to Azure using OIDC.
3. Verify target App Service configuration.
4. Authenticate to Azure Container Registry.
5. Push versioned container image.
6. Promote current branch revision.
7. Restart Azure App Service.
8. Verify deployed application health.

### Step 8.6.5 — Verify the production website

After the GitHub Actions deployment succeeds, open Windows PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production

git switch main

git pull --ff-only origin main

$appUrl = terraform -chdir=infra/terraform/app-service output -raw app_service_url

Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

**Why?**

This confirms that the updated production container is running and communicating with the existing migrated PostgreSQL database.

## Step 8.7 — Verify Production Release and Synchronize Local Repository

### Step 8.7.1 — Synchronize the production checkout

Your local production project has an uncommitted modification to `.github/workflows/ci.yml`. We will preserve it using Git stash before synchronizing.

```powershell
cd D:\Projects\SkillPulse_SG_Production

git stash push -m "Preserve local workflow before production sync" -- .github/workflows/ci.yml

git pull --ff-only origin main

git status --short

git rev-parse HEAD
```

Expected commit SHA:

```text
acf1fb6d77b073912eb2223b9bf130dec57b7294
```

**Why?**

The production checkout should match the approved version of `main` on GitHub. Git stash preserves your local workflow modification without committing or discarding it.

Do not use `git stash pop` at this stage, as we want to keep the production checkout synchronized with `main`.

### Step 8.7.2 — Retrieve the production release information

```powershell
$commitSha = git rev-parse HEAD

$acr = terraform -chdir=infra/terraform/app-service output -raw acr_name

$rg = terraform -chdir=infra/terraform/app-service output -raw resource_group_name

$app = terraform -chdir=infra/terraform/app-service output -raw app_service_name

$appUrl = terraform -chdir=infra/terraform/app-service output -raw app_service_url

[PSCustomObject]@{
    CommitSHA     = $commitSha
    ACR           = $acr
    ResourceGroup = $rg
    AppService    = $app
    Website       = $appUrl
} | Format-List
```

### Step 8.7.3 — Verify production ACR image tags

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

Expected tags include:

```text
a5f89972c8dbd0b24fc795307c3dc06770d7523d
acf1fb6d77b073912eb2223b9bf130dec57b7294
active
```

**Why?**

The commit SHA identifies the specific image built by GitHub Actions, while `active` identifies the image selected for deployment.

The previous image is still available if we need an application rollback.

### Step 8.7.4 — Compare container image digests

```powershell
$versionDigest = az acr repository show `
    --name $acr `
    --image "skillpulse:$commitSha" `
    --query digest `
    --output tsv

$activeDigest = az acr repository show `
    --name $acr `
    --image "skillpulse:active" `
    --query digest `
    --output tsv

[PSCustomObject]@{
    VersionImage = $versionDigest
    ActiveImage  = $activeDigest
    SameImage    = ([bool]$versionDigest -and ($versionDigest -eq $activeDigest))
} | Format-List
```

Expected result:

```text
SameImage : True
```

**Why?**

Matching digests confirm that the `active` image in production ACR corresponds to the image built from the latest `main` commit.

Together with the successful App Service restart and health check, this provides practical deployment verification.

### Step 8.7.5 — Verify production App Service

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,State:state,Enabled:enabled,HttpsOnly:httpsOnly}" `
    --output table
az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{Image:linuxFxVersion,ManagedIdentityPull:acrUseManagedIdentityCreds}" `
    --output table
Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

---

[← Previous: Step 7 (continued)](step-07b-database-migration.md) | [Table of Contents](README.md) | [Next: Step 9 →](step-09-custom-domain-migration.md)
