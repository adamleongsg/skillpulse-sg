# Step 9 — Production Custom Domain Migration

[← Previous: Step 8](step-08-production-cicd.md) | [Table of Contents](README.md) | [Next: Step 10 →](step-10-legacy-decommissioning.md)

> **Practice safely:** This chapter records the original migration. Use only your own disposable lab resources and verified backups. Do not stop, reroute, migrate or delete the current SkillPulse SG production or a teammate's resources. Substitute your own resource names, domains and account identifiers before running commands.

**In this chapter**

- [Step 9.1 — Archive the Database Migration Backups](#step-91--archive-the-database-migration-backups)
- [Step 9.2 — Inspect Current DNS Configuration](#step-92--inspect-current-dns-configuration)
- [Step 9.3 — Register the Custom Domain with Azure App Service](#step-93--register-the-custom-domain-with-azure-app-service)
- [Step 9.4 — Perform DNS Cutover to Production App Service](#step-94--perform-dns-cutover-to-production-app-service)
- [Step 9.5 — Configure Free Azure App Service Managed TLS Certificate](#step-95--configure-free-azure-app-service-managed-tls-certificate)
- [Step 9.6 — Configure the Production Application Public URL](#step-96--configure-the-production-application-public-url)
- [Step 9.7 — Final Production Custom Domain and Application Verification](#step-97--final-production-custom-domain-and-application-verification)

---

We will migrate the existing domain, `skillpulse.adamleong.sg`, from the original VM-based environment to the production Azure App Service.

Before changing the DNS configuration, we will secure our database migration backups.

## Step 9.1 — Archive the Database Migration Backups

### Step 9.1.1 — Create a local backup directory

Open Windows PowerShell:

```powershell
$backupArchive = "$HOME\SkillPulse_Backups\legacy-vm-2026-12-21"

New-Item -ItemType Directory `
    -Path $backupArchive `
    -Force
```

**Why?**

We need a permanent backup location outside the original Azure VM and both SkillPulse Git repositories.

This ensures that the backups remain available even after the original VM and its operating system disk are deleted.

Use an access-restricted location on an encrypted drive.

### Step 9.1.2 — Retrieve the original VM hostname

```powershell
$oldVmHost = az network public-ip show `
    --name pip-skillpulse-dev `
    --resource-group rg-skillpulse-dev `
    --query dnsSettings.fqdn `
    --output tsv

$oldVmHost
```

Expected result:

```text
skillpulse-dev-12a66522db31.eastasia.cloudapp.azure.com
```

**Why?**

We need the original VM's hostname to establish a secure connection and download the database backups.

### Step 9.1.3 — Download the database backup files

```powershell
Push-Location $backupArchive

scp -i "$HOME\.ssh\skillpulse-dev" `
    "skillpulseops@${oldVmHost}:/home/skillpulseops/skillpulse-migration/skillpulse-*.dump" `
    .

Pop-Location
```

Enter your existing SSH key passphrase when prompted.

**Why?**

SCP (Secure Copy Protocol) uses SSH to securely transfer files between the Azure VM and your local computer.

We are downloading both the pre-migration and final migration backups.

### Step 9.1.4 — Verify the downloaded backup files

```powershell
Get-ChildItem $backupArchive -File |
    Select-Object Name, Length, LastWriteTime
```

Expected files:

| **Filename** | **Purpose** |
| --- | --- |
| `skillpulse-precutover-20261221T114251Z.dump` | Backup before application shutdown |
| `skillpulse-final-20261221T115134Z.dump` | Final backup after application shutdown |

**Why?**

We need to confirm that both database backup files have been successfully transferred to our local backup directory.

### Step 9.1.5 — Verify backup integrity using SHA-256

```powershell
$expectedHashes = @{
    "skillpulse-precutover-20261221T114251Z.dump" = "dac343ac8cb0aa21d7767bb1e6eab483faeeb2c9aa5f427e2e7ff37d3852f7ee"
    "skillpulse-final-20261221T115134Z.dump" = "5b5e82f732fa140385138371c094cf52d8202e26eb7ec985486aabebe308c220"
}

foreach ($file in $expectedHashes.GetEnumerator()) {
    $path = Join-Path $backupArchive $file.Key

    $actualHash = (Get-FileHash `
        -Path $path `
        -Algorithm SHA256).Hash

    [PSCustomObject]@{
        File          = $file.Key
        ExpectedHash  = $file.Value
        ActualHash    = $actualHash
        IntegrityPass = ($actualHash -eq $file.Value)
    }
}
```

Expected result for both files:

```text
IntegrityPass : True
```

**Why?**

SHA-256 checksums allow us to verify that the downloaded files are identical to the original backup files created during Step 7.

## Step 9.2 — Inspect Current DNS Configuration

Before modifying DNS records, we need to understand how `skillpulse.adamleong.sg` is currently connected.

### Step 9.2.1 — Verify the existing DNS records

In PowerShell:

```powershell
Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type A
```

Check whether the hostname uses a CNAME record:

```powershell
Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME `
    -ErrorAction SilentlyContinue
```

**Why?**

We need to identify whether the existing domain points directly to the original VM's public IP address or uses another hostname.

This determines which existing DNS record needs to be replaced.

### Step 9.2.2 — Identify the DNS provider

```powershell
Resolve-DnsName `
    -Name "adamleong.sg" `
    -Type NS
```

**Why?**

The authoritative name servers help us identify which DNS provider manages the DNS records for your domain.

We will update only the records related to `skillpulse.adamleong.sg`, without affecting your main personal website or other subdomains.

### Step 9.2.3 — Retrieve production App Service domain information

```powershell
cd D:\Projects\SkillPulse_SG_Production

$rg = terraform -chdir=infra/terraform/app-service output -raw resource_group_name

$app = terraform -chdir=infra/terraform/app-service output -raw app_service_name

az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{DefaultHost:defaultHostName,VerificationId:customDomainVerificationId,HostNames:hostNames}" `
    --output json
```

Expected information:

| **Property** | **Purpose** |
| --- | --- |
| DefaultHost | Target hostname for the new CNAME record |
| VerificationId | Value for Azure's DNS ownership verification TXT record |
| HostNames | Hostnames currently assigned to production App Service |

**Why?**

Azure App Service needs to verify that you own the custom domain before allowing it to be assigned to your application.

### Step 9.2.4 — Verify the original VM public IP

```powershell
az network public-ip show `
    --name pip-skillpulse-dev `
    --resource-group rg-skillpulse-dev `
    --query "{PublicIP:ipAddress,Hostname:dnsSettings.fqdn}" `
    --output table
```

**Why?**

We will compare the original VM's IP address against the current DNS resolution results to determine whether the custom domain still points to the VM.

## Step 9.3 — Register the Custom Domain with Azure App Service

### 9.3.1 — Add the domain verification TXT record

Azure needs to verify that you own `skillpulse.adamleong.sg` before allowing the domain to be associated with your production App Service.

This can be done without changing the existing CNAME record.

Microsoft Learn

1. Sign in to WordPress.com.
2. Navigate to **Domains**.
3. Select `adamleong.sg`.
4. Under **Settings**, select **DNS records**.
5. Click **Add record**.  WordPress.com Support
6. Enter the following configuration:

| **Field** | **Value** |
| --- | --- |
| Type | TXT |
| Name | `asuid.skillpulse` |
| TTL | Default |

**TXT value:**

```text
<YOUR_CUSTOM_DOMAIN_VERIFICATION_ID>
```

7. Save the record.

### 9.3.2 — Verify the TXT record

Run the following commands in PowerShell:

```powershell
Resolve-DnsName `
    -Name "asuid.skillpulse.adamleong.sg" `
    -Type TXT
```

Confirm that the returned TXT value matches the Azure domain verification ID.

Next, verify that the existing CNAME record remains unchanged:

```powershell
Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME
```

Expected destination:

```text
skillpulse-dev-12a66522db31.eastasia.cloudapp.azure.com
```

### 9.3.3 — Add the custom domain to production App Service

1. Sign in to the Azure Portal.
2. Navigate to **App Services**.
3. Select `app-skillpulse-production-67eb19668882`.
4. Under **Settings**, select **Custom domains**.
5. Click **Add custom domain**.

![9.3.3 — Add the custom domain to production App Service — reference image (original page 349)](../images/app-service-migration/page-349-image-01.png)

Configure the following:

| **Field** | **Value** |
| --- | --- |
| Domain provider | All other domain services |
| TLS/SSL certificate | Add certificate later |
| TLS/SSL type | SNI SSL |
| Domain | `skillpulse.adamleong.sg` |

6. Click **Validate**.
7. Once domain ownership is validated, click **Add**.

Azure supports validating ownership using only the TXT record during a domain migration. The TLS certificate will be configured after changing the CNAME.

### 9.3.4 — Verify the custom domain registration

Run in PowerShell:

```powershell
cd D:\Projects\SkillPulse_SG_Production

$rg = terraform -chdir=infra/terraform/app-service output -raw resource_group_name

$app = terraform -chdir=infra/terraform/app-service output -raw app_service_name

az webapp show `
    --name $app `
    --resource-group $rg `
    --query "hostNames" `
    --output json
```

**Expected output:**

```text
[
  "app-skillpulse-production-67eb19668882.azurewebsites.net",
  "skillpulse.adamleong.sg"
]
```

The hostname registration is a one-time manual Azure configuration, outside the current Terraform configuration.

## Step 9.4 — Perform DNS Cutover to Production App Service

### Objective

Redirect traffic from the original VM-based deployment to the new production Azure App Service while retaining the existing public domain name.

![Objective — reference image (original page 351)](../images/app-service-migration/page-351-image-01.png)

### 9.4.1 — Update the existing CNAME record

1. Sign in to WordPress.com.
2. Navigate to **Domains → adamleong.sg → DNS records**.
3. Locate the existing CNAME record named `skillpulse`.
4. Edit the existing record.  WordPress.com Support

Replace its destination with the production App Service hostname:

| **Field** | **Value** |
| --- | --- |
| Type | CNAME |
| Name | `skillpulse` |
| Destination | `app-skillpulse-production-67eb19668882.azurewebsites.net` |
| TTL | 3600 seconds (or existing default) |

**New destination:**

```text
app-skillpulse-production-67eb19668882.azurewebsites.net
```

5. Save the changes.

Retain the `asuid.skillpulse` TXT record for ongoing domain ownership verification. Do not change any other DNS records.

### 9.4.2 — Verify the authoritative DNS record

Run in PowerShell:

```powershell
Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME `
    -Server ns1.wordpress.com
```

Expected destination:

```text
app-skillpulse-production-67eb19668882.azurewebsites.net
```

### 9.4.3 — Verify public DNS resolution

Clear the local DNS cache:

```powershell
Clear-DnsClientCache
```

Check the DNS record:

```powershell
Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME
```

Verify using another public DNS resolver:

```powershell
Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME `
    -Server 8.8.8.8
```

Both should eventually return the new App Service hostname.

Existing DNS caches may retain the original destination for up to the previous TTL of one hour.

### 9.4.4 — Verify the production application remains healthy

```powershell
$appUrl = terraform -chdir=infra/terraform/app-service output -raw app_service_url

Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected output:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

We will continue using the default Azure App Service URL for health verification until the custom domain has a valid TLS certificate.

Microsoft supports creating the managed certificate after the DNS cutover. Until then, HTTPS access through the custom domain may be unavailable.

## Step 9.5 — Configure Free Azure App Service Managed TLS Certificate

### Objective

Secure `skillpulse.adamleong.sg` with HTTPS using an Azure-managed TLS certificate.

Azure App Service provides free managed certificates for supported service plans, including your existing Basic B1 plan. Azure also manages certificate renewal, provided the validation requirements remain satisfied.

There is no need to purchase a certificate or configure Let's Encrypt separately.

### 9.5.1 — Create the certificate and TLS binding

1. Sign in to the Azure Portal.
2. Navigate to **App Services**.
3. Select `app-skillpulse-production-67eb19668882`.
4. Under **Settings**, select **Custom domains**.
5. Locate `skillpulse.adamleong.sg`.
6. Click **Add binding** next to the domain.

Configure the following:

| **Setting** | **Value** |
| --- | --- |
| Custom domain | `skillpulse.adamleong.sg` |
| Source | Create App Service Managed Certificate |
| TLS/SSL type | SNI SSL |

7. Click **Add**.
8. Wait for Azure to issue the certificate and establish the TLS binding.

### 9.5.2 — Verify the certificate binding

Refresh the **Custom domains** page.

The expected configuration is:

![9.5.2 — Verify the certificate binding — reference image (original page 355)](../images/app-service-migration/page-355-image-01.png)

Verify the binding through Azure CLI:

```powershell
cd D:\Projects\SkillPulse_SG_Production

$rg = terraform -chdir=infra/terraform/app-service output -raw resource_group_name

$app = terraform -chdir=infra/terraform/app-service output -raw app_service_name

az webapp show `
    --name $app `
    --resource-group $rg `
    --query "hostNameSslStates[?name=='skillpulse.adamleong.sg'].{Domain:name,SSLState:sslState,Thumbprint:thumbprint}" `
    --output table
```

Expected result:

- **Domain:** `skillpulse.adamleong.sg`
- **SSLState:** `SniEnabled`
- **Thumbprint:** A non-empty certificate thumbprint.

### 9.5.3 — Verify HTTPS-only enforcement

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "{Name:name,HttpsOnly:httpsOnly}" `
    --output table
```

Expected value:

```text
HttpsOnly
---------
True
```

This ensures that HTTP requests are redirected to HTTPS.

### 9.5.4 — Verify HTTPS connectivity

Once your local DNS resolver returns the new CNAME destination, run:

```powershell
Invoke-RestMethod `
    -Uri "https://skillpulse.adamleong.sg/api/health"
```

Expected output:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

Open the production website:

```powershell
Start-Process "https://skillpulse.adamleong.sg"
```

Confirm that the browser displays the application without any certificate warnings.

## Step 9.6 — Configure the Production Application Public URL

### Objective

Update the application-level public URL from the default Azure App Service hostname to the official SkillPulse SG domain.

DNS configuration determines how users reach the application. However, the application itself also needs to know its official public URL, particularly when generating sharing links and QR codes.

| **Configuration** | **Before** | **After** |
| --- | --- | --- |
| Application public URL | Default Azure hostname | `https://skillpulse.adamleong.sg` |
| QR code destination | Default Azure hostname | Custom domain |
| Configuration management | Terraform | Terraform |

### 9.6.1 — Update production Terraform variables

Open the production configuration file:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

notepad production.tfvars
```

Locate:

```hcl
app_public_url = null
```

Replace it with:

```hcl
app_public_url = "https://skillpulse.adamleong.sg"
```

Save the file.

This variable controls the application's `SKILLPULSE_PUBLIC_URL` environment variable.

### 9.6.2 — Validate the Terraform configuration

```powershell
terraform fmt
terraform validate
```

Confirm the correct public URL:

```sql
Select-String `
    -Path production.tfvars `
    -Pattern "app_public_url"
```

Expected output:

```text
app_public_url = "https://skillpulse.adamleong.sg"
```

### 9.6.3 — Generate the Terraform execution plan

```powershell
$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -input=false `
        -var-file="production.tfvars" `
        -out="production-custom-domain.tfplan"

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

### 9.6.4 — Review the Terraform execution plan

```powershell
terraform show production-custom-domain.tfplan
```

The main expected change is an in-place update of the production App Service environment variable:

```text
~ SKILLPULSE_PUBLIC_URL = "https://app-skillpulse-production-67eb19668882.azurewebsites.net" -> "https://skillpulse.adamleong.sg"
```

Expected plan summary:

```text
Plan: 0 to add, 2 to change, 0 to destroy.
```

The second change may be the recurring App Service diagnostic setting difference we observed previously. If only one change is reported, that is also acceptable.

**Do not proceed if the plan proposes:**

- Replacing the App Service.
- Modifying or deleting PostgreSQL.
- Removing the custom domain or TLS binding.
- Destroying any Azure resources.

Updating the application settings may briefly restart the production application.

Keep the saved Terraform plan private because it may contain sensitive configuration values.

### Step 9.6.5 — Apply the Production Public URL Configuration

Run the previously reviewed Terraform plan.

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "production-custom-domain.tfplan"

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

### Step 9.6.6 — Verify the Application Public URL

```powershell
$rg = terraform output -raw resource_group_name

$app = terraform output -raw app_service_name

az webapp config appsettings list `
    --name $app `
    --resource-group $rg `
    --query "[?name=='SKILLPULSE_PUBLIC_URL'].{Name:name,Value:value}" `
    --output table
```

Expected output:

```text
Name                   Value
---------------------  --------------------------------
SKILLPULSE_PUBLIC_URL  https://skillpulse.adamleong.sg
```

This verifies the application environment variable directly from Azure App Service.

### Step 9.6.7 — Verify the TLS Binding Remains Active

```powershell
az webapp show `
    --name $app `
    --resource-group $rg `
    --query "hostNameSslStates[?name=='skillpulse.adamleong.sg'].{Domain:name,SSLState:sslState,Thumbprint:thumbprint}" `
    --output table
```

Expected SSL state:

```text
SniEnabled
```

This additional verification ensures that the manually configured TLS binding remains intact after the Terraform update.

### Step 9.6.8 — Verify Production Application Health

```powershell
$appUrl = terraform output -raw app_service_url

Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected output:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

Once DNS propagation completes, verify the custom domain:

```powershell
Clear-DnsClientCache

Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME

Invoke-RestMethod `
    -Uri "https://skillpulse.adamleong.sg/api/health"
```

## Step 9.7 — Final Production Custom Domain and Application Verification

### 9.7.1 — Verify DNS propagation

Once the remaining DNS TTL expires, run:

```powershell
Clear-DnsClientCache

Resolve-DnsName `
    -Name "skillpulse.adamleong.sg" `
    -Type CNAME
```

Expected destination:

```text
app-skillpulse-production-67eb19668882.azurewebsites.net
```

Alternatively, you can test the website using your mobile phone's mobile data connection instead of your home Wi-Fi, as it may use a different DNS resolver.

### 9.7.2 — Verify the production health endpoint

```powershell
Invoke-RestMethod `
    -Uri "https://skillpulse.adamleong.sg/api/health"
```

Expected output:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

## Step 9 — Production Custom Domain Migration

All functional tests have passed. The new production environment is now serving skillpulse.adamleong.sg successfully.

We can proceed with retiring the original VM-based infrastructure to eliminate unnecessary Azure resource costs.

---

[← Previous: Step 8](step-08-production-cicd.md) | [Table of Contents](README.md) | [Next: Step 10 →](step-10-legacy-decommissioning.md)
