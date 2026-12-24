# Step 10 — Decommission the Original VM-Based Environment

[← Previous: Step 9](step-09-custom-domain-migration.md) | [Table of Contents](README.md)

> **Practice safely:** This chapter records the original migration. Use only your own disposable lab resources and verified backups. Do not stop, reroute, migrate or delete the current SkillPulse SG production or a teammate's resources. Substitute your own resource names, domains and account identifiers before running commands.

**In this chapter**

- [Step 10.1 — Inspect Legacy Azure Resources](#step-101--inspect-legacy-azure-resources)
- [Step 10.2 — Archive Legacy Terraform State and Configuration](#step-102--archive-legacy-terraform-state-and-configuration)
- [Step 10.3 — Verify Production Independence and Remaining Dependencies](#step-103--verify-production-independence-and-remaining-dependencies)
- [Step 10.4 — Delete the Legacy Resource Group](#step-104--delete-the-legacy-resource-group)
- [Step 10.5 — Verify Legacy Resource Removal](#step-105--verify-legacy-resource-removal)
- [Step 10.6 — Verify Azure Monitoring Configuration](#step-106--verify-azure-monitoring-configuration)
- [Step 10.6 — Verify Production Monitoring Configuration](#step-106--verify-production-monitoring-configuration)
- [Step 10.7 — Configure Production Cost Analysis](#step-107--configure-production-cost-analysis)
- [Step 10.8 — Configure Production Budget and Cost Alerts](#step-108--configure-production-budget-and-cost-alerts)

---

## Objective

Safely remove the obsolete VM-based environment without affecting production, Adam DEV, migrated data, or shared monitoring resources.

## Step 10.1 — Inspect Legacy Azure Resources

Before deleting the original resource group, identify all its resources and verify that none are required by the new environments.

### 10.1.1 — Confirm the active Azure subscription

Open PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production

az account show --output table
```

Confirm that the active subscription is **Azure for Students**.

### 10.1.2 — List all resource groups

```powershell
az group list `
    --query "[].{Name:name,Location:location}" `
    --output table
```

The following resource groups must be preserved:

| **Resource group** | **Purpose** |
| --- | --- |
| `rg-skillpulse-production` | Production environment |
| `rg-skillpulse-adam-dev` | Adam's isolated development environment |
| `rg-skillpulse-tfstate-production` | Production Terraform remote state |
| `rg-skillpulse-tfstate-adam-dev` | Adam DEV Terraform remote state |
| `rg-skillpulse-monitoring` | Existing monitoring resources |
| `NetworkWatcherRG` | Azure Network Watcher |

Only `rg-skillpulse-dev` is targeted for retirement, subject to the dependency checks.

### 10.1.3 — Inventory legacy Azure resources

```powershell
$legacyRg = "rg-skillpulse-dev"

az resource list `
    --resource-group $legacyRg `
    --query "[].{Name:name,Type:type,Location:location}" `
    --output table
```

This identifies the resources that would be affected by deleting the original resource group.

### 10.1.4 — Inspect existing monitoring resources

```powershell
az resource list `
    --resource-group "rg-skillpulse-monitoring" `
    --query "[].{Name:name,Type:type,Location:location}" `
    --output table
```

We will retain this monitoring resource group and check whether its configuration needs to be updated to reference the new production resources.

### 10.1.5 — Check resource protection locks

```powershell
az lock list `
    --resource-group $legacyRg `
    --output table
```

Azure resource locks may prevent accidental deletion of protected resources.

Do not remove any locks yet.

### 10.1.6 — Locate the legacy Terraform state

```powershell
$legacyTerraform = "D:\Projects\SkillPulse_SG_2.0\infra\terraform\foundation"

Get-ChildItem `
    -Path $legacyTerraform `
    -Force `
    -File `
    -Filter "terraform.tfstate*"
```

If the original state exists, list its tracked resources:

```powershell
terraform -chdir="$legacyTerraform" state list
```

Do not run `terraform destroy` or display the raw state file, which may contain sensitive information.

## Step 10.2 — Archive Legacy Terraform State and Configuration

### Objective

Preserve the original infrastructure configuration and Terraform state before decommissioning the VM-based environment.

Terraform state can contain sensitive information, including infrastructure credentials. Store the archive securely outside the Git repository.

### 10.2.1 — Create a secure archive directory

```powershell
$legacyTerraform = "D:\Projects\SkillPulse_SG_2.0\infra\terraform\foundation"

$backupArchive = "$HOME\SkillPulse_Backups\legacy-vm-2026-12-21"

$stateArchive = Join-Path $backupArchive "terraform-foundation"

New-Item -ItemType Directory `
    -Path $stateArchive `
    -ErrorAction Stop
```

Restrict access to your Windows account and the Windows SYSTEM account:

```powershell
$currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

icacls $stateArchive /inheritance:r /grant:r `
    "${currentUser}:(OI)(CI)F" `
    "*S-1-5-18:(OI)(CI)F"

if ($LASTEXITCODE -ne 0) {
    throw "Unable to secure the archive directory."
}
```

### 10.2.2 — Archive the legacy Terraform files

```powershell
$legacyFiles = Get-ChildItem `
    -Path $legacyTerraform `
    -Force `
    -File |
    Where-Object {
        $_.Name -like "*.tf" -or
        $_.Name -like "*.tfvars" -or
        $_.Name -in @(
            ".terraform.lock.hcl",
            ".gitignore",
            "terraform.tfstate",
            "terraform.tfstate.backup"
        )
    }

foreach ($file in $legacyFiles) {
    Copy-Item `
        -LiteralPath $file.FullName `
        -Destination $stateArchive `
        -ErrorAction Stop
}
```

This copies the configuration and state without modifying the original files.

### 10.2.3 — Verify archive integrity

```powershell
foreach ($file in $legacyFiles) {
    $sourceHash = (Get-FileHash `
        -Path $file.FullName `
        -Algorithm SHA256).Hash

    $archiveHash = (Get-FileHash `
        -Path (Join-Path $stateArchive $file.Name) `
        -Algorithm SHA256).Hash

    [PSCustomObject]@{
        File          = $file.Name
        IntegrityPass = ($sourceHash -eq $archiveHash)
    }
}
```

All files must return:

```text
IntegrityPass
-------------
True
```

### 10.2.4 — Verify the complete backup directory

```powershell
Get-ChildItem `
    -Path $backupArchive `
    -Recurse `
    -File |
    Select-Object FullName, Length
```

The backup directory should now contain:

**legacy-vm-2026-12-21**

skillpulse-final-20261221T115134Z.dump

skillpulse-precutover-20261221T114251Z.dump

**terraform-foundation**

terraform.tfstate

terraform.tfstate.backup

.terraform.lock.hcl

Terraform configuration files (*.tf)

Local variable files, if present

Keep this archive private, preferably on an encrypted local drive. Do not upload it to GitHub. The Terraform archive is a record of the former infrastructure; the PostgreSQL dump files are the actual application data backups.

## Step 10.3 — Verify Production Independence and Remaining Dependencies

### Objective

Confirm that production and Adam DEV are fully independent of the original VM-based environment before deleting it.

### 10.3.1 — Verify application resource dependencies

Run in PowerShell:

```powershell
$environments = @(
    @{
        Group = "rg-skillpulse-production"
        App   = "app-skillpulse-production-67eb19668882"
    },
    @{
        Group = "rg-skillpulse-adam-dev"
        App   = "app-skillpulse-adam-dev-d5b4a7241873"
    }
)

foreach ($environment in $environments) {
    Write-Host "`n=== $($environment.Group) ==="

    az webapp config appsettings list `
        --name $environment.App `
        --resource-group $environment.Group `
        --query "[?name=='DB_HOST' || name=='KEY_VAULT_URL' || name=='SKILLPULSE_PUBLIC_URL'].{Name:name,Value:value}" `
        --output table

    az webapp config show `
        --name $environment.App `
        --resource-group $environment.Group `
        --query "{Image:linuxFxVersion,ManagedIdentityPull:acrUseManagedIdentityCreds}" `
        --output table

    az webapp vnet-integration list `
        --name $environment.App `
        --resource-group $environment.Group `
        --output table
}
```

Expected dependencies:

| **Component** | **Production** | **Adam DEV** |
| --- | --- | --- |
| PostgreSQL | `pg-sp-production-*` | `pg-sp-adam-dev-*` |
| Key Vault | `kvspproducti*` | `kvspadamdev*` |
| Container Registry | `acrspproduction*` | `acrspadamdev*` |
| Virtual network | `vnet-skillpulse-production` | `vnet-skillpulse-adam-dev` |

Neither environment should reference legacy resources in `rg-skillpulse-dev`.

### 10.3.2 — Verify legacy private DNS dependencies

Check which virtual networks are linked to the legacy private DNS zones.

```powershell
$legacyRg = "rg-skillpulse-dev"

$legacyZones = @(
    "skillpulse.private.postgres.database.azure.com",
    "privatelink.vaultcore.azure.net"
)

foreach ($zone in $legacyZones) {
    Write-Host "`n=== $zone ==="

    az network private-dns link vnet list `
        --resource-group $legacyRg `
        --zone-name $zone `
        --query "[].{Name:name,VNet:virtualNetwork.id}" `
        --output table
}
```

Both zones should be linked only to `vnet-skillpulse-dev`.

### 10.3.3 — Verify legacy virtual network peering

```powershell
az network vnet peering list `
    --resource-group $legacyRg `
    --vnet-name "vnet-skillpulse-dev" `
    --output json
```

Expected output:

```text
[]
```

This confirms there are no remaining peerings from the legacy virtual network.

### 10.3.4 — Verify both active environments

```powershell
$productionUrl = "https://skillpulse.adamleong.sg"

$adamDevUrl = "https://app-skillpulse-adam-dev-d5b4a7241873.azurewebsites.net"

Write-Host "`n=== Production ==="
Invoke-RestMethod -Uri "$productionUrl/api/health"

Write-Host "`n=== Adam DEV ==="
Invoke-RestMethod -Uri "$adamDevUrl/api/health"
```

Both environments should return:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

### 10.3.5 — Final confirmation of data retention

Deleting the legacy resource group will also remove the original VM operating system disk. Confirm that you do not need any additional VM-local files, application logs or configuration files before deletion.

The database dumps and Terraform archive have already been preserved, but they are not a complete VM disk backup.

## Step 10.4 — Delete the Legacy Resource Group

### Objective

Permanently retire the original VM-based infrastructure and eliminate its ongoing resource costs.

We will use Azure CLI to delete the entire legacy resource group rather than modifying the original Terraform configuration to remove its destruction-protection settings.

### 10.4.1 — Confirm the deletion scope

![10.4.1 — Confirm the deletion scope — reference image (original page 373)](../images/app-service-migration/page-373-image-01.png)

All other resource groups will remain untouched.

**Important:** Resource group deletion is irreversible at the resource-group level. Confirm that you no longer require any unarchived files from the original VM.

### 10.4.2 — Verify the target resource group

```powershell
$subscriptionId = "<YOUR_LEGACY_SUBSCRIPTION_ID>"

az group show `
    --name "rg-skillpulse-dev" `
    --subscription $subscriptionId `
    --query "{Name:name,Location:location,State:properties.provisioningState}" `
    --output table
```

Expected output:

```text
Name                Location    State
------------------  ----------  ---------
rg-skillpulse-dev   eastasia    Succeeded
```

### 10.4.3 — Delete the original resource group

When you have confirmed that no additional VM-local files are required, execute:

```powershell
az group delete `
    --name "rg-skillpulse-dev" `
    --subscription $subscriptionId
```

Azure CLI will ask for confirmation. Review the target, then enter `y` to authorize deletion.

Wait for the operation to complete. It may take several minutes.

### 10.4.4 — Confirm the resource group has been removed

```powershell
az group exists `
    --name "rg-skillpulse-dev" `
    --subscription $subscriptionId
```

Expected output:

```text
false
```

**Terraform note:** Because we are deleting the legacy environment directly through Azure CLI, its original local Terraform state will become outdated. Retain the archived state for historical reference, but do not run `terraform apply` from the retired `foundation` configuration.

Do not purge the old Key Vault manually or delete any other resource groups.

## Step 10.5 — Verify Legacy Resource Removal

### 10.5.1 — Verify remaining resource groups

```powershell
az group list `
    --subscription $subscriptionId `
    --query "[].{Name:name,Location:location}" `
    --output table
```

Expected remaining resource groups:

| **Resource group** | **Expected status** |
| --- | --- |
| `NetworkWatcherRG` | Retained |
| `rg-skillpulse-monitoring` | Retained |
| `rg-skillpulse-tfstate-adam-dev` | Retained |
| `rg-skillpulse-adam-dev` | Retained |
| `rg-skillpulse-tfstate-production` | Retained |
| `rg-skillpulse-production` | Retained |
| `rg-skillpulse-dev` | Deleted |

### 10.5.2 — Verify the absence of legacy resources

```powershell
az resource list `
    --subscription $subscriptionId `
    --query "[?resourceGroup=='rg-skillpulse-dev'].{Name:name,Type:type}" `
    --output json
```

Expected output:

```text
[]
```

### 10.5.3 — Verify both active applications after decommissioning

```powershell
Write-Host "`n=== Production ==="

Invoke-RestMethod `
    -Uri "https://skillpulse.adamleong.sg/api/health"

Write-Host "`n=== Adam DEV ==="

Invoke-RestMethod `
    -Uri "https://app-skillpulse-adam-dev-d5b4a7241873.azurewebsites.net/api/health"
```

Expected result for both environments:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

This confirms that deleting the legacy infrastructure has not affected either active application's health.

**Note:** The deleted legacy Key Vault may remain in Azure's soft-delete retention system. This is normal and does not require manual purging.

**The VM-to-App-Service infrastructure migration is complete.**

## Step 10.6 — Verify Azure Monitoring Configuration

The original monitoring resource group contains an Azure Monitor workbook created for the former VM-based architecture. We will retain rg-skillpulse-monitoring and redesign its existing workbook for Production only, rather than creating another monitoring resource group.

**Revised monitoring architecture**

![Step 10.6 — Verify Azure Monitoring Configuration — reference image (original page 378)](../images/app-service-migration/page-378-image-01.png)

### 10.6.1 — Identify Production monitoring resources

Run in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production

$prodRg = "rg-skillpulse-production"
$monitoringRg = "rg-skillpulse-monitoring"

az resource list `
    --resource-group $prodRg `
    --query "[?type=='Microsoft.Insights/components' || type=='Microsoft.OperationalInsights/workspaces'].{Name:name,Type:type}" `
    --output table
```

Expected resources:

- `ai-skillpulse-production`
- `law-skillpulse-production-67eb19668882`

### 10.6.2 — Verify Production diagnostic settings

```powershell
$resources = az resource list `
    --resource-group $prodRg `
    --output json | ConvertFrom-Json

$targets = $resources | Where-Object {
    $_.type -in @(
        "Microsoft.Web/sites",
        "Microsoft.DBforPostgreSQL/flexibleServers",
        "Microsoft.KeyVault/vaults",
        "Microsoft.ContainerRegistry/registries"
    )
}

foreach ($resource in $targets) {
    Write-Host "`n=== $($resource.name) ==="

    az monitor diagnostic-settings list `
        --resource $resource.id `
        --output json
}
```

This checks the diagnostic settings currently assigned to each production resource.

## Step 10.6 — Verify Production Monitoring Configuration

### Objective

Verify the existing Azure monitoring infrastructure following the migration from the VM-based architecture to Azure App Service.

The centralized monitoring workbook will cover Production only. Adam DEV will retain its existing diagnostics for development troubleshooting.

All commands in this step are read-only and will not modify Azure resources.

### Step 10.6.1 — Identify Production monitoring resources

#### Purpose

Identify the existing Log Analytics Workspace and Application Insights resources in the Production environment.

#### Why this step is necessary

Before configuring a monitoring workbook, we need to confirm that the required monitoring resources already exist. Reusing these resources avoids unnecessary duplication and additional costs.

#### Implementation

Run in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production

$prodRg = "rg-skillpulse-production"
$monitoringRg = "rg-skillpulse-monitoring"

az resource list `
    --resource-group $prodRg `
    --query "[?type=='Microsoft.Insights/components' || type=='Microsoft.OperationalInsights/workspaces'].{Name:name,Type:type}" `
    --output table
```

#### Expected result

| **Name** | **Resource type** |
| --- | --- |
| `law-skillpulse-production-67eb19668882` | Log Analytics Workspace |
| `ai-skillpulse-production` | Application Insights |

Both resources should exist in `rg-skillpulse-production`.

### Step 10.6.2 — Verify Production diagnostic settings

#### Purpose

Identify which Production services have been configured to send diagnostic logs to the Production Log Analytics Workspace.

#### Why this step is necessary

The monitoring workbook relies on available metrics and logs to provide operational visibility.

Understanding the existing diagnostic configuration allows us to design the workbook around available data without unnecessarily enabling additional log categories or increasing Azure costs.

#### Implementation

```powershell
$resources = az resource list `
    --resource-group $prodRg `
    --output json | ConvertFrom-Json

$targets = $resources | Where-Object {
    $_.type -in @(
        "Microsoft.Web/sites",
        "Microsoft.DBforPostgreSQL/flexibleServers",
        "Microsoft.KeyVault/vaults",
        "Microsoft.ContainerRegistry/registries"
    )
}

foreach ($resource in $targets) {
    Write-Host "`n=== $($resource.name) ==="

    az monitor diagnostic-settings list `
        --resource $resource.id `
        --output json

    if ($LASTEXITCODE -ne 0) {
        throw "Diagnostic settings retrieval failed for $($resource.name)."
    }
}
```

#### Expected result

Based on our existing Terraform deployment:

| **Azure service** | **Enabled diagnostic logs** |
| --- | --- |
| App Service | `AppServicePlatformLogs`, `AppServiceConsoleLogs` |
| PostgreSQL Flexible Server | `PostgreSQLLogs` |
| Key Vault | `AuditEvent` |
| Container Registry | No diagnostic logs configured |

The configured diagnostic settings should reference:

```text
law-skillpulse-production-67eb19668882
```

**Note:** The disabled `AllMetrics` diagnostic setting does not mean that Azure platform metrics are unavailable. Azure automatically collects supported platform metrics, which can be used directly in Azure Monitor.

Microsoft Learn

No changes to the diagnostic settings are required at this stage.

### Step 10.6.3 — Create Production Monitoring Workbook

#### Purpose

Create a centralized Azure Monitor Workbook dedicated to monitoring the SkillPulse SG Production environment.

#### Why this step is necessary

Although individual Azure resources provide their own monitoring interfaces, reviewing each resource separately makes operational monitoring inefficient.

A centralized workbook provides a single interface for monitoring application performance, database utilization, security events and operational issues.

The workbook will monitor Production only, keeping the development environment separate and simplifying operational management.

#### Implementation

#### 1. Open Azure Monitor Workbooks

1. Sign in to the Azure Portal.
2. Search for **Monitor**.
3. Select **Workbooks** from the left navigation menu.
4. Click **New**.

Azure Workbooks supports combining metrics, log queries, text and interactive parameters within a single monitoring interface.

#### 2. Configure the workbook header

Add or edit the initial text component using the following Markdown:

```text
# SkillPulse SG — Production Monitoring

Centralized operational monitoring for the SkillPulse SG
Production environment.

**Environment:** Production

**Region:** East Asia

**Application:** https://skillpulse.adamleong.sg
```

Click **Done Editing** for the text component.

#### 3. Add the first monitoring chart

Click **Add → Add metric**.

Configure the following settings:

| **Setting** | **Value** |
| --- | --- |
| Resource type | App Service (`Microsoft.Web/sites`) |
| Resource | `app-skillpulse-production-67eb19668882` |
| Metric | Requests |
| Aggregation | Sum (Total) |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title, if available | Application Requests |

Click **Done Editing**.

This initial chart establishes the connection between the workbook and the Production App Service using Azure's native platform metrics.

#### 4. Save the workbook

Click the **Save** icon on the workbook toolbar.

Configure the following:

| **Setting** | **Value** |
| --- | --- |
| Title | SkillPulse SG — Production Monitoring |
| Subscription | Azure for Students |
| Resource group | `rg-skillpulse-monitoring` |
| Location | East Asia |
| Save content to Azure Storage, if offered | Disabled |

Click **Save**.

The workbook is stored separately from the application infrastructure, while retrieving monitoring data from the Production resources.

#### Expected result

The initial workbook should contain the following:

![Expected result — reference image (original page 386)](../images/app-service-migration/page-386-image-01.png)

The actual chart will display your Azure resource's recorded request metrics, not the illustrative values above.

#### Verification

Run in PowerShell:

```powershell
az resource list `
    --resource-group "rg-skillpulse-monitoring" `
    --resource-type "Microsoft.Insights/workbooks" `
    --query "[].{Name:name,Type:type,Location:location}" `
    --output table
```

A workbook resource with type `Microsoft.Insights/workbooks` and location `eastasia` should be returned. Its resource name may be a system-generated UUID rather than the workbook's display title.

### Step 10.6.4 — Configure App Service Performance Monitoring

#### Purpose

Configure the Production monitoring workbook to visualize application performance, HTTP errors and computing resource utilization.

#### Why this step is necessary

Monitoring application performance allows us to identify service degradation, application failures and infrastructure capacity limitations before they significantly affect users.

Azure App Service provides metrics at two different resource levels:

| **Resource** | **Monitoring responsibility** |
| --- | --- |
| App Service | Application requests, response time and HTTP errors |
| App Service Plan | Computing capacity, CPU utilization and memory utilization |

CPU and memory percentage should be monitored through the **App Service Plan**, while application request metrics should be monitored through the App Service itself.

#### Step 10.6.4.1 — Open the Production monitoring workbook

1. Open the Azure Portal.
2. Navigate to **Monitor → Workbooks**.
3. Open **SkillPulse SG — Production Monitoring**.
4. Click **Edit**.

##### Why this step is necessary

We will add all monitoring charts to the existing centralized workbook instead of creating separate dashboards for each resource.

#### Step 10.6.4.2 — Add an application performance section

Click **Add → Add text**.

Enter:

```text
## Application Performance

Monitor incoming application requests, response times
and HTTP server errors for the Production App Service.
```

Click **Done Editing**.

Move the existing Application Requests chart below this section heading if necessary.

##### Why this step is necessary

Grouping related monitoring indicators makes the workbook easier to understand and allows operators to quickly identify application-specific issues.

#### Step 10.6.4.3 — Configure application response time monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | App Service |
| Resource | `app-skillpulse-production-67eb19668882` |
| Metric | Response Time (`HttpResponseTime`) |
| Aggregation | Average |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | Application Response Time |

Click **Done Editing**.

##### Why this step is necessary

Response time measures how long the application takes to serve requests. Increasing response times may indicate inefficient application processing, database bottlenecks or insufficient computing capacity.

![Why this step is necessary — reference image (original page 389)](../images/app-service-migration/page-389-image-01.png)

#### Step 10.6.4.4 — Configure HTTP server error monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | App Service |
| Resource | `app-skillpulse-production-67eb19668882` |
| Metric | Http Server Errors |
| Aggregation | Sum (Total) |
| Time range | Last 24 hours |
| Visualization | Column or bar chart |
| Chart title | HTTP Server Errors (5xx) |

Click **Done Editing**.

##### Why this step is necessary

HTTP 5xx errors indicate unsuccessful requests caused by server-side failures. Monitoring these errors helps identify application crashes, database connectivity problems and other backend issues.

![Why this step is necessary — reference image (original page 390)](../images/app-service-migration/page-390-image-01.png)

#### Step 10.6.4.5 — Add an infrastructure utilization section

Click **Add → Add text**.

Enter:

```text
## App Service Plan Utilization

Monitor CPU and memory utilization of the computing
resources supporting the Production application.
```

Click **Done Editing**.

##### Why this step is necessary

Separating infrastructure utilization from application performance helps distinguish computing capacity limitations from application-level problems.

#### Step 10.6.4.6 — Configure CPU and memory utilization monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | App Service Plan (`Microsoft.Web/serverfarms`) |
| Resource | `asp-skillpulse-production` |
| First metric | CPU Percentage |
| First metric aggregation | Average |
| Second metric | Memory Percentage |
| Second metric aggregation | Average |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | CPU and Memory Utilization |

Click **Done Editing**.

Both metrics use percentages, so they can be displayed together on the same chart.

##### Why this step is necessary

CPU and memory utilization help determine whether the existing Basic B1 App Service Plan has sufficient capacity to support the Production workload.

Monitoring these indicators also supports future scaling and cost optimization decisions.

![Why this step is necessary — reference image (original page 391)](../images/app-service-migration/page-391-image-01.png)

#### Step 10.6.4.7 — Save and verify the workbook

Click **Save**, then click **Done Editing** to return to viewing mode.

##### Why this step is necessary

Saving and reviewing the workbook confirms that the monitoring configuration is retained and that the charts retrieve data from the correct Production resources.

We are using native Azure platform metrics, so no additional diagnostic settings or monitoring resources are required for these charts.

### Step 10.6.5 — Configure PostgreSQL Database Monitoring

#### Purpose

Configure centralized monitoring for the Production Azure Database for PostgreSQL Flexible Server.

#### Why this step is necessary

PostgreSQL stores the persistent application data for SkillPulse SG. Database performance and availability directly affect the application's functionality.

Monitoring database resource utilization and connection activity helps identify performance bottlenecks, storage limitations and database connectivity issues.

The Production database currently uses the Burstable B1ms compute tier with 32 GB of provisioned storage. Therefore, monitoring CPU credits and storage utilization is particularly important.

#### Step 10.6.5.1 — Add a database monitoring section

Open **SkillPulse SG — Production Monitoring** and click **Edit**.

Click **Add → Add text**.

Enter:

```text
## PostgreSQL Database Monitoring

Monitor database resource utilization, available CPU credits,
storage capacity and database connection activity.
```

Click **Done Editing**.

##### Why this step is necessary

This section separates database monitoring from application monitoring, making it easier to identify whether performance problems originate from the application or database layer.

#### Step 10.6.5.2 — Configure database CPU and memory monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Azure Database for PostgreSQL flexible server |
| Resource | `pg-sp-production-67eb19668882` |
| First metric | CPU percent |
| First metric aggregation | Average |
| Second metric | Memory percent |
| Second metric aggregation | Average |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | PostgreSQL CPU and Memory Utilization |

Click **Done Editing**.

##### Why this step is necessary

CPU and memory metrics help determine whether the existing database compute capacity is sufficient to process the application's workload.

![Why this step is necessary — reference image (original page 394)](../images/app-service-migration/page-394-image-01.png)

#### Step 10.6.5.3 — Configure database storage monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Azure Database for PostgreSQL flexible server |
| Resource | `pg-sp-production-67eb19668882` |
| Metric | Storage percent |
| Aggregation | Maximum |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | PostgreSQL Storage Utilization |

Click **Done Editing**.

##### Why this step is necessary

The Production database has storage auto-grow disabled to maintain predictable infrastructure costs.

Monitoring storage utilization allows us to identify approaching capacity limitations before they affect database write operations.

![Why this step is necessary — reference image (original page 395)](../images/app-service-migration/page-395-image-01.png)

#### Step 10.6.5.4 — Configure CPU credit monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Azure Database for PostgreSQL flexible server |
| Resource | `pg-sp-production-67eb19668882` |
| Metric | CPU Credits Remaining |
| Aggregation | Minimum |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | PostgreSQL CPU Credits Remaining |

Click **Done Editing**.

##### Why this step is necessary

The Burstable B1ms compute tier uses CPU credits to support workloads that temporarily exceed its baseline CPU performance.

When available CPU credits are depleted, database performance may become constrained to its baseline capacity.

This metric helps us determine whether the current Burstable configuration remains suitable for the application's workload.

![Why this step is necessary — reference image (original page 396)](../images/app-service-migration/page-396-image-01.png)

#### Step 10.6.5.5 — Configure active connection monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Azure Database for PostgreSQL flexible server |
| Resource | `pg-sp-production-67eb19668882` |
| Metric | Active Connections |
| Aggregation | Maximum |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | PostgreSQL Active Connections |

Click **Done Editing**.

##### Why this step is necessary

Monitoring the number of active database connections helps identify excessive connection usage, inefficient connection management and potential connection capacity limitations.

![Why this step is necessary — reference image (original page 397)](../images/app-service-migration/page-397-image-01.png)

#### Step 10.6.5.6 — Configure failed connection monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Azure Database for PostgreSQL flexible server |
| Resource | `pg-sp-production-67eb19668882` |
| Metric | Failed Connections |
| Aggregation | Sum (Total) |
| Time range | Last 24 hours |
| Visualization | Bar chart |
| Chart title | PostgreSQL Failed Connections |

Click **Done Editing**.

##### Why this step is necessary

Failed connections can indicate authentication problems, database accessibility issues or connection resource limitations.

Monitoring this metric provides an additional way to detect database connectivity problems.

![Why this step is necessary — reference image (original page 398)](../images/app-service-migration/page-398-image-01.png)

#### Step 10.6.5.7 — Save and verify database monitoring

Click **Save**, then **Done Editing** to return to viewing mode.

The PostgreSQL section should now contain five charts.

| **Chart** | **Monitoring objective** |
| --- | --- |
| PostgreSQL CPU and Memory Utilization | Compute capacity |
| PostgreSQL Storage Utilization | Storage capacity |
| PostgreSQL CPU Credits Remaining | Burstable compute performance |
| PostgreSQL Active Connections | Connection utilization |
| PostgreSQL Failed Connections | Connection failures |

All selected metrics are supported native PostgreSQL Flexible Server platform metrics.

### Step 10.6.6 — Configure Key Vault Security Monitoring

#### Purpose

Configure monitoring for the Production Azure Key Vault using native Azure metrics and the existing audit logs.

#### Why this step is necessary

Azure Key Vault securely stores sensitive application credentials, including the PostgreSQL application user's password.

Monitoring Key Vault operations helps identify failed secret access attempts, unexpected credential management activities and service performance issues that could affect application availability or security.

#### Step 10.6.6.1 — Add a Key Vault monitoring section

Open **SkillPulse SG — Production Monitoring** and click **Edit**.

Click **Add → Add text**.

Enter:

```text
## Key Vault Security Monitoring

Monitor secret access activity, API performance,
service availability and security audit events.
```

Click **Done Editing**.

##### Why this step is necessary

A dedicated security monitoring section separates sensitive credential management activities from general infrastructure and database performance monitoring.

#### Step 10.6.6.2 — Configure Key Vault request monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Key Vault |
| Resource | `kvspproducti67eb19668882` |
| Metric | Total Service Api Hits |
| Aggregation | Count |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | Key Vault API Requests |

Click **Done Editing**.

##### Why this step is necessary

Monitoring API requests establishes a baseline for Key Vault activity. Unexpected increases in requests may indicate excessive secret retrieval, application configuration problems or unusual access patterns.

![Why this step is necessary — reference image (original page 400)](../images/app-service-migration/page-400-image-01.png)

#### Step 10.6.6.3 — Configure Key Vault availability monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Key Vault |
| Resource | `kvspproducti67eb19668882` |
| Metric | Overall Vault Availability |
| Aggregation | Average |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | Key Vault Availability |

Click **Done Editing**.

##### Why this step is necessary

The application depends on Key Vault to securely retrieve database credentials. Monitoring vault request availability helps identify service issues that could affect application initialization or credential retrieval.

![Why this step is necessary — reference image (original page 401)](../images/app-service-migration/page-401-image-01.png)

#### Step 10.6.6.4 — Configure Key Vault API latency monitoring

Click **Add → Add metric**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Resource type | Key Vault |
| Resource | `kvspproducti67eb19668882` |
| Metric | Overall Service Api Latency |
| Aggregation | Average |
| Time range | Last 24 hours |
| Visualization | Line chart |
| Chart title | Key Vault API Latency |

Click **Done Editing**.

##### Why this step is necessary

API latency measures how long Key Vault takes to process requests. Increased latency may affect application startup and other operations that depend on retrieving secrets.

These three metrics are supported by Azure Key Vault without requiring additional diagnostic configuration.

![Why this step is necessary — reference image (original page 402)](../images/app-service-migration/page-402-image-01.png)

#### Step 10.6.6.5 — Configure security audit log monitoring

Click **Add → Add query**.

Configure the query settings:

| **Setting** | **Value** |
| --- | --- |
| Data source | Logs |
| Resource type | Log Analytics |
| Resource | `law-skillpulse-production-67eb19668882` |
| Time range | Last 24 hours |
| Visualization | Grid |
| Chart title | Key Vault Audit Events |

Enter the following Kusto Query Language (KQL):

```text
AzureDiagnostics
| where TimeGenerated >= ago(24h)
| where ResourceProvider =~ "MICROSOFT.KEYVAULT"
| where Category == "AuditEvent"
| where Resource =~ "kvspproducti67eb19668882"
| summarize EventCount = count()
    by OperationName, ResultType
| order by EventCount desc
```

Click **Run Query** and then **Done Editing**.

##### Why this step is necessary

Platform metrics provide numerical monitoring information, while audit logs provide additional context about individual security-related operations.

This query summarizes the types of operations performed against Key Vault and their results, allowing operators to identify activities such as:

- Secret retrieval.
- Secret creation or modification.

- Secret deletion.
- Unsuccessful access attempts.

Key Vault audit information is already being collected by our existing `AuditEvent` diagnostic setting and stored in the `AzureDiagnostics` table.

The query displays operation names and results without exposing secret values.

![Why this step is necessary — reference image (original page 404)](../images/app-service-migration/page-404-image-01.png)

#### Step 10.6.6.6 — Save and verify Key Vault monitoring

Click **Save**, then **Done Editing**.

##### Expected monitoring components

| **Monitoring component** | **Data source** |
| --- | --- |
| Key Vault API Requests | Azure Monitor Metrics |
| Key Vault Availability | Azure Monitor Metrics |
| Key Vault API Latency | Azure Monitor Metrics |
| Key Vault Audit Events | Log Analytics Workspace |

Key Vault may have low or infrequent activity. An empty chart or query result during a quiet period is not necessarily an error, but it also does not independently confirm that monitoring is functioning.

## Step 10.7 — Configure Production Cost Analysis

### Objective

Configure a dedicated Azure Cost Analysis view to monitor the operating costs of the SkillPulse SG Production environment.

### Why this step is necessary

Effective cloud infrastructure management requires both operational monitoring and cost visibility.

Azure Cost Analysis allows us to track resource expenditure, identify major cost contributors and evaluate the financial sustainability of the Production architecture.

The cost analysis scope will be limited to `rg-skillpulse-production`, ensuring that development and legacy infrastructure costs are excluded.

### Step 10.7.1 — Access Production Cost Analysis

#### Implementation

1. Sign in to the Azure Portal.
2. Navigate to **Resource groups**.
3. Select `rg-skillpulse-production`.
4. Under **Cost Management**, select **Cost analysis**.

#### Why this step is necessary

Opening Cost Analysis directly from the Production resource group ensures that the reported expenditure is restricted to resources associated with the Production application infrastructure.

### Step 10.7.2 — Configure the main cost analysis chart

#### Implementation

Configure the Cost Analysis view using the following settings:

| **Setting** | **Configuration** |
| --- | --- |
| Scope | `rg-skillpulse-production` |
| View | Accumulated Costs |
| Date range | This month |
| Cost type | Actual cost |
| Currency | USD |
| Group by | Service name |
| Granularity | Daily |
| Chart type | Column (stacked) |
| Filters | None |
| Budget | None |

#### Why this step is necessary

The daily stacked column chart allows us to monitor daily operating expenses and compare the costs contributed by individual Azure services.

| **Configuration** | **Purpose** |
| --- | --- |
| This month | Review expenditure within the current month |
| Actual cost | Display recorded Azure charges |
| Service name | Identify the Azure services contributing to expenditure |
| Daily granularity | Identify daily spending patterns and unexpected cost increases |
| Stacked column chart | Visualize the contribution of each service to total daily expenditure |

### Step 10.7.3 — Configure cost breakdown charts

#### Implementation

Configure the three breakdown charts below the main cost analysis chart as follows:

| **Chart position** | **Group by** |
| --- | --- |
| Left | Service name |
| Middle | Service Family |
| Right | Meter |

#### Why this step is necessary

Different cost breakdowns provide different levels of visibility into Production resource expenditure.

| **Breakdown** | **Purpose** |
| --- | --- |
| Service name | Identify costs associated with individual Azure services, such as App Service, Container Registry and Virtual Network |
| Service Family | Categorize expenses into computing, networking, containers, security and databases |
| Meter | Identify specific billable components, such as the B1 App Service Plan, Standard Private Endpoint and Basic Registry Unit |

Together, these charts provide sufficient cost visibility without requiring additional reporting tools.

### Step 10.7.4 — Save the customized cost analysis view

#### Implementation

1. Click **Save as** in the top toolbar.
2. Enter the following view name:

```text
SkillPulse SG - Production Cost Analysis
```

3. Retain the Production resource group scope.
4. Select **Private** visibility if the option is available.
5. Click **Save**.

#### Why this step is necessary

Saving the customized view preserves the selected scope, date range, grouping and visualization settings.

This allows future Production cost reviews to be performed without repeatedly configuring Cost Analysis.

## Step 10.8 — Configure Production Budget and Cost Alerts

### Objective

Establish a monthly Production spending target and configure email notifications to alert administrators when Azure expenditure approaches the budget.

### Step 10.8.1 — Create the Production budget

#### Implementation

1. Open the Azure Portal.
2. Navigate to **Resource groups → rg-skillpulse-production**.
3. Under **Cost Management**, select **Budgets**.
4. Click **Add**.

Configure:

| **Setting** | **Value** |
| --- | --- |
| Scope | `rg-skillpulse-production` |
| Budget name | `budget-skillpulse-production` |
| Reset period | Monthly |
| Creation month | December 2026 |
| Expiration date | 31 March 2027, or your preferred project end date |
| Budget amount | **USD 25** |
| Additional filters | None |

#### Why this step is necessary

The monthly budget establishes a spending target for Production infrastructure.

I recommend starting with USD 25 as a **provisional budget threshold**, not an estimated monthly bill. We can adjust it after obtaining sufficient actual usage data.

Budget creation does not itself consume that amount of Azure credit.

### Step 10.8.2 — Configure budget alert thresholds

Click **Next: Set alerts**.

Configure these three actual-cost alert conditions:

![Step 10.8.2 — Configure budget alert thresholds — reference image (original page 410)](../images/app-service-migration/page-410-image-01.png)

Configure the remaining fields:

| **Setting** | **Value** |
| --- | --- |
| Alert recipients | Your email address |
| Action group | None |
| Language | English |

Click **Create**.

#### Why this step is necessary

Multiple alert thresholds provide advance notice of rising infrastructure expenditure, giving us time to investigate unexpected costs before the monthly budget is exceeded.

Email notifications are sufficient for this project. We do not need automated shutdown actions or additional Azure resources.

**Important:** Budget evaluations depend on recorded billing data and are not instantaneous.

## Migration Complete

You have reached the end of the original migration guide. At this point the VM-based environment has been retired, the isolated App Service-based environments have been established, production deployment is automated, the custom domain is connected, and the production monitoring and budget setup has been configured. Confirm all verification results in the preceding steps in your own lab before considering the exercise complete.

---

[← Previous: Step 9](step-09-custom-domain-migration.md) | [Table of Contents](README.md)
