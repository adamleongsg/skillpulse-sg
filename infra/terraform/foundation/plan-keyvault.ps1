# Plan only. Never apply or destroy. Run with the original student operator.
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
        $_.Name -like 'ARM_*' -or $_.Name -like 'TF_CLI_ARGS*' -or $_.Name -eq 'TF_DATA_DIR' -or $_.Name -eq 'TF_WORKSPACE' -or $_.Name -like 'TF_LOG*'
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
    foreach ($resource in @('azurerm_resource_group.main','azurerm_virtual_network.main','azurerm_subnet.app','azurerm_subnet.database','azurerm_network_security_group.app','azurerm_subnet_network_security_group_association.app')) {
        if ($addresses -notcontains $resource) { throw "Missing Foundation resource in state: $resource" }
    }
    Write-Host 'Verified student subscription and existing Foundation state.' -ForegroundColor Green
    terraform validate
    if ($LASTEXITCODE -ne 0) { throw 'terraform validate failed.' }
    if (Test-Path -LiteralPath 'keyvault.tfplan') { Remove-Item -LiteralPath 'keyvault.tfplan' }
    terraform plan '-input=false' '-out=keyvault.tfplan'
    if ($LASTEXITCODE -ne 0) { throw 'terraform plan failed. Do not apply.' }
    Write-Host 'Review the plan. Do NOT apply yet.' -ForegroundColor Cyan
} finally {
    Pop-Location
}
