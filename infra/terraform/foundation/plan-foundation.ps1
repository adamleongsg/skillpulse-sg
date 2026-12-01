# Run from PowerShell. This script only formats, initializes, validates and plans.
# It never applies or destroys infrastructure.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $accountJson = az account show --output json --only-show-errors
    if ($LASTEXITCODE -ne 0) { throw 'Azure CLI account lookup failed.' }
    $account = $accountJson | ConvertFrom-Json
    if ($account.name -ne 'Azure for Students' -or $account.state -ne 'Enabled' -or $account.environmentName -ne 'AzureCloud') {
        throw 'Expected an enabled Azure for Students subscription in AzureCloud. Stopped.'
    }
    # Refuse competing credentials or overrides instead of silently using them.
    $overrides = @(Get-ChildItem Env: | Where-Object {
        $_.Name -like 'ARM_*' -or $_.Name -like 'TF_CLI_ARGS*' -or $_.Name -eq 'TF_DATA_DIR' -or $_.Name -eq 'TF_WORKSPACE'
    })
    if ($overrides.Count -gt 0) {
        throw ('Clear competing environment settings before continuing: ' + ($overrides.Name -join ', '))
    }
    if ((Test-Path 'terraform.tfvars') -or (Test-Path 'terraform.tfvars.json')) {
        throw 'Unexpected tfvars file. This stage uses verified CLI subscription values only.'
    }
    if (@(Get-ChildItem -File -Filter '*.auto.tfvars*').Count -gt 0) {
        throw 'Unexpected automatic tfvars file. Review it before continuing.'
    }
    $env:TF_VAR_subscription_id = $account.id
    $env:TF_VAR_tenant_id = $account.tenantId
    $env:TF_VAR_location = 'eastasia'
    Write-Host 'Verified: Azure for Students / East Asia. No resources will be created.' -ForegroundColor Green

    terraform fmt -recursive
    if ($LASTEXITCODE -ne 0) { throw 'terraform fmt failed.' }
    terraform init -input=false
    if ($LASTEXITCODE -ne 0) { throw 'terraform init failed.' }
    terraform validate
    if ($LASTEXITCODE -ne 0) { throw 'terraform validate failed.' }
    terraform plan "-input=false" "-out=foundation.tfplan"
    if ($LASTEXITCODE -ne 0) { throw 'terraform plan failed.' }
    Write-Host 'Review the plan. Do NOT apply yet.' -ForegroundColor Cyan
} finally {
    Pop-Location
}
