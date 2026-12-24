# Step 5 — Implement Fully Isolated Multi-Environment CI/CD

[← Previous: Step 4 (continued)](step-04c-initialize-dev-application.md) | [Table of Contents](README.md) | [Next: Step 6 →](step-06-multi-environment-architecture.md)

**In this chapter**

- [Step 5.1 — Create the Adam DEV GitHub Environment](#step-51--create-the-adam-dev-github-environment)
- [Step 5.2 — Create Azure Managed Identity and OIDC Federation for GitHub Actions](#step-52--create-azure-managed-identity-and-oidc-federation-for-github-actions)
- [Step 5.3 — Configure GitHub Environment secrets and variables](#step-53--configure-github-environment-secrets-and-variables)
- [Step 5.4 — Prepare Azure App Service for automated container deployment](#step-54--prepare-azure-app-service-for-automated-container-deployment)
- [Step 5.5 — Implement GitHub Actions Continuous Deployment](#step-55--implement-github-actions-continuous-deployment)
- [Step 5.6 — Verify the automated deployment to Adam DEV](#step-56--verify-the-automated-deployment-to-adam-dev)

---

Now that the App Service migration has been proven in Adam DEV, we can start implementing our multi-environment deployment architecture.

![Step 5 — Implement Fully Isolated Multi-Environment CI/CD — reference image (original page 161)](../images/app-service-migration/page-161-image-01.png)

We will separate the deployment process into two responsibilities:

| **Process** | **Responsibility** |
| --- | --- |
| Terraform — Infrastructure deployment | Create and manage each environment's Azure resources |
| GitHub Actions — Application deployment | Build, test and deploy updated application images |

This means that a developer's normal code push will update their existing DEV environment instead of creating an entirely new set of chargeable resources every time.

## Step 5.1 — Create the Adam DEV GitHub Environment

### Step 5.1.1 — Open GitHub repository settings

Go to:

[SkillPulse SG — GitHub Environments](https://github.com/adamleongsg/skillpulse-sg/settings/environments)

Click **New environment**.

![Step 5.1.1 — Open GitHub repository settings — reference image (original page 162)](../images/app-service-migration/page-162-image-01.png)

Enter:

```text
adam-dev
```

Click **Configure environment**.

![Step 5.1.1 — Open GitHub repository settings — reference image (original page 162)](../images/app-service-migration/page-162-image-02.png)

**Why are we doing this?**

GitHub Environments allow us to maintain separate deployment configurations, secrets, variables and deployment restrictions for each environment.

Eventually, we will have:

| **GitHub Environment** | **Deployment target** |
| --- | --- |
| `adam-dev` | Adam's Azure resources |
| `arun-dev` | Arun's Azure resources |
| `hanita-dev` | Hanita's Azure resources |
| `production` | Production Azure resources |

### Step 5.1.2 — Configure deployment branch restrictions

Inside the `adam-dev` GitHub Environment:

1. Locate **Deployment branches and tags**.
2. Select **Selected branches and tags**.
3. Add a deployment branch rule.

![Step 5.1.2 — Configure deployment branch restrictions — reference image (original page 163)](../images/app-service-migration/page-163-image-01.png)

4. Select **Branch**.
5. Enter:

```text
feature/adam/app-service-migration
```

**Why are we doing this?**

This restricts which Git branches can deploy to the Adam DEV GitHub Environment. GitHub supports selected deployment branch rules for public repositories.

Initially, we will allow only the current migration branch. Later, we can expand this to `feature/adam/*` after configuring the team's branch access policies.

Note that branch-name restrictions alone prevent accidental cross-environment deployments but do not enforce individual developer ownership of branches. We will configure the necessary repository protections separately.

#### What we will do next

After creating the GitHub Environment, we will create a dedicated Azure identity for GitHub Actions using **OpenID Connect (OIDC)**.

This will allow GitHub Actions to authenticate to Azure without storing a permanent Azure client password.

We will also configure Terraform and GitHub Actions so they do not conflict over which Docker image is deployed.

## Step 5.2 — Create Azure Managed Identity and OIDC Federation for GitHub Actions

We need to establish a secure authentication mechanism that allows GitHub Actions to deploy SkillPulse SG to Azure without storing permanent Azure credentials in GitHub.

![Step 5.2 — Create Azure Managed Identity and OIDC Federation for GitHub Actions — reference image (original page 165)](../images/app-service-migration/page-165-image-01.png)

### Step 5.2.1 — Retrieve GitHub repository identification information

Run the following in PowerShell:

```powershell
$repoInfo = Invoke-RestMethod `
    -Uri "https://api.github.com/repos/adamleongsg/skillpulse-sg" `
    -Headers @{
        "User-Agent" = "SkillPulse-Setup"
        "Accept" = "application/vnd.github+json"
    }

[PSCustomObject]@{
    RepositoryOwner = $repoInfo.owner.login
    OwnerId         = $repoInfo.owner.id
    RepositoryName  = $repoInfo.name
    RepositoryId    = $repoInfo.id
} | Format-List
```

Expected result:

```text
RepositoryOwner : adamleongsg
OwnerId         : 266286466
RepositoryName  : skillpulse-sg
RepositoryId    : 1477791055
```

Generate the OIDC subject for Adam DEV:

```powershell
$environmentName = "adam-dev"

$oidcSubject = "repo:$($repoInfo.owner.login)@$($repoInfo.owner.id)/$($repoInfo.name)@$($repoInfo.id):environment:$environmentName"

$oidcSubject
```

Expected result:

```text
repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:adam-dev
```

**Why?**

GitHub uses an immutable OIDC subject format for repositories created after 15 July 2026. This format incorporates the repository owner's ID and repository ID, providing stronger protection against identity reassignment.

Azure must be configured with the exact subject that GitHub presents during authentication.

### Step 5.2.2 — Add the GitHub deployment configuration variable

Navigate to the Terraform directory:

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service
```

Open `variables.tf` and add:

```hcl
variable "github_cd_enabled" {
  description = "Enable GitHub Actions deployment identity and OIDC federation."
  type        = bool
  default     = false
}
```

**Why?**

This variable allows us to control whether Terraform creates GitHub Actions deployment resources for a particular environment.

An environment can initially be deployed and tested manually before enabling automated deployment.

### Step 5.2.3 — Create the GitHub Actions managed identity and federation

Create the following file:

```text
infra/terraform/app-service/github-oidc.tf
```

Add:

```hcl
resource "azurerm_user_assigned_identity" "github_actions" {
  count = var.github_cd_enabled ? 1 : 0

  name                = "id-${local.name_prefix}-github"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  tags = local.tags
}

resource "azurerm_federated_identity_credential" "github_actions" {
  count = var.github_cd_enabled ? 1 : 0

  name                      = "github-${var.deployment_name}"
  user_assigned_identity_id = azurerm_user_assigned_identity.github_actions[0].id

  issuer   = "https://token.actions.githubusercontent.com"
  audience = ["api://AzureADTokenExchange"]
  subject  = "repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:${var.deployment_name}"
}
```

**Why?**

We are creating two resources:

| **Resource** | **Purpose** |
| --- | --- |
| User-assigned managed identity | Provides GitHub Actions with its own Azure deployment identity. |
| Federated identity credential | Establishes trust between GitHub Actions and Microsoft Entra ID. |

We use a separate deployment identity instead of reusing the App Service's runtime identity.

The runtime identity accesses application resources such as Key Vault and ACR, while the deployment identity is responsible for updating the application.

### Step 5.2.4 — Configure Azure RBAC permissions

Append the following to `github-oidc.tf`:

```hcl
resource "azurerm_role_assignment" "github_acr_push" {
  count = var.github_cd_enabled ? 1 : 0

  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPush"
  principal_id         = azurerm_user_assigned_identity.github_actions[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "github_acr_reader" {
  count = var.github_cd_enabled ? 1 : 0

  scope                = azurerm_container_registry.main.id
  role_definition_name = "Reader"
  principal_id         = azurerm_user_assigned_identity.github_actions[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "github_app_deploy" {
  count = var.github_cd_enabled ? 1 : 0

  scope                = azurerm_linux_web_app.main.id
  role_definition_name = "Website Contributor"
  principal_id         = azurerm_user_assigned_identity.github_actions[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}
```

**Why?**

We follow the principle of least privilege by granting GitHub Actions permissions only to the Azure resources required for application deployment.

| **Azure role** | **Scope** | **Purpose** |
| --- | --- | --- |
| `AcrPush` | ACR | Push and pull container images |
| `Reader` | ACR | Read registry resource information |
| `Website Contributor` | App Service | Manage the target website deployment |

GitHub Actions does not receive direct access to PostgreSQL, Key Vault or Terraform state storage.

### Step 5.2.5 — Define Terraform output values

Create:

```text
infra/terraform/app-service/github-oidc-outputs.tf
```

Add:

```hcl
output "github_actions_client_id" {
  description = "Client ID used by GitHub Actions for OIDC authentication."
  value       = try(azurerm_user_assigned_identity.github_actions[0].client_id, null)
}

output "github_actions_principal_id" {
  description = "Principal ID of the GitHub Actions deployment identity."
  value       = try(azurerm_user_assigned_identity.github_actions[0].principal_id, null)
}

output "github_actions_identity_name" {
  description = "Name of the GitHub Actions deployment identity."
  value       = try(azurerm_user_assigned_identity.github_actions[0].name, null)
}
```

**Why?**

Terraform outputs allow us to retrieve the managed identity information after deployment.

We will use this information later when configuring GitHub Environment secrets and verifying Azure RBAC permissions.

### Step 5.2.6 — Enable GitHub Actions deployment for Adam DEV

Open:

```text
infra/terraform/app-service/adam-dev.tfvars
```

Add:

```hcl
github_cd_enabled = true
```

Keep:

```hcl
use_oidc = false
```

**Why?**

These two variables serve different purposes.

| **Variable** | **Purpose** |
| --- | --- |
| `github_cd_enabled` | Enables the creation of GitHub Actions deployment identity and federation resources. |
| `use_oidc` | Controls whether Terraform itself authenticates to Azure using OIDC. |

We are still running Terraform locally using Azure CLI authentication, so `use_oidc` remains `false`.

### Step 5.2.7 — Format and validate the Terraform configuration

Run:

```powershell
terraform fmt

terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

**Why?**

Formatting maintains consistent Terraform code, while validation checks that the configuration is syntactically valid and internally consistent.

### Step 5.2.8 — Generate the Terraform execution plan

Run:

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="adam-dev.tfvars" `
        -out="adam-dev-github-oidc.tfplan"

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

For a first-time OIDC setup, Terraform should create five additional resources:

| **Resource** | **Quantity** |
| --- | --- |
| User-assigned managed identity | 1 |
| Federated identity credential | 1 |
| RBAC role assignments | 3 |
| **Total** | **5** |

Review the execution plan and ensure no existing application infrastructure will be destroyed.

**Why?**

We must review all proposed infrastructure changes before applying them to Azure.

The existing PostgreSQL administrator password is supplied temporarily to Terraform without saving it in a configuration file.

### Step 5.2.9 — Apply the reviewed Terraform execution plan

Run:

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "adam-dev-github-oidc.tfplan"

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

**Why?**

Terraform provisions the managed identity, establishes the OIDC trust relationship and assigns the required deployment permissions.

### Step 5.2.10 — Verify the managed identity

Retrieve the Terraform outputs:

```powershell
$rg = terraform output -raw resource_group_name

$identityName = terraform output -raw github_actions_identity_name

$githubPrincipalId = terraform output -raw github_actions_principal_id
```

Verify the identity:

```powershell
az identity show `
    --name $identityName `
    --resource-group $rg `
    --query "{Name:name,ClientId:clientId,PrincipalId:principalId}" `
    --output table
```

**Why?**

We need to confirm that the dedicated GitHub Actions managed identity exists and that its identification information can be retrieved successfully.

### Step 5.2.11 — Verify the OIDC federated identity credential

Run:

```powershell
az identity federated-credential list `
    --identity-name $identityName `
    --resource-group $rg `
    --query "[].{Name:name,Issuer:issuer,Subject:subject,Audience:audiences[0]}" `
    --output table
```

Verify the following values:

| **Property** | **Expected value** |
| --- | --- |
| Name | `github-adam-dev` |
| Issuer | `https://token.actions.githubusercontent.com` |
| Audience | `api://AzureADTokenExchange` |

The subject must be:

```text
repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:adam-dev
```

Perform an exact subject comparison:

```powershell
$actualSubject = az identity federated-credential show `
    --name "github-adam-dev" `
    --identity-name $identityName `
    --resource-group $rg `
    --query subject `
    --output tsv

$expectedSubject = "repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:adam-dev"

$actualSubject -ceq $expectedSubject
```

Expected result:

```text
True
```

**Why?**

OIDC authentication requires the configured subject to match GitHub's actual subject, including the owner ID, repository ID and environment name.

The `-ceq` operator performs a case-sensitive comparison.

### Step 5.2.12 — Verify Azure RBAC permissions

Retrieve the Azure resource IDs:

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

We must confirm that GitHub Actions has the required deployment permissions before implementing the CI/CD workflow.

## Step 5.3 — Configure GitHub Environment secrets and variables

We now need to provide GitHub Actions with the information required to authenticate to Azure and identify the correct deployment resources.

Each team member will eventually configure these values inside their own GitHub Environment.

### Step 5.3.1 — Retrieve Azure identity information

Run the following in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service

$rg = terraform output -raw resource_group_name
$identityName = terraform output -raw github_actions_identity_name

$azureClientId = terraform output -raw github_actions_client_id
$azureTenantId = az identity show --resource-group $rg --name $identityName --query tenantId -o tsv
$azureSubscriptionId = (terraform output -raw app_service_id).Split('/')[2]

[PSCustomObject]@{
    AZURE_CLIENT_ID       = $azureClientId
    AZURE_TENANT_ID       = $azureTenantId
    AZURE_SUBSCRIPTION_ID = $azureSubscriptionId
} | Format-List
```

**Why?**

GitHub Actions needs three identifiers to authenticate to Azure through OpenID Connect (OIDC).

| **Identifier** | **Purpose** |
| --- | --- |
| `AZURE_CLIENT_ID` | Identifies the GitHub Actions managed identity. |
| `AZURE_TENANT_ID` | Identifies the Microsoft Entra directory. |
| `AZURE_SUBSCRIPTION_ID` | Identifies the target Azure subscription. |

OIDC allows GitHub Actions to authenticate using short-lived tokens instead of permanent Azure passwords or client secrets.

### Step 5.3.2 — Configure GitHub Environment Secrets

1. Open your SkillPulse SG GitHub repository.
2. Select **Settings**.
3. Select **Environments**.
4. Select **adam-dev**.
5. Under **Environment secrets**, click **Add secret**.

![Step 5.3.2 — Configure GitHub Environment Secrets — reference image (original page 179)](../images/app-service-migration/page-179-image-01.png)

Create the following three secrets individually, using the values retrieved in Step 5.3.1.

| **Name** | **Value** |
| --- | --- |
| `AZURE_CLIENT_ID` | Your managed identity client ID |
| `AZURE_TENANT_ID` | Your Azure tenant ID |
| `AZURE_SUBSCRIPTION_ID` | Your Azure subscription ID |

**Why use Environment secrets instead of Repository secrets?**

We want every team member to have an independent Azure deployment environment. Environment secrets allow us to maintain separate authentication configurations for each environment. Microsoft also recommends environment secrets for public GitHub repositories.

### Step 5.3.3 — Retrieve Azure deployment resource information

Run:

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

After GitHub Actions authenticates successfully, it still needs to know which Azure Container Registry and App Service it should deploy to.

Retrieving these values from Terraform avoids hardcoding Adam's resource names into the shared workflow.

### Step 5.3.4 — Configure GitHub Environment Variables

Remain inside:

**GitHub → Settings → Environments → adam-dev**

Under **Environment variables**, click **Add variable**.

Create the following five variables:

| **Variable name** | **Purpose** |
| --- | --- |
| `AZURE_RESOURCE_GROUP` | Target resource group |
| `ACR_NAME` | Container registry name |
| `ACR_LOGIN_SERVER` | Docker image registry address |
| `APP_SERVICE_NAME` | Target App Service |
| `APP_SERVICE_URL` | Website URL for health checks |

**Why use variables instead of secrets?**

These resource names and URLs are not sensitive credentials. We use environment variables to keep the GitHub Actions workflow reusable across different deployment environments.

**How our environment isolation will work**

![Step 5.3.4 — Configure GitHub Environment Variables — reference image (original page 182)](../images/app-service-migration/page-182-image-01.png)

Each environment will have its own deployment identity, configuration, database and application resources.

## Step 5.4 — Prepare Azure App Service for automated container deployment

Currently, Adam DEV is running the following container image:

```text
skillpulse:adam-dev-initial
```

However, every time GitHub Actions builds a new version of SkillPulse, we need App Service to run the updated container without requiring a Terraform apply for every code change.

### Step 5.4.1 — Establish a container image tagging strategy

We will use two types of Docker image tags.

| **Image tag** | **Purpose** |
| --- | --- |
| `skillpulse:active` | Current deployment image |
| `skillpulse:<git-commit-sha>` | Identifies a specific application build for traceability and rollback |

![Step 5.4.1 — Establish a container image tagging strategy — reference image (original page 183)](../images/app-service-migration/page-183-image-01.png)

**Why?**

We want to separate infrastructure management from application deployment.

- **Terraform:** Creates and manages Azure infrastructure.

- **GitHub Actions:** Builds, tests and deploys new application versions.

Azure App Service pulls its configured container image from the registry whenever it restarts. Therefore, GitHub Actions can update the `active` tag and restart App Service without modifying the Terraform image configuration.

### Step 5.4.2 — Start Docker Desktop

Open Docker Desktop and wait until the Docker Engine is running.

In PowerShell, run:

```powershell
docker version
```

Ensure that both the `Client` and `Server` sections are displayed.

**Why?**

We need Docker Desktop for this one-time operation to pull, tag and push our existing tested container image.

Once GitHub Actions is configured, these operations will be performed automatically by the GitHub-hosted runner.

### Step 5.4.3 — Retrieve the Azure Container Registry information

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service

$acr = terraform output -raw acr_name

$acrLoginServer = terraform output -raw acr_login_server

$acr
$acrLoginServer
```

Authenticate to ACR:

```powershell
az acr login --name $acr
```

Expected result:

```text
Login Succeeded
```

**Why?**

We retrieve the registry information from Terraform rather than hardcoding resource names, allowing other team members to follow the same instructions using their own Azure resources.

### Step 5.4.4 — Create the active image tag

Run:

```powershell
$sourceImage = "${acrLoginServer}/skillpulse:adam-dev-initial"

$activeImage = "${acrLoginServer}/skillpulse:active"

docker pull $sourceImage
```

Create the new tag:

```powershell
docker tag $sourceImage $activeImage
```

Push the image to ACR:

```powershell
docker push $activeImage
```

**Why?**

Our existing `adam-dev-initial` image has already been tested successfully.

Instead of rebuilding the application, we assign another tag to the same container image. This ensures that we are not introducing application code changes during this infrastructure transition.

### Step 5.4.5 — Verify the container image tags

Run:

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

Expected result:

```text
Result
----------------
active
adam-dev-initial
```

Verify that both tags reference the same image digest:

```powershell
$initialDigest = az acr repository show `
    --name $acr `
    --image "skillpulse:adam-dev-initial" `
    --query digest `
    --output tsv

$activeDigest = az acr repository show `
    --name $acr `
    --image "skillpulse:active" `
    --query digest `
    --output tsv

[PSCustomObject]@{
    InitialImage = $initialDigest
    ActiveImage  = $activeDigest
    SameImage    = ($initialDigest -eq $activeDigest)
} | Format-List
```

Expected result:

```text
SameImage : True
```

**Why?**

The image digest identifies the container image content. Verifying that both tags have the same digest confirms that we are using the existing tested image, not a newly built version.

### Step 5.4.6 — Update Terraform deployment configuration

Open:

```text
infra/terraform/app-service/adam-dev.tfvars
```

Find:

```hcl
app_image = "skillpulse:adam-dev-initial"
```

Replace it with:

```hcl
app_image = "skillpulse:active"
```

Leave all other settings unchanged.

**Why?**

Terraform will configure App Service to always reference `skillpulse:active`, while GitHub Actions will subsequently be responsible for updating the image behind that tag.

### Step 5.4.7 — Generate the Terraform execution plan

```powershell
terraform fmt
terraform validate
```

Generate the plan:

```powershell
$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="adam-dev.tfvars" `
        -out="adam-dev-active-image.tfplan"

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

**Why?**

We must review the planned infrastructure changes before applying them.

The expected changes are:

| **Resource** | **Expected action** |
| --- | --- |
| App Service | Update container image tag |
| App Service diagnostic settings | Possibly update in place |
| PostgreSQL | No change |
| Key Vault | No change |
| ACR | No change |
| Managed identities | No change |
| Virtual network | No change |

There should be **zero resources added and zero resources destroyed**.

### Step 5.4.8 — Apply the reviewed Terraform plan

Run the following in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0\infra\terraform\app-service

$securePassword = Read-Host "Enter Adam DEV PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "adam-dev-active-image.tfplan"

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
Apply complete! Resources: 0 added, 2 changed, 0 destroyed.
```

**Why?**

This applies the previously reviewed execution plan and updates the App Service image configuration.

We are not creating another container registry, database, Key Vault or App Service. All existing Azure resources and database records will be preserved by this infrastructure change, although the App Service may briefly restart.

### Step 5.4.9 — Verify the App Service configuration

Run:

```powershell
$rg = terraform output -raw resource_group_name

$app = terraform output -raw app_service_name

az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{Image:linuxFxVersion,ManagedIdentityPull:acrUseManagedIdentityCreds}" `
    --output table
```

The configured image should now end with:

```text
/skillpulse:active
```

`ManagedIdentityPull` should remain `True`.

**Why?**

We need to confirm that App Service references the new deployment tag and continues using its managed identity to authenticate to ACR.

### Step 5.4.10 — Perform an application health check

Allow App Service a moment to complete its restart, then run:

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

Open the website and verify that you can still log in using your existing application administrator account.

**Why?**

A successful infrastructure update does not necessarily mean the application is functioning correctly. We must also verify that the application starts, connects to PostgreSQL and supports user authentication.

## Step 5.5 — Implement GitHub Actions Continuous Deployment

In our existing `.github/workflows/ci.yml` on our migration branch.

It already contains the following Continuous Integration (CI) tests:

- Python compilation.
- SQLite regression tests.
- PostgreSQL integration tests.
- JavaScript syntax validation.
- Frontend unit tests.
- Docker Compose build and health test.

We will preserve all these existing tests and add a Continuous Deployment (CD) job to the same workflow.

![Step 5.5 — Implement GitHub Actions Continuous Deployment — reference image (original page 192)](../images/app-service-migration/page-192-image-01.png)

### Step 5.5.1 — Open the existing GitHub Actions workflow

Run in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

git branch --show-current

Get-Content .github/workflows/ci.yml
```

Ensure the current branch is:

```text
feature/adam/app-service-migration
```

Open the following file in your code editor:

```text
.github/workflows/ci.yml
```

**Why?**

We will extend our existing workflow instead of creating another independent workflow. This allows the deployment job to depend directly on the successful completion of the testing job.

### Step 5.5.2 — Add the Continuous Deployment job

Append the following code to the bottom of `ci.yml`.

Do not remove or replace any existing code. Ensure `deploy-adam-dev:` has the same indentation as the existing `test:` job.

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

    permissions:
      contents: read
      id-token: write

    env:
      AZURE_RESOURCE_GROUP: ${{ vars.AZURE_RESOURCE_GROUP }}
      ACR_NAME: ${{ vars.ACR_NAME }}
      ACR_LOGIN_SERVER: ${{ vars.ACR_LOGIN_SERVER }}
      APP_SERVICE_NAME: ${{ vars.APP_SERVICE_NAME }}
      APP_SERVICE_URL: ${{ vars.APP_SERVICE_URL }}

    steps:
      - name: Checkout source code
        uses: actions/checkout@v5
        with:
          persist-credentials: false

      - name: Build deployment image
        run: |
          docker build \
            --platform linux/amd64 \
            --label "org.opencontainers.image.revision=${GITHUB_SHA}" \
            -t "${ACR_LOGIN_SERVER}/skillpulse:${GITHUB_SHA}" \
            .

      - name: Authenticate to Azure using OIDC
        uses: azure/login@v2
        with:
          client-id: ${{ secrets.AZURE_CLIENT_ID }}
          tenant-id: ${{ secrets.AZURE_TENANT_ID }}
          subscription-id: ${{ secrets.AZURE_SUBSCRIPTION_ID }}

      - name: Verify target App Service configuration
        run: |
          configured_image=$(az webapp config show \
            --name "$APP_SERVICE_NAME" \
            --resource-group "$AZURE_RESOURCE_GROUP" \
            --query linuxFxVersion \
            --output tsv)

          expected_image="DOCKER|${ACR_LOGIN_SERVER}/skillpulse:active"

          if [ "$configured_image" != "$expected_image" ]; then
            echo "Unexpected App Service image configuration."
            exit 1
          fi

      - name: Authenticate to Azure Container Registry
        run: |
          az acr login \
            --name "$ACR_NAME" \
            --resource-group "$AZURE_RESOURCE_GROUP"

      - name: Push versioned container image
        run: |
          docker push "${ACR_LOGIN_SERVER}/skillpulse:${GITHUB_SHA}"

      - name: Promote current branch revision
        id: promote
        run: |
          latest_sha=$(git ls-remote origin "$GITHUB_REF" | cut -f1)

          if [ "$latest_sha" != "$GITHUB_SHA" ]; then
            echo "A newer commit exists. Skipping deployment."
            echo "promoted=false" >> "$GITHUB_OUTPUT"
            exit 0
          fi

          docker tag \
            "${ACR_LOGIN_SERVER}/skillpulse:${GITHUB_SHA}" \
            "${ACR_LOGIN_SERVER}/skillpulse:active"

          docker push "${ACR_LOGIN_SERVER}/skillpulse:active"

          echo "promoted=true" >> "$GITHUB_OUTPUT"

      - name: Restart Azure App Service
        if: steps.promote.outputs.promoted == 'true'
        run: |
          az webapp restart \
            --name "$APP_SERVICE_NAME" \
            --resource-group "$AZURE_RESOURCE_GROUP"

      - name: Verify deployed application health
        if: steps.promote.outputs.promoted == 'true'
        shell: bash
        run: |
          set -euo pipefail

          sleep 20

          for attempt in $(seq 1 24); do
            echo "Health check attempt: $attempt"

            if curl -fsS \
              --connect-timeout 10 \
              --max-time 20 \
              "${APP_SERVICE_URL}/api/health" \
              | python3 -c 'import json,sys; x=json.load(sys.stdin); assert x["status"]=="ok" and x["database"]=="postgresql"; print(x)'; then

              echo "Application health check passed."
              exit 0
            fi

            sleep 15
          done

          echo "Application health check failed."
          exit 1
```

Save the file.

### Step 5.5.3 — Understand the deployment configuration

| **Configuration** | **Why we need it** |
| --- | --- |
| `needs: test` | Prevents deployment when CI tests fail. |
| `if: github.event_name ...` | Allows deployment only from a push to Adam's designated branch, not pull request events. |
| `environment: adam-dev` | Selects Adam DEV's environment secrets and variables. |
| `id-token: write` | Allows GitHub Actions to request an OIDC authentication token. |
| `concurrency` | Prevents simultaneous deployments to Adam DEV. |
| `GITHUB_SHA` | Associates the container image with its Git commit. |
| Latest commit verification | Helps prevent outdated workflow runs from deploying older code. |
| App Service restart | Triggers App Service to pull the updated container image. |
| Health check | Verifies that the deployed application is responsive and reports PostgreSQL as its database. |

The OIDC permission and Azure Login configuration follow Microsoft's documented authentication method. GitHub's concurrency configuration serializes deployment jobs within the same concurrency group.

### Step 5.5.4 — Review the local changes

Run:

```powershell
git status --short --untracked-files=all

git --no-pager diff -- .github/workflows/ci.yml

git --no-pager diff --check
```

**Why?**

Before committing and pushing the changes, we must review the workflow and ensure that no unrelated files or sensitive configuration files will be included.

Remember that pushing this workflow to GitHub will trigger our first automated deployment.

### Step 5.5.5 — Finalize the workflow file

Open `.github/workflows/ci.yml` and ensure there is a newline after the last line:

```text
          exit 1
```

Alternatively, run:

```powershell
$workflowPath = (Resolve-Path .github/workflows/ci.yml).Path

[System.IO.File]::AppendAllText($workflowPath, "`n")
```

**Why?**

Ending source files with a newline maintains consistent file formatting across Windows and Linux development environments.

### Step 5.5.6 — Stage and review the changes

Run:

```powershell
git add -- `
    .github/workflows/ci.yml `
    infra/terraform/app-service/variables.tf `
    infra/terraform/app-service/github-oidc.tf `
    infra/terraform/app-service/github-oidc-outputs.tf
```

Review the staged changes:

```powershell
git --no-pager diff --cached --name-only

git --no-pager diff --cached --stat

git --no-pager diff --cached --check

git --no-pager diff --cached
```

Ensure that only the four intended files are staged, with no passwords or other sensitive values.

**Why?**

We explicitly stage individual files instead of using `git add .` to avoid accidentally committing local configuration files, Terraform state files or credentials.

### Step 5.5.7 — Commit the CI/CD configuration

Once the staged changes have been verified, run:

```powershell
git commit -m "Add OIDC-based CI/CD deployment for Adam DEV"
```

**Why?**

This commit records both the Azure deployment identity infrastructure and the GitHub Actions deployment workflow.

Other team members will eventually be able to reuse this infrastructure configuration for their independent environments.

### Step 5.5.8 — Push the changes to GitHub

```powershell
git push origin feature/adam/app-service-migration
```

**Why?**

This push will trigger our first automated CI/CD workflow.

Unlike our previous manual deployments, GitHub Actions will now handle the application deployment to Adam DEV automatically after the CI tests pass.

### Step 5.5.9 — Monitor the first CI/CD execution

Open the [SkillPulse SG GitHub Actions page](https://github.com/adamleongsg/skillpulse-sg/actions).

Select the latest **SkillPulse CI** workflow run.

The expected execution flow is:

![Step 5.5.9 — Monitor the first CI/CD execution — reference image (original page 200)](../images/app-service-migration/page-200-image-01.png)

**Why?**

This is our first end-to-end test of the automated deployment pipeline, including the OIDC authentication and Azure permissions.

You do not need to keep Docker Desktop running for this deployment because the GitHub-hosted runner will perform the Docker operations.

### Step 5.5.10 — Commit the updated OIDC configuration

Return to the project root:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

git branch --show-current

git status --short
```

Expected result:

```text
feature/adam/app-service-migration

 M infra/terraform/app-service/github-oidc.tf
```

Review the changes:

```powershell
git --no-pager diff -- infra/terraform/app-service/github-oidc.tf
```

Stage the updated file:

```powershell
git add infra/terraform/app-service/github-oidc.tf
```

Verify the staged changes:

```powershell
git --no-pager diff --cached --name-only

git --no-pager diff --cached --check

git --no-pager diff --cached
```

Commit the changes:

```powershell
git commit -m "Use immutable GitHub OIDC subject for Azure federation"
```

Push the commit to GitHub:

```powershell
git push origin feature/adam/app-service-migration
```

**Why?**

We need to synchronize the updated Terraform configuration with our GitHub repository. This ensures that the infrastructure configuration in source control matches the deployed Azure infrastructure.

Pushing the commit also automatically triggers a new CI/CD workflow.

Open the [SkillPulse SG GitHub Actions page](https://github.com/adamleongsg/skillpulse-sg/actions) and monitor the latest execution.

Both jobs should complete successfully:

- `test`
- `Deploy to Adam DEV`

## Step 5.6 — Verify the automated deployment to Adam DEV

Although GitHub Actions reports success, we should independently verify the deployment in Azure.

### Step 5.6.1 — Retrieve the deployment information

Run:

```powershell
cd D:\Projects\SkillPulse_SG_2.0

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

**Why?**

We retrieve the Git commit identifier and the Azure resource information so that we can verify the deployment against the correct version and environment.

### Step 5.6.2 — Verify the automatically generated container image

Run:

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

You should see three image tags:

| **Image tag** | **Purpose** |
| --- | --- |
| `adam-dev-initial` | Original manually deployed image |
| `active` | Current deployment image |
| Full Git commit SHA | Image generated by GitHub Actions |

**Why?**

The new Git commit SHA tag confirms that GitHub Actions successfully built and uploaded a container image without using Docker Desktop on your local computer.

### Step 5.6.3 — Verify the active deployment image

Run:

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
    SameImage    = ($versionDigest -eq $activeDigest)
} | Format-List
```

Expected result:

```text
SameImage : True
```

**Why?**

We need to verify that the `active` tag references the image associated with the latest Git commit.

This confirms that GitHub Actions successfully promoted the new application image in ACR.

### Step 5.6.4 — Verify Azure App Service

Run:

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,State:state,Enabled:enabled,HttpsOnly:httpsOnly}" `
    --output table
```

Expected result:

```text
State    Enabled    HttpsOnly
-------  ---------  ---------
Running  True       True
```

Verify the container configuration:

```powershell
az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{Image:linuxFxVersion,ManagedIdentityPull:acrUseManagedIdentityCreds}" `
    --output table
```

**Why?**

We must confirm that App Service remains running, uses HTTPS and continues to reference `skillpulse:active` with managed identity authentication.

### Step 5.6.5 — Perform the application health check

Run:

```powershell
Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

**Why?**

This confirms that the publicly hosted application is responding successfully and reports PostgreSQL as its database.

### Step 5.6.6 — Perform a manual functional test

Open your website:

[Adam DEV — SkillPulse SG](https://app-skillpulse-adam-dev-d5b4a7241873.azurewebsites.net)

Verify that:

- The website loads normally.
- You can log in with your existing administrator account.
- Existing database records remain available.
- The main application functions work normally.

**Why?**

Continuous deployment should update the application without unintentionally resetting its database or losing existing user records.

These checks verify image promotion and application availability. They do not independently attest the exact running container digest, which we can strengthen later if required.

---

[← Previous: Step 4 (continued)](step-04c-initialize-dev-application.md) | [Table of Contents](README.md) | [Next: Step 6 →](step-06-multi-environment-architecture.md)
