# Stage 6A Key Vault private connectivity plan only. Never apply or destroy. Use the original student operator.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $accountJson = az account show --output json --only-show-errors
    if ($LASTEXITCODE -ne 0) { throw 'Azure CLI account lookup failed.' }
    $account = $accountJson | ConvertFrom-Json
    if ($account.name -ne 'Azure for Students' -or $account.state -ne 'Enabled' -or $account.environmentName -ne 'AzureCloud' -or $account.user.type -ne 'user') {
        throw 'Expected the enabled Azure for Students subscription and an interactive user. Stopped.'
    }
    $overrides = @(Get-ChildItem Env: | Where-Object {
        $_.Name -like 'ARM_*' -or $_.Name -like 'TF_CLI_ARGS*' -or $_.Name -eq 'TF_DATA_DIR' -or $_.Name -eq 'TF_WORKSPACE' -or $_.Name -like 'TF_LOG*' -or $_.Name -like 'TF_VAR_*' -or $_.Name -like 'TF_CLI_CONFIG_FILE'
    })
    if ($overrides.Count -gt 0) { throw ('Review competing environment settings: ' + ($overrides.Name -join ', ')) }
    if ((Test-Path 'terraform.tfvars') -or (Test-Path 'terraform.tfvars.json') -or @(Get-ChildItem -File -Filter '*.auto.tfvars*').Count -gt 0) {
        throw 'Unexpected tfvars file. Review before proceeding.'
    }
    if (-not (Test-Path -LiteralPath 'terraform.tfstate' -PathType Leaf)) {
        throw 'Original local Foundation state is missing. Do not recreate it; restore the correct state.'
    }
    $env:TF_VAR_subscription_id = $account.id
    $env:TF_VAR_tenant_id = $account.tenantId
    $env:TF_VAR_location = 'eastasia'
    terraform fmt -recursive
    if ($LASTEXITCODE -ne 0) { throw 'terraform fmt failed.' }
    terraform init '-input=false' '-lockfile=readonly'
    if ($LASTEXITCODE -ne 0) { throw 'terraform init failed.' }
    $workspace = terraform workspace show
    if ($LASTEXITCODE -ne 0 -or $workspace -ne 'default') { throw 'Expected the default workspace.' }
    $vnet = terraform output -raw virtual_network_id
    if ($LASTEXITCODE -ne 0 -or $vnet -ne "/subscriptions/$($account.id)/resourceGroups/rg-skillpulse-dev/providers/Microsoft.Network/virtualNetworks/vnet-skillpulse-dev") {
        throw 'Existing Foundation state does not match the active student subscription.'
    }
    $addresses = @(terraform state list)
    if ($LASTEXITCODE -ne 0) { throw 'State lookup failed.' }
    foreach ($resource in @('azurerm_resource_group.main','azurerm_virtual_network.main','azurerm_subnet.app','azurerm_subnet.database','azurerm_network_security_group.app','azurerm_subnet_network_security_group_association.app','azurerm_key_vault.main','azurerm_role_assignment.secret_operator','azurerm_private_dns_zone.postgres','azurerm_private_dns_zone_virtual_network_link.postgres','azurerm_postgresql_flexible_server.main','azurerm_postgresql_flexible_server_database.skillpulse','azurerm_container_registry.main','azurerm_role_assignment.acr_operator','azurerm_linux_virtual_machine.app','azurerm_network_interface.app','azurerm_public_ip.app','azurerm_network_security_rule.ssh_operator','azurerm_role_assignment.vm_acr_pull','azurerm_role_assignment.vm_vault_read')) {
        if ($addresses -notcontains $resource) { throw "Missing Foundation resource in state: $resource" }
    }
    Write-Host 'Verified student subscription and existing Foundation/Key Vault/PostgreSQL/ACR/VM state.' -ForegroundColor Green
    terraform validate
    if ($LASTEXITCODE -ne 0) { throw 'terraform validate failed.' }
    if (Test-Path -LiteralPath 'vault-private.tfplan') { Remove-Item -LiteralPath 'vault-private.tfplan' }
    # SSH key stays outside the repository. Only the public key is passed to Terraform.
    $keyPath = Join-Path $HOME '.ssh\skillpulse-dev.pub'
    if (-not (Test-Path -LiteralPath $keyPath -PathType Leaf)) { throw 'Generate the project SSH key first (see README-VM.md).' }
    $keyParts = (Get-Content -LiteralPath $keyPath -Raw).Trim() -split '\s+'
    if ($keyParts.Count -lt 2 -or $keyParts[0] -ne 'ssh-rsa' -or $keyParts[1] -notmatch '^[A-Za-z0-9+/=]+$') { throw 'Expected a valid OpenSSH RSA public key.' }
    $env:TF_VAR_vm_ssh_public_key = $keyParts[0] + ' ' + $keyParts[1]
    $ipText = (Read-Host 'Enter the existing SSH allowlisted public IPv4 (without /32)').Trim()
    $ip = $null
    if ($ipText -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or -not [System.Net.IPAddress]::TryParse($ipText, [ref]$ip) -or $ip.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork -or $ip.ToString() -ne $ipText) { throw 'Enter one valid IPv4 address.' }
    $octets = $ip.GetAddressBytes()
    if ($octets[0] -in @(0,10,127) -or $octets[0] -ge 224 -or ($octets[0] -eq 192 -and $octets[1] -eq 168) -or ($octets[0] -eq 172 -and $octets[1] -ge 16 -and $octets[1] -le 31) -or ($octets[0] -eq 169 -and $octets[1] -eq 254) -or ($octets[0] -eq 100 -and $octets[1] -ge 64 -and $octets[1] -le 127)) { throw 'Use your public Internet-facing IPv4, not a private or local address.' }
    $env:TF_VAR_vm_ssh_source_cidr = "$ipText/32"
    $existingCidr = az network nsg rule show --resource-group rg-skillpulse-dev --nsg-name nsg-skillpulse-dev --name Allow-SSH-Operator --query sourceAddressPrefix --output tsv --only-show-errors
    if ($LASTEXITCODE -ne 0 -or $existingCidr -ne $env:TF_VAR_vm_ssh_source_cidr) { throw 'SSH CIDR differs from the deployed rule. Review separately before continuing.' }
    # No command line password, tfvars file, or password output.
    # The password manager is the temporary source until private vault access is configured.
    $secret = Read-Host 'Enter PostgreSQL administrator password from your password manager' -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try {
        $env:TF_VAR_postgres_admin_password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
        if ($env:TF_VAR_postgres_admin_password -cnotmatch '^(?=.{20,64}$)(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])[A-Za-z0-9!@#%_+=-]+$') {
            throw 'Use a new 20-64 character password with upper/lowercase letters, numbers and preferably allowed symbols (!@#%_+=-).'
        }
        terraform plan '-input=false' '-out=vault-private.tfplan'
        if ($LASTEXITCODE -ne 0) { throw 'terraform plan failed. Do not apply.' }
    } finally {
        Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $secret.Dispose()
    }
    Write-Host 'Review the plan. Do NOT apply yet. The password is needed again at apply.' -ForegroundColor Cyan
} finally {
    Remove-Item Env:TF_VAR_vm_ssh_public_key -ErrorAction SilentlyContinue
    Remove-Item Env:TF_VAR_vm_ssh_source_cidr -ErrorAction SilentlyContinue
    Pop-Location
}
