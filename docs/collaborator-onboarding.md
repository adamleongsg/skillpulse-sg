# SkillPulse SG — New Collaborator Onboarding

This guide shows team members how to set up their own isolated SkillPulse SG development environment, deploy and test the application using their own Azure resources, and submit their changes to the shared production branch. Follow Steps 1–9 in order.

## Table of Contents

- [Step 1 — Clone the Repository and Create Your Development Branch](#step-1--clone-the-repository-and-create-your-development-branch)
- [Step 2 — Connect to Your Own Azure Subscription](#step-2--connect-to-your-own-azure-subscription)
- [Step 3 — Configure Your Independent Terraform Backend and Deployment Variables](#step-3--configure-your-independent-terraform-backend-and-deployment-variables)
- [Step 4 — Deploy Your Azure Resources Using Terraform](#step-4--deploy-your-azure-resources-using-terraform)
- [Step 5 — Initialize the SkillPulse SG Application and Database](#step-5--initialize-the-skillpulse-sg-application-and-database)
- [Step 6 — Configure GitHub Environment and Automated Deployment](#step-6--configure-github-environment-and-automated-deployment)
- [Step 7 — Push Your Development Branch and Verify Automated CI/CD Deployment](#step-7--push-your-development-branch-and-verify-automated-cicd-deployment)
- [Step 8 — Develop and Test the Application](#step-8--develop-and-test-the-application)
- [Step 9 — Submit a Pull Request and Deploy to Production](#step-9--submit-a-pull-request-and-deploy-to-production)
- [Onboarding Complete](#onboarding-complete)
  
## Azure Architecture Diagram

![SkillPulse SG production infrastructure](images/onboarding/production-infrastructure.png)

Read more: [Cloud Architecture](CLOUD-ARCHITECTURE.md).

## Fully Isolated Multi-Environment DevOps Architecture

![Fully isolated multi-environment DevOps architecture](images/onboarding/multi-environment-devops.png)

Read more: [Multi-Environment DevOps](multi-environment-devops.md).

## Implementation Roadmap

![Implementation roadmap for new collaborators](images/onboarding/implementation-roadmap.png)

---

## Step 1 — Clone the Repository and Create Your Development Branch

**Objective:** Create a new local project directory, download the latest SkillPulse SG project from GitHub and create your own development branch without affecting the production environment.

### 1.1 — Create a new project directory

Open PowerShell and run:

```powershell
New-Item -ItemType Directory -Path "D:\Projects\skillpulse-sg-dev"
cd D:\Projects\skillpulse-sg-dev
```

Verify your current directory:

```powershell
Get-Location
```

Expected result:

```text
D:\Projects\skillpulse-sg-dev
```

**Why:** We create a dedicated project directory to keep our development files separate from other projects.

### 1.2 — Clone the GitHub repository

```powershell
git clone https://github.com/adamleongsg/skillpulse-sg.git .
```

**Why:** Cloning downloads the existing project, including the application source code, Docker configuration, Terraform configuration and GitHub Actions workflows.

The dot (`.`) tells Git to clone the repository directly into the current empty directory instead of creating another subdirectory.

### 1.3 — Open the project in VS Code

```powershell
code .
```

**Why:** VS Code provides a working environment where we can view, modify and test the project files.

Open a new PowerShell terminal inside VS Code for the remaining steps.

### 1.4 — Synchronize the main branch

```powershell
git switch main
git pull --ff-only origin main
```

**Why:** We want to create our development branch from the latest version of the shared project.

Verify the Git status:

```powershell
git status
```

Expected result:

```text
On branch main
Your branch is up to date with 'origin/main'.

nothing to commit, working tree clean
```

### 1.5 — Create your development branch

```powershell
git switch -c feature/adam/dev
```

Use your own assigned name in the command (for example, `feature/arun/dev` or `feature/hanita/dev`). If the branch already exists locally or on GitHub, switch to that branch instead of creating a new one.

**Why:** A separate development branch allows us to develop and test the application independently without affecting the production environment.

The existing GitHub Actions workflow uses the following branch-to-environment mapping:

| **Team member** | **GitHub branch** | **GitHub Environment** |
| --- | --- | --- |
| Adam | `feature/adam/dev` | `adam-dev` |
| Arun | `feature/arun/dev` | `arun-dev` |
| Hanita | `feature/hanita/dev` | `hanita-dev` |
| Production | `main` | `production` |

**Use the correct branch name** so that GitHub Actions can identify the intended deployment environment.

### 1.6 — Verify your development branch

```powershell
git branch --show-current
git status
```

Expected result:

```text
feature/adam/dev

On branch feature/adam/dev
nothing to commit, working tree clean
```

**Why:** We need to confirm that we are working in our development branch before making any changes.

Do not push the branch to GitHub yet. We will first prepare our Azure resources and configure our GitHub Environment.

## Step 2 — Connect to Your Own Azure Subscription

**Objective:** Connect to your personal Azure subscription so that Terraform can deploy your independent development resources.

### 2.1 — Verify Azure CLI installation

Run:

```powershell
az --version
```

**Why:** Azure CLI allows us to manage Azure resources from PowerShell and provides local authentication for Terraform.

### 2.2 — Sign in to Azure

```powershell
az login
```

Sign in using your own Azure account when the browser opens.

**Why:** We need to authenticate with Azure before creating any cloud resources.

### 2.3 — List available Azure subscriptions

```powershell
az account list --output table
```

**Why:** An Azure account may have multiple subscriptions. We need to identify the correct subscription for our development environment.

### 2.4 — Select your Azure subscription

For example, if you are using Azure for Students:

```powershell
az account set --subscription "Azure for Students"
```

Alternatively, specify your subscription ID.

**Why:** All subsequent Azure operations must target your intended subscription to avoid accidentally creating resources in another subscription.

### 2.5 — Verify subscription and tenant information

```powershell
az account show --query "{Name:name, SubscriptionId:id, TenantId:tenantId, State:state}" --output table
```

**Why:** We will need the Subscription ID and Tenant ID when configuring Terraform and GitHub OIDC authentication later.

### 2.6 — Verify Terraform installation

```powershell
terraform version
```

**Why:** We will reuse the existing Terraform configuration from the GitHub repository to deploy our Azure infrastructure.

### 2.7 — Verify Docker installation

```powershell
docker version
```

**Why:** Docker is required to build and test our application container locally, and may be needed for the initial deployment.

### 2.8 — Start Docker Desktop

Open **Docker Desktop** from the Windows Start menu and wait until the Docker Engine is running.

Then return to PowerShell and run:

```powershell
docker version
```

You should see both sections:

```text
Client:
...

Server:
...
```

Alternatively, verify using:

```powershell
docker info
```

**Why:** Your Docker client is installed correctly, but it cannot connect to the Docker Engine. The engine must be running before we can build or test Docker container images locally.

## Step 3 — Configure Your Independent Terraform Backend and Deployment Variables

**Objective:** Prepare your own Terraform backend and deployment settings using the existing shared Terraform configuration.

Complete all the following commands in the same PowerShell session.

### 3.1 — Define your developer name

```powershell
$developerName = Read-Host "Enter your developer name (adam, arun, hanita)"
$developerName = $developerName.Trim().ToLower()

if ($developerName -notin @("adam", "arun", "hanita")) {
    throw "Invalid developer name."
}
```

Select your assigned developer name:

| **Team member** | **Developer name** |
| --- | --- |
| Adam | `adam` |
| Arun | `arun` |
| Hanita | `hanita` |

**Why:** We will use this value to automatically generate all environment-specific resource names and configuration filenames.

You only need to enter your name once.

### 3.2 — Define your environment information

```powershell
$environmentName = "${developerName}-dev"
$location = "eastasia"

$subscriptionId = az account show --query id -o tsv
$tenantId = az account show --query tenantId -o tsv
$operatorObjectId = az ad signed-in-user show --query id -o tsv
```

Generate a unique suffix:

```powershell
$hash = [System.Security.Cryptography.SHA256]::Create()

$suffix = [BitConverter]::ToString(
    $hash.ComputeHash(
        [System.Text.Encoding]::UTF8.GetBytes(
            "${subscriptionId}:${environmentName}"
        )
    )
).Replace("-", "").ToLowerInvariant().Substring(0, 12)

$hash.Dispose()
```

Define your resource names and configuration filenames:

```powershell
$devBranch = "feature/$developerName/dev"
$appGroup = "rg-skillpulse-$environmentName"
$stateGroup = "rg-skillpulse-tfstate-$environmentName"
$stateStorage = "stsp${developerName}tf$suffix"

$backendFile = "$environmentName.tfbackend"
$varsFile = "$environmentName.tfvars"
```

Verify the generated information:

```powershell
[PSCustomObject]@{
    DeveloperName     = $developerName
    Environment       = $environmentName
    DevelopmentBranch = $devBranch
    ApplicationGroup  = $appGroup
    StateGroup        = $stateGroup
    StateStorage      = $stateStorage
    BackendFile       = $backendFile
    VariablesFile     = $varsFile
} | Format-List
```

**Why:** All team members can now use the same commands while Terraform targets their respective development environments.

For example:

| **Configuration** | **Adam** | **Arun** |
| --- | --- | --- |
| Environment | `adam-dev` | `arun-dev` |
| Application resource group | `rg-skillpulse-adam-dev` | `rg-skillpulse-arun-dev` |
| State resource group | `rg-skillpulse-tfstate-adam-dev` | `rg-skillpulse-tfstate-arun-dev` |
| Backend file | `adam-dev.tfbackend` | `arun-dev.tfbackend` |
| Variables file | `adam-dev.tfvars` | `arun-dev.tfvars` |

### 3.3 — Check Azure resource availability

```powershell
az group exists --name $appGroup

az group exists --name $stateGroup

az storage account check-name --name $stateStorage --output table
```

Expected results for a new deployment:

- Application resource group: `false`
- State resource group: `false`
- Storage Account name available: `true`

**Why:** We need to ensure that we are creating a new, independent environment instead of accidentally using existing resources.

If either resource group already exists or the Storage Account name is unavailable, stop and investigate before continuing.

### 3.4 — Navigate to the Terraform directory

```powershell
cd D:\Projects\skillpulse-sg-dev\infra\terraform\app-service

Get-ChildItem -Force
```

**Why:** The shared Terraform configuration is already available in this directory. We do not need to recreate the infrastructure code.

### 3.5 — Create the Terraform backend resource group

Verify the Azure Storage resource provider:

```powershell
az provider show --namespace Microsoft.Storage --query registrationState -o tsv
```

If it is not registered:

```powershell
az provider register --namespace Microsoft.Storage --wait
```

Create the resource group:

```powershell
az group create `
    --name $stateGroup `
    --location $location
```

**Why:** We store Terraform state in a separate resource group so that it remains independent of the application infrastructure.

### 3.6 — Create the Storage Account

```powershell
az storage account create `
    --name $stateStorage `
    --resource-group $stateGroup `
    --location $location `
    --sku Standard_LRS `
    --kind StorageV2 `
    --min-tls-version TLS1_2 `
    --https-only true `
    --allow-blob-public-access false `
    --allow-shared-key-access false `
    --public-network-access Enabled `
    --output none
```

**Why:** The Storage Account provides persistent storage for our Terraform state file. Each team member has their own Storage Account.

### 3.7 — Configure Storage Account access permissions

```powershell
$storageId = az storage account show `
    --name $stateStorage `
    --resource-group $stateGroup `
    --query id `
    -o tsv
```

Assign the required role:

```powershell
az role assignment create `
    --assignee-object-id $operatorObjectId `
    --assignee-principal-type User `
    --role "Storage Blob Data Contributor" `
    --scope $storageId `
    --output none
```

**Why:** Terraform needs permission to read, write and lock the state file using our Azure account.

### 3.8 — Create the Terraform state container

```powershell
az storage container create `
    --account-name $stateStorage `
    --name tfstate `
    --auth-mode login `
    --public-access off
```

Expected result:

```text
{
    "created": true
}
```

If you receive a permission error, wait a few minutes for the role assignment to take effect.

**Why:** The container stores the Terraform state file for our development environment.

### 3.9 — Enable Terraform state recovery protection

```powershell
az storage account blob-service-properties update `
    --account-name $stateStorage `
    --resource-group $stateGroup `
    --enable-versioning true `
    --enable-delete-retention true `
    --delete-retention-days 7 `
    --enable-container-delete-retention true `
    --container-delete-retention-days 7 `
    --output none
```

**Why:** Versioning and soft deletion allow us to recover Terraform state files if they are accidentally modified or deleted.

### 3.10 — Create your Terraform backend configuration

```powershell
@"
resource_group_name  = "$stateGroup"
storage_account_name = "$stateStorage"
container_name       = "tfstate"
key                  = "skillpulse.tfstate"

subscription_id = "$subscriptionId"
tenant_id       = "$tenantId"

use_azuread_auth = true
use_cli          = true
"@ | Set-Content -Path $backendFile -Encoding ascii
```

Verify the generated file:

```powershell
Get-Content $backendFile
```

**Why:** The backend configuration tells Terraform where to store and retrieve our environment's infrastructure state.

### 3.11 — Create your Terraform deployment variables

```powershell
@"
# Azure account
subscription_id = "$subscriptionId"
tenant_id       = "$tenantId"

# Environment
deployment_name = "$environmentName"
location        = "$location"
use_oidc        = false

# Network
vnet_cidr = "10.10.0.0/16"

# Container Registry
acr_sku = "Basic"

# PostgreSQL
postgres_sku                    = "B_Standard_B1ms"
postgres_zone                   = null
postgres_storage_mb             = 32768
postgres_storage_tier           = "P4"
postgres_auto_grow              = false
postgres_backup_retention_days  = 7
postgres_admin_password_version = 1

# Key Vault
key_vault_sku = "standard"

# App Service
app_service_sku    = "B1"
app_image          = "skillpulse:bootstrap"
app_enabled        = false
app_bootstrap_mode = false
app_public_url     = null

# Access permissions
bootstrap_operator_object_id = "$operatorObjectId"

# GitHub Actions
github_cd_enabled = true

# Monitoring
log_retention_days = 30
log_daily_quota_gb = 0.5
"@ | Set-Content -Path $varsFile -Encoding ascii
```

Verify:

```powershell
Get-Content $varsFile
```

**Why:** This file provides the environment-specific deployment settings required by our shared Terraform configuration.

We also enable `github_cd_enabled` so that Terraform creates the GitHub Actions deployment identity during the initial infrastructure deployment.

Do not include the PostgreSQL administrator password in this file.

### 3.12 — Verify Git exclusions

```powershell
git check-ignore -v $varsFile $backendFile
```

**Why:** Environment-specific configuration files must remain on your local computer and should not be committed to the shared GitHub repository.

The existing `.gitignore` already excludes these file types.

### 3.13 — Initialize Terraform

Verify that the remote state container is empty:

```powershell
az storage blob list `
    --account-name $stateStorage `
    --container-name tfstate `
    --auth-mode login `
    --query "[].name" `
    --output json
```

Expected result:

```text
[]
```

If an existing state file is found, stop and investigate.

Initialize Terraform:

```powershell
terraform init -backend-config="$backendFile"
```

Expected result:

```text
Terraform has been successfully initialized!
```

**Why:** Terraform connects to our independent Azure Storage backend and downloads the required Terraform providers.

### 3.14 — Validate the Terraform configuration

```powershell
terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

Verify the current branch and Git status:

```powershell
git branch --show-current
git status
```

**Why:** We need to confirm that Terraform is ready for deployment and that we have not accidentally modified the shared infrastructure code.

## Step 4 — Deploy Your Azure Resources Using Terraform

**Objective:** Deploy the complete SkillPulse SG development infrastructure into your own Azure subscription using the shared Terraform configuration.

### 4.1 — Verify Azure resource providers

```powershell
$providers = @(
    "Microsoft.Network",
    "Microsoft.ContainerRegistry",
    "Microsoft.DBforPostgreSQL",
    "Microsoft.KeyVault",
    "Microsoft.Web",
    "Microsoft.ManagedIdentity",
    "Microsoft.OperationalInsights",
    "Microsoft.Insights"
)

foreach ($provider in $providers) {
    $status = az provider show `
        --namespace $provider `
        --query registrationState `
        -o tsv

    Write-Host "$provider : $status"
}
```

All required providers should be `Registered`.

If a provider is not registered, run:

```powershell
foreach ($provider in $providers) {
    $status = az provider show `
        --namespace $provider `
        --query registrationState `
        -o tsv

    if ($status -ne "Registered") {
        az provider register --namespace $provider --wait
    }
}
```

**Why:** Azure resource providers must be registered before Terraform can deploy the corresponding Azure services. Our existing Terraform provider configuration disables automatic provider registration.

### 4.2 — Verify your deployment environment

```powershell
git branch --show-current
Get-Content $varsFile
Get-Content $backendFile
```

Confirm that the development branch, deployment variables, Azure subscription and Terraform backend all belong to your own environment.

**Why:** This is the final verification before creating application infrastructure. We must ensure that Terraform is not targeting another team member's environment or production.

### 4.3 — Generate the Terraform deployment plan

First, prepare a strong PostgreSQL administrator password and save it securely in your password manager. You will need it again during application initialization.

Run:

```powershell
$planFile = "$environmentName-initial.tfplan"

$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="$varsFile" `
        -out="$planFile" `
        -input=false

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

**Why:** Terraform Plan shows which Azure resources will be created, modified or deleted before we perform the actual deployment.

The PostgreSQL administrator password is supplied temporarily and is not stored in the Terraform variables, state or plan files through the existing ephemeral variable configuration.

### 4.4 — Review the deployment plan

```powershell
terraform show "$planFile"
```

The plan should include resources such as:

| **Azure resource** | **Purpose** |
| --- | --- |
| Resource Group | Organizes development resources |
| Virtual Network | Provides private network connectivity |
| Network Security Groups | Controls network traffic |
| App Service Plan | Provides application hosting capacity |
| App Service | Hosts SkillPulse SG |
| Container Registry | Stores Docker container images |
| PostgreSQL Flexible Server | Hosts the application database |
| Key Vault | Stores application secrets |
| Private Endpoint and DNS | Provides private resource connectivity |
| Managed Identities | Provides secure Azure authentication |
| Log Analytics | Collects application and infrastructure logs |
| Application Insights | Supports application monitoring |
| GitHub OIDC Federation | Enables secure GitHub Actions deployment |
| RBAC Role Assignments | Grants required access permissions |

At the end of the plan, you should see something similar to:

```text
Plan: XX to add, 0 to change, 0 to destroy.
```

**Why:** Since this is a new development environment, Terraform should only create new resources.

No resources should be modified or destroyed.

### 4.5 — Apply the Terraform deployment plan

Run:

```powershell
$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "$planFile"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform deployment failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Use the same PostgreSQL administrator password entered in Step 4.3.

**Why:** Terraform applies the reviewed deployment plan and creates all the required Azure resources automatically.

This process may take several minutes. The deployed Azure resources may incur charges.

### 4.6 — Verify the deployment result

Expected result:

```text
Apply complete! Resources: 41 added, 0 changed, 0 destroyed.
```

Display the Terraform outputs:

```powershell
terraform output
```

List the resources tracked by Terraform:

```powershell
terraform state list
```

**Why:** We need to confirm that all infrastructure resources have been successfully deployed and recorded in our independent Terraform state.

### 4.7 — Verify Azure resources

```powershell
az resource list `
    --resource-group $appGroup `
    --query "[].{Name:name, Type:type, Location:location}" `
    --output table
```

Alternatively, open the Azure Portal and navigate to:

**Resource groups → Your development resource group**

**Why:** We want to confirm that all Azure resources have been deployed into our own development resource group.

### 4.8 — Verify App Service status

Retrieve the App Service name from Terraform:

```powershell
$appName = terraform output -raw app_service_name
```

Verify its configuration:

```powershell
az webapp show `
    --name $appName `
    --resource-group $appGroup `
    --query "{Name:name, State:state, Enabled:enabled, HttpsOnly:httpsOnly}" `
    --output table
```

Expected configuration:

| **Property** | **Expected result** |
| --- | --- |
| Enabled | `False` |
| HTTPS Only | `True` |

**Why:** App Service remains disabled until we upload the initial Docker image and initialize PostgreSQL and Key Vault. This prevents the application from starting before its required services are ready.

## Step 5 — Initialize the SkillPulse SG Application and Database

**Objective:** Deploy the initial Docker image, initialize PostgreSQL and Key Vault, and start the SkillPulse SG website.

1. Build the SkillPulse Docker image
2. Push the image to your Azure Container Registry
3. Start App Service in initialization mode
4. Initialize PostgreSQL and Key Vault
5. Create the website administrator account
6. Start SkillPulse in normal application mode
7. Verify the development website

### 5.1 — Retrieve the Azure resource information

From the Terraform directory, run:

```powershell
$acr = terraform output -raw acr_name
$acrLoginServer = terraform output -raw acr_login_server
$appName = terraform output -raw app_service_name
$appUrl = terraform output -raw app_service_url

$imageTag = "$environmentName-initial"
$localImage = "skillpulse:$imageTag"
$remoteImage = "$acrLoginServer/skillpulse:$imageTag"
```

Verify:

```powershell
$localImage
$remoteImage
```

For Adam DEV, the local image will be:

```text
skillpulse:adam-dev-initial
```

**Why:** We retrieve resource names from Terraform outputs so that each team member automatically targets their own Azure resources.

### 5.2 — Build the SkillPulse Docker image

Navigate to the project root:

```powershell
cd D:\Projects\skillpulse-sg-dev
```

Build the image:

```powershell
docker build --platform linux/amd64 -t $localImage .
```

Verify the image:

```powershell
docker image ls skillpulse
```

Verify its architecture:

```powershell
docker image inspect $localImage `
    --format '{{.Os}}/{{.Architecture}}'
```

Expected result:

```text
linux/amd64
```

**Why:** Docker packages the SkillPulse application and its dependencies into a container image that Azure App Service can run.

### 5.3 — Push the Docker image to Azure Container Registry

Authenticate to your ACR:

```powershell
az acr login --name $acr
```

Expected result:

```text
Login Succeeded
```

Tag the image:

```powershell
docker tag $localImage $remoteImage
```

Push the image:

```powershell
docker push $remoteImage
```

Verify the image in ACR:

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

For Adam DEV, the expected image tag is:

```text
adam-dev-initial
```

**Why:** Azure App Service pulls the container image from Azure Container Registry, rather than directly from our local computer.

### 5.4 — Configure App Service initialization mode

Return to the Terraform directory:

```powershell
cd D:\Projects\skillpulse-sg-dev\infra\terraform\app-service
```

Update your local deployment variables:

```powershell
(Get-Content $varsFile) `
    -replace '^\s*app_image\s*=.*$', "app_image = `"$localImage`"" `
    -replace '^\s*app_enabled\s*=.*$', 'app_enabled = true' `
    -replace '^\s*app_bootstrap_mode\s*=.*$', 'app_bootstrap_mode = true' |
    Set-Content -Path $varsFile -Encoding ascii
```

Verify:

```powershell
Select-String -Path $varsFile `
    -Pattern "app_image|app_enabled|app_bootstrap_mode"
```

Expected result for Adam DEV:

```text
app_image          = "skillpulse:adam-dev-initial"
app_enabled        = true
app_bootstrap_mode = true
```

**Why:** Initialization mode temporarily starts a simple HTTP server inside the SkillPulse container instead of the actual application.

This allows us to access PostgreSQL and Key Vault through App Service's existing private network connection.

| **Configuration** | **Initialization mode** |
| --- | --- |
| Container image | SkillPulse initial image |
| App Service | Enabled |
| Public website access | Denied |
| Startup process | Temporary HTTP server |
| PostgreSQL and Key Vault | Remain private |

### 5.5 — Generate the Terraform deployment plan

```powershell
$planFile = "$environmentName-startup.tfplan"

$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="$varsFile" `
        -out="$planFile" `
        -input=false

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

Review the plan:

```powershell
terraform show "$planFile"
```

The plan should only propose changes required to start App Service in initialization mode. An App Service diagnostic setting update may also appear.

There should be no PostgreSQL modifications or resource deletions.

**Why:** We must review the changes before enabling App Service.

### 5.6 — Apply the Terraform deployment plan

```powershell
$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "$planFile"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform deployment failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

**Why:** Terraform enables App Service and configures it to start the uploaded Docker image using initialization mode.

### 5.7 — Verify App Service status

```powershell
az webapp show `
    --name $appName `
    --resource-group $appGroup `
    --query "{Name:name, State:state, Enabled:enabled, HttpsOnly:httpsOnly}" `
    --output table
```

Expected result:

| **Property** | **Value** |
| --- | --- |
| State | Running |
| Enabled | True |
| HttpsOnly | True |

Verify the container configuration:

```powershell
az webapp config show `
    --name $appName `
    --resource-group $appGroup `
    --query "{Image:linuxFxVersion, MainAccess:ipSecurityRestrictionsDefaultAction, ManagedIdentityPull:acrUseManagedIdentityCreds, HealthCheck:healthCheckPath}" `
    --output table
```

Confirm:

- The correct development Docker image is selected.
- Main website access is `Deny`.
- Managed identity authentication is enabled.
- Health check path is `/`.

**Why:** We need to ensure the container is configured correctly before initializing the private database.

### 5.8 — Open the App Service container terminal

Allow sufficient time for the container to start, then run:

```powershell
az webapp exec `
    --name $appName `
    --resource-group $appGroup `
    --shell /bin/sh
```

This opens an interactive shell inside the running App Service container.

Run:

```bash
python --version
pwd
```

Expected result:

```text
Python 3.12.x
/app
```

**Why:** The App Service container is already connected to our private Azure network. We can use it to initialize PostgreSQL and Key Vault without creating a separate administration VM.

### 5.9 — Verify private resource connectivity

Run the following commands inside the App Service container terminal.

Verify PostgreSQL connectivity:

```bash
python -c "import os,socket; h=os.environ['DB_HOST']; print('PostgreSQL IP:',socket.gethostbyname(h)); socket.create_connection((h,5432),timeout=10).close(); print('PostgreSQL connectivity: OK')"
```

Verify Key Vault connectivity:

```bash
python -c "import os,socket; from urllib.parse import urlparse; h=urlparse(os.environ['KEY_VAULT_URL']).hostname; print('Key Vault IP:',socket.gethostbyname(h)); socket.create_connection((h,443),timeout=10).close(); print('Key Vault connectivity: OK')"
```

Expected results:

```text
PostgreSQL connectivity: OK
Key Vault connectivity: OK
```

**Why:** We need to confirm that App Service can communicate with PostgreSQL and Key Vault through the private Azure network.

### 5.10 — Temporarily grant Key Vault write permission

Keep the App Service container terminal open.

Open a **second PowerShell terminal** in VS Code and run:

```powershell
cd D:\Projects\skillpulse-sg-dev\infra\terraform\app-service

$vaultId = terraform output -raw key_vault_id
$appPrincipalId = terraform output -raw app_service_principal_id
```

Temporarily assign the Key Vault Secrets Officer role:

```powershell
$bootstrapRoleId = az role assignment create `
    --assignee-object-id $appPrincipalId `
    --assignee-principal-type ServicePrincipal `
    --role "Key Vault Secrets Officer" `
    --scope $vaultId `
    --query id `
    --output tsv
```

Verify:

```powershell
$bootstrapRoleId
```

**Why:** App Service currently has permission to read Key Vault secrets but not create them. We temporarily grant write permission so that the generated PostgreSQL application password can be stored securely in Key Vault.

We will remove this additional permission immediately after initialization.

### 5.11 — Initialize PostgreSQL and Key Vault

**Return to the App Service container terminal.**

Run the following Python command:

```bash
python -c '
import getpass
import secrets
import psycopg
from psycopg import sql
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.core.exceptions import ResourceNotFoundError
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

if config.user != "skillpulse_app" or config.dbname != "skillpulse":
    raise SystemExit("Unexpected database configuration.")

app_password = secrets.token_urlsafe(32)

with ManagedIdentityCredential() as credential:
    with SecretClient(vault_url=config.vault_url, credential=credential) as client:

        try:
            client.get_secret(config.secret_name)
        except ResourceNotFoundError:
            pass
        else:
            raise SystemExit("Secret already exists. Initialization stopped.")

        with psycopg.connect(
            host=config.host,
            port=config.port,
            dbname=config.dbname,
            user="skillpulse_admin",
            password=getpass.getpass("Enter PostgreSQL admin password: "),
            sslmode="verify-full",
            sslrootcert=config.sslrootcert,
            connect_timeout=10
        ) as conn:

            if conn.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = %s)",
                (config.user,)
            ).fetchone()[0]:
                raise SystemExit("Application user already exists.")

            if conn.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = %s)",
                ("skillpulse",)
            ).fetchone()[0]:
                raise SystemExit("Application schema already exists.")

            verifier = conn.pgconn.encrypt_password(
                app_password.encode(),
                config.user.encode(),
                b"scram-sha-256"
            ).decode()

            conn.execute(
                sql.SQL(
                    "CREATE ROLE skillpulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}"
                ).format(sql.Literal(verifier))
            )

            conn.execute("GRANT CONNECT ON DATABASE skillpulse TO skillpulse_app")
            conn.execute("CREATE SCHEMA skillpulse")
            conn.execute("GRANT USAGE, CREATE ON SCHEMA skillpulse TO skillpulse_app")
            conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            conn.execute("ALTER ROLE skillpulse_app IN DATABASE skillpulse SET search_path TO skillpulse, pg_temp")

            client.set_secret(config.secret_name, app_password)

print("Application user created successfully.")
print("Application schema created successfully.")
print("Application password stored in Key Vault.")
'
```

Enter your PostgreSQL administrator password when prompted.

Expected result:

```text
Application user created successfully.
Application schema created successfully.
Application password stored in Key Vault.
```

**Why:** This command performs the one-time database initialization automatically.

| **Operation** | **Purpose** |
| --- | --- |
| Generate random password | Create a unique application database password |
| Create `skillpulse_app` | Give SkillPulse a dedicated database account |
| Create `skillpulse` schema | Provide a dedicated location for application tables |
| Grant schema permissions | Allow SkillPulse to create and manage its tables |
| Store `postgres-password` in Key Vault | Allow secure password retrieval through managed identity |

The generated application password is not displayed or saved in a local file.

### 5.12 — Remove temporary Key Vault write permission

Return to the second PowerShell terminal.

```powershell
az role assignment delete --ids $bootstrapRoleId
```

Verify the remaining permissions:

```powershell
az role assignment list `
    --scope $vaultId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output table
```

Expected result:

```text
Key Vault Secrets User
```

**Why:** During normal operation, SkillPulse only needs to read its database password. It does not need permission to modify or delete Key Vault secrets.

Remove this temporary role even if the initialization command fails. If initialization only partially completes, investigate before repeating Step 5.11.

### 5.13 — Verify application database authentication

Return to the App Service container terminal.

```bash
python -c '
import psycopg
from secrets_manager import AzureDatabaseConfig, connection_kwargs

config = AzureDatabaseConfig.from_environment()

with psycopg.connect(**connection_kwargs(config)) as conn:
    print("Connection:", conn.execute(
        "SELECT current_database(), current_user, current_schema()"
    ).fetchone())

    print("Schema creation permission:", conn.execute(
        "SELECT has_schema_privilege(current_user, %s, %s)",
        ("skillpulse", "CREATE")
    ).fetchone()[0])

print("Database authentication: OK")
'
```

Expected result:

```text
Connection: ('skillpulse', 'skillpulse_app', 'skillpulse')
Schema creation permission: True
Database authentication: OK
```

**Why:** This verifies that SkillPulse can retrieve its password from Key Vault and authenticate with PostgreSQL using its dedicated application account.

### 5.14 — Create your SkillPulse website administrator account

Inside the container terminal, run:

```bash
python app.py --create-admin admin@skillpulse.sg
```

Replace `admin@skillpulse.sg` with your own email address.

Enter a new website administrator password when prompted.

Expected result:

```text
Admin created.
```

**Why:** SkillPulse is using a newly created database. This command initializes the required application tables and creates the first website administrator account.

#### Understanding the three passwords

| **Password** | **Purpose** | **Storage** |
| --- | --- | --- |
| PostgreSQL administrator password | Database administration | Your password manager |
| PostgreSQL application password | SkillPulse database connection | Azure Key Vault |
| Website administrator password | SkillPulse website login | Hashed in PostgreSQL |

### 5.15 — Disable initialization mode

Exit the App Service container terminal:

```bash
exit
```

Return to the original PowerShell terminal where your environment variables were defined in Step 3.

Update your local Terraform deployment variables:

```powershell
(Get-Content $varsFile) `
    -replace '^\s*app_bootstrap_mode\s*=.*$', 'app_bootstrap_mode = false' |
    Set-Content -Path $varsFile -Encoding ascii
```

Verify:

```powershell
Select-String -Path $varsFile `
    -Pattern "app_image|app_enabled|app_bootstrap_mode"
```

Expected result for Adam DEV:

```text
app_image          = "skillpulse:adam-dev-initial"
app_enabled        = true
app_bootstrap_mode = false
```

**Why:** PostgreSQL and Key Vault are now ready. We no longer need the temporary HTTP server and can start the actual SkillPulse application.

| **Configuration** | **Initialization mode** | **Normal mode** |
| --- | --- | --- |
| Startup process | Temporary HTTP server | SkillPulse application |
| Public website access | Deny | Allow |
| Health check | `/` | `/api/health` |
| Docker image | Initial image | Same initial image |
| PostgreSQL | Private | Private |
| Key Vault | Private | Private |

### 5.16 — Generate the normal application deployment plan

```powershell
$planFile = "$environmentName-normal.tfplan"

$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="$varsFile" `
        -out="$planFile" `
        -input=false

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

Review the plan:

```powershell
terraform show "$planFile"
```

The expected changes are:

- Remove the temporary startup command.
- Change the health check to `/api/health`.
- Allow public website access.
- No changes to PostgreSQL or Key Vault.
- No resource creation or destruction.

An App Service diagnostic setting update may also appear.

**Why:** We need to confirm that Terraform will only make the intended changes before starting the application.

### 5.17 — Apply the Terraform deployment plan

```powershell
$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "$planFile"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform deployment failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

**Why:** Terraform switches App Service from initialization mode to normal application mode, allowing the SkillPulse website to start.

### 5.18 — Verify App Service configuration

```powershell
az webapp config show `
    --name $appName `
    --resource-group $appGroup `
    --query "{StartupCommand:appCommandLine, MainAccess:ipSecurityRestrictionsDefaultAction, HealthCheck:healthCheckPath, ManagedIdentityPull:acrUseManagedIdentityCreds}" `
    --output json
```

Expected configuration:

| **Property** | **Expected result** |
| --- | --- |
| StartupCommand | Empty or null |
| MainAccess | Allow |
| HealthCheck | `/api/health` |
| ManagedIdentityPull | True |

**Why:** This confirms that the initialization configuration has been removed and App Service is ready for normal operation.

### 5.19 — Verify application health

Retrieve your website URL:

```powershell
$appUrl = terraform output -raw app_service_url
```

Allow one or two minutes for the application to start.

Run:

```powershell
Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status    database
------    --------
ok        postgresql
```

Additional information, such as the application version, may also appear.

**Why:** This verifies that the actual SkillPulse application is running and communicating successfully with PostgreSQL.

### 5.20 — Open your development website

```powershell
Start-Process $appUrl
```

Log in using the website administrator account created in Step 5.14.

**Why:** We need to verify that the website is accessible and that application authentication works.

## Step 6 — Configure GitHub Environment and Automated Deployment

**Objective:** Connect your GitHub development branch to your own Azure resources using the existing CI/CD workflow.

### 6.1 — Prepare the active Docker image

Our existing CI/CD workflow requires App Service to use the image tag `skillpulse:active`.

Run in PowerShell:

```powershell
$activeImage = "$acrLoginServer/skillpulse:active"
az acr login --name $acr
docker pull $remoteImage
docker tag $remoteImage $activeImage
docker push $activeImage
```

Verify:

```powershell
az acr repository show-tags `
    --name $acr `
    --repository skillpulse `
    --output table
```

Expected result for Adam DEV:

```text
Result
----------------
active
adam-dev-initial
```

**Why:** GitHub Actions will update the `active` image whenever a new version of the application is deployed.

| **Image tag** | **Purpose** |
| --- | --- |
| `adam-dev-initial` | Original tested application image |
| `active` | Currently deployed application image |
| Git commit SHA | Identifies a specific application version |

This allows GitHub Actions to deploy application updates without running Terraform every time.

### 6.2 — Update the Terraform application image configuration

```powershell
(Get-Content $varsFile) `
    -replace '^\s*app_image\s*=.*$', 'app_image = "skillpulse:active"' |
    Set-Content -Path $varsFile -Encoding ascii
```

Verify:

```powershell
Select-String -Path $varsFile `
    -Pattern "app_image|app_enabled|app_bootstrap_mode"
```

Expected result:

```text
app_image          = "skillpulse:active"
app_enabled        = true
app_bootstrap_mode = false
```

**Why:** Terraform manages the App Service configuration, while GitHub Actions manages the application image behind the `active` tag.

### 6.3 — Apply the Updated Terraform Configuration

Navigate to the Terraform directory:

```powershell
cd D:\Projects\skillpulse-sg-dev\infra\terraform\app-service
```

Generate a new Terraform deployment plan:

```powershell
$planFile = "$environmentName-active-image.tfplan"

$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    if ($securePassword.Length -eq 0) {
        throw "PostgreSQL administrator password is required."
    }

    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -var-file="$varsFile" `
        -out="$planFile" `
        -input=false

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

Review the Terraform deployment plan:

```powershell
terraform show "$planFile"
```

The plan should show the App Service image changing from your initial image tag to:

```text
skillpulse:active
```

The expected changes are:

| **Resource** | **Expected action** |
| --- | --- |
| App Service | Update container image tag |
| App Service diagnostic settings | Possibly update in place |
| PostgreSQL | No change |
| Key Vault | No change |
| Container Registry | No change |
| Virtual Network | No change |

There should be no resource creation or destruction.

Apply the reviewed Terraform deployment plan:

```powershell
$securePassword = Read-Host "Enter PostgreSQL administrator password" -AsSecureString

try {
    if ($securePassword.Length -eq 0) {
        throw "PostgreSQL administrator password is required."
    }

    $env:TF_VAR_postgres_admin_password = `
        [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "$planFile"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform deployment failed."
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

The number of changed resources may vary.

**Why:** Updating the `.tfvars` file alone does not change the App Service configuration in Azure. Terraform must apply the updated configuration so App Service uses the `active` image tag required by the existing GitHub Actions workflow.

### 6.4 — Verify Application Configuration and Health

Retrieve the current App Service image configuration and compare it with the expected image:

```powershell
$configuredImage = az webapp config show `
    --name $appName `
    --resource-group $appGroup `
    --query linuxFxVersion `
    --output tsv

$expectedImage = "DOCKER|$acrLoginServer/skillpulse:active"

[PSCustomObject]@{
    ConfiguredImage = $configuredImage
    ExpectedImage   = $expectedImage
    Match           = ($configuredImage -ceq $expectedImage)
} | Format-List

if ($configuredImage -cne $expectedImage) {
    throw "Incorrect App Service image configuration. Complete Step 6.3 before proceeding."
}
```

Expected result for Adam DEV:

```text
ConfiguredImage : DOCKER|acrspadamdevd5b4a7241873.azurecr.io/skillpulse:active
ExpectedImage   : DOCKER|acrspadamdevd5b4a7241873.azurecr.io/skillpulse:active
Match           : True
```

**Why:** The existing GitHub Actions workflow requires App Service to use the `active` image tag. This verification ensures that our configuration meets the deployment requirement.

Allow App Service sufficient time to restart, then verify application health:

```powershell
Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status  version  database
------  -------  --------
ok      3.2      postgresql
```

**Why:** We need to confirm that SkillPulse remains operational and connected to PostgreSQL after switching to the `active` image.

### 6.5 — Verify the GitHub Actions deployment identity

Retrieve the identity information from Terraform:

```powershell
$identityName = terraform output -raw github_actions_identity_name

$githubClientId = terraform output -raw github_actions_client_id
```

Verify OIDC federation:

```powershell
az identity federated-credential list `
    --identity-name $identityName `
    --resource-group $appGroup `
    --query "[].{Name:name, Issuer:issuer, Subject:subject}" `
    --output table
```

For Adam DEV, the subject should end with:

```text
:environment:adam-dev
```

**Why:** Terraform has already created the Azure managed identity and OIDC federation. We only need to verify that GitHub can authenticate using the correct environment.

### 6.6 — Create your GitHub Environment

Open the shared GitHub repository:

[SkillPulse SG — GitHub Environments](https://github.com/adamleongsg/skillpulse-sg/settings/environments)

Navigate to:

**Settings → Environments → New environment**

Enter your assigned environment name.

| **Team member** | **GitHub Environment** |
| --- | --- |
| Adam | `adam-dev` |
| Arun | `arun-dev` |
| Hanita | `hanita-dev` |

Click **Configure environment**.

If the environment already exists, select it and update its configuration instead.

**Why:** Each GitHub Environment maintains its own Azure authentication information and deployment settings.

### 6.7 — Configure deployment branch restrictions

Inside your GitHub Environment, locate **Deployment branches and tags**.

1. Select **Selected branches and tags**.
2. Click **Add deployment branch or tag rule**.
3. Select **Branch**.
4. Enter your assigned development branch.

| **GitHub Environment** | **Allowed deployment branch** |
| --- | --- |
| `adam-dev` | `feature/adam/dev` |
| `arun-dev` | `feature/arun/dev` |
| `hanita-dev` | `feature/hanita/dev` |
| `production` | `main` |

**Why:** These restrictions prevent an incorrect branch from deploying to your environment.

### 6.8 — Retrieve the GitHub Environment secrets

Run in PowerShell:

```powershell
[PSCustomObject]@{
    AZURE_CLIENT_ID       = (terraform output -raw github_actions_client_id)
    AZURE_TENANT_ID       = (az account show --query tenantId -o tsv)
    AZURE_SUBSCRIPTION_ID = (az account show --query id -o tsv)
} | Format-List
```

Inside your GitHub Environment, locate **Environment secrets** and add the following three secrets:

| **Secret name** | **Value** |
| --- | --- |
| `AZURE_CLIENT_ID` | GitHub Actions managed identity client ID |
| `AZURE_TENANT_ID` | Azure tenant ID |
| `AZURE_SUBSCRIPTION_ID` | Azure subscription ID |

**Why:** GitHub Actions uses these identifiers to authenticate to Azure through OIDC. No permanent Azure client password is required.

### 6.9 — Retrieve the GitHub Environment variables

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

Inside your GitHub Environment, locate **Environment variables** and create these five variables:

| **Variable name** | **Purpose** |
| --- | --- |
| `AZURE_RESOURCE_GROUP` | Identifies your development resource group |
| `ACR_NAME` | Identifies your Container Registry |
| `ACR_LOGIN_SERVER` | Identifies the Docker image registry address |
| `APP_SERVICE_NAME` | Identifies your App Service |
| `APP_SERVICE_URL` | Used for application health checks |

**Why:** The shared GitHub Actions workflow uses these variables to identify your Azure deployment resources without hardcoding resource names.

### 6.10 — Verify the GitHub Environment configuration

**Once you have retrieved the Azure identifiers from Steps 6.8 and 6.9, send the results to the repository owner (in this case, Adam) so that they can configure the secrets and variables in your assigned GitHub Environment.**

Your GitHub Environment should contain:

![Github environment settings](images/onboarding/github-environment-settings.png)

**Why:** We must ensure that all required secrets, variables and deployment restrictions are configured before triggering GitHub Actions.

## Step 7 — Push Your Development Branch and Verify Automated CI/CD Deployment

**Objective:** Push your development branch to GitHub and verify that the existing CI/CD workflow automatically deploys SkillPulse SG to your own Azure environment.

Before proceeding, ensure Adam has completed your GitHub Environment configuration.

### 7.1 — Verify your current development branch

Navigate to the project root:

```powershell
cd D:\Projects\skillpulse-sg-dev
```

Run:

```powershell
git branch --show-current
git status
```

Expected result for Adam:

```text
feature/adam/dev

On branch feature/adam/dev
nothing to commit, working tree clean
```

**Why:** We need to confirm that we are pushing our development branch instead of the `main` branch.

### 7.2 — Push your development branch to GitHub

```powershell
git push -u origin $devBranch
```

**Why:** This creates your development branch on GitHub and triggers the existing GitHub Actions CI/CD workflow.

The `-u` option establishes the upstream tracking relationship. Future updates can simply be pushed using:

```powershell
git push
```

For a new development branch, no additional application changes or commits are required to trigger the first deployment.

## Step 8 — Develop and Test the Application

**Objective:** Make application improvements in your own development branch, automatically deploy them to your Azure environment and verify the changes before requesting a merge to `main`.

### 8.1 — Verify your development branch

```powershell
cd D:\Projects\skillpulse-sg-dev

git branch --show-current
git status
```

Expected branch for Adam:

```text
feature/adam/dev
```

**Why:** All development work should be performed in your own development branch rather than directly in `main`.

### 8.2 — Synchronize with the latest main branch

Ensure your working directory is clean, then run:

```powershell
git fetch origin

git merge origin/main
```

**Why:** Other team members may have already merged their changes into the shared project. Synchronizing with `main` ensures that we are developing against the latest application code.

If there are merge conflicts, resolve them before continuing.

### 8.3 — Make your application changes

Open the project in VS Code:

```powershell
code .
```

Make the changes required for your assigned development task.

For example:

- Improve the user interface.
- Develop a new application feature.
- Fix an application bug.
- Improve application security.
- Update application documentation.

**Why:** Each team member can work independently without affecting the production website.

### 8.4 — Review your changes

```powershell
git status

git diff
```

**Why:** We need to review the modified files before committing them to ensure that unrelated changes, credentials or environment-specific configuration files are not uploaded to GitHub.

### 8.5 — Commit your changes

Stage the files related to your development task.

For example, if you modified `static/app.js`:

```powershell
git add static/app.js
```

Review the staged changes:

```powershell
git diff --cached
```

Commit:

```powershell
git commit -m "Improve application user interface"
```

Use a commit message that describes your actual changes.

**Why:** Git commits record application changes and allow the team to track the development history.

### 8.6 — Push your changes to GitHub

```powershell
git push
```

**Why:** Every push to your assigned development branch triggers the existing GitHub Actions workflow.

![Development workflow](images/onboarding/development-workflow.png)

### 8.7 — Verify the automated deployment

Open [GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions) and verify that the latest workflow execution passes all required jobs.

Verify application health:

```powershell
Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status  version  database
------  -------  --------
ok      3.2      postgresql
```

**Why:** We must confirm that the new application version has successfully deployed to our development environment.

### 8.8 — Test your application changes

Open your development website:

```powershell
Start-Process $appUrl
```

Test the newly implemented features and confirm that the existing application functionality still works.

If any issues are found, make the necessary corrections, commit the changes and push again.

Repeat this process until the development task is completed successfully.

## Step 9 — Submit a Pull Request and Deploy to Production

**Objective:** Merge your tested application changes into the `main` branch through the team review process and trigger automatic production deployment.

### 9.1 — Verify your development branch

```powershell
cd D:\Projects\skillpulse-sg-dev

git branch --show-current
git status
```

Ensure that:

- You are working on your own development branch.
- All intended changes have been committed and pushed.
- The GitHub Actions development workflow has passed.
- Your development website has been tested successfully.

**Why:** Only successfully tested application changes should be submitted for production deployment.

### 9.2 — Compare your changes with the main branch

```powershell
git fetch origin
git diff --stat origin/main...HEAD
```

Review the detailed changes:

```powershell
git diff origin/main...HEAD
```

**Why:** This allows you to verify exactly which changes will be introduced into the `main` branch.

If you have only created an empty commit to test the CI/CD pipeline and have no actual application changes, there is no need to submit a pull request.

### 9.3 — Create a pull request

Open the shared GitHub repository:

[SkillPulse SG — Pull Requests](https://github.com/adamleongsg/skillpulse-sg/pulls)

Click **New pull request**.

Select:

| **Branch** | **Value for Adam** |
| --- | --- |
| Base | `main` |
| Compare | `feature/adam/dev` |

Enter a title and description explaining your completed development task.

Example:

**Title:** Improve SkillPulse user interface

**Description:**

- Improved application user interface.
- Tested changes in the independent development environment.
- Verified that the CI/CD workflow passed.
- Confirmed that existing application functionality works correctly.

Click **Create pull request**.

**Why:** A pull request allows other team members to review your changes before they are merged into the main branch.

### 9.4 — Request a team member's review

On the pull request page, locate the **Reviewers** section and select another team member to review your changes.

**Why:** Code review helps identify potential issues before releasing changes to production.

If the reviewer requests changes, update your development branch, test the application again and push your corrections. The pull request will update automatically.

### 9.5 — Verify pull request requirements

Before merging, confirm that:

- Required CI status checks have passed.
- Required reviewer approval has been obtained.
- All review conversations have been resolved.
- No merge conflicts remain.
- The development branch is up to date with `main`.

**Why:** These requirements protect the production application from untested or unreviewed changes.

Do not bypass the branch protection rules during normal development.

### 9.6 — Merge the pull request into main

Once all requirements are satisfied, the authorized team member can click **Merge pull request** and confirm the merge.

![Merge pull request](images/onboarding/merge-pull-request.png)

**Why:** Merging into `main` automatically triggers the production deployment workflow.

Do not delete your development branch after merging. It is a permanent deployment branch associated with your own GitHub Environment.

### 9.7 — Verify automatic production deployment

Open:

[GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions)

Select the latest workflow execution for the `main` branch.

Verify the following jobs:

| **Job** | **Expected result** |
| --- | --- |
| test | Passed |
| Determine deployment environment | `production` |
| Deploy to production | Passed |

**Why:** We need to confirm that GitHub Actions has successfully deployed the merged application version to the production Azure resources.

### 9.8 — Verify the production website

Open the production SkillPulse SG website and verify that:

- The website loads successfully.
- The newly deployed changes are available.
- Existing application functionality continues to work.
- No unexpected errors are encountered.

**Why:** A successful CI/CD workflow should result in a functioning production application.

### 9.9 — Synchronize your local development branch

Return to PowerShell:

```powershell
git switch main
git pull --ff-only origin main
git switch $devBranch
git merge main
git push
```

**Why:** Synchronizing your development branch with the latest `main` branch prepares your environment for the next development task. If new commits are pushed, GitHub Actions will deploy them to your own development environment.

---

## Onboarding Complete

Congratulations! You have successfully completed the SkillPulse SG onboarding process.

You have now:

- Created your own development branch.
- Deployed your own isolated Azure development environment using Terraform.
- Configured PostgreSQL, Key Vault and Azure App Service.
- Connected your GitHub development branch to your Azure resources through CI/CD.
- Developed, deployed and tested application changes independently.
- Submitted a pull request and successfully merged your reviewed changes into the production branch.
- Synchronized your development branch with the latest `main` branch.

Your development environment is now ready for ongoing development.

For future development tasks, you only need to repeat:

- [Step 8 — Develop and Test the Application](#step-8--develop-and-test-the-application)
- [Step 9 — Submit a Pull Request and Deploy to Production](#step-9--submit-a-pull-request-and-deploy-to-production)

There is no need to repeat Steps 1–7 unless you need to rebuild or reconfigure your development environment.

**You are now ready to contribute to SkillPulse SG independently without affecting other team members' development environments or the production application.**
