# SkillPulse SG — Terraform Foundation v1.0

Stage 1 only. Designed for Azure for Students, East Asia. No application source files changed.

## Run on Windows

From the repository root in VS Code PowerShell:

```powershell
Set-Location .\infra\terraform\foundation
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\plan-foundation.ps1
```

If the downloaded script is marked as originating from the Internet, inspect it first, then `Unblock-File .\plan-foundation.ps1` and retry. No machine-wide execution policy change is necessary. The script checks the active subscription, refuses competing ARM authentication settings, sets the subscription/tenant IDs from Azure CLI, and runs `fmt`, `init`, `validate`, `plan`. It never applies. The script's name check is a guard, not a substitute for confirming the actual subscription in the Portal. Do not override these values or use the company account.

Expected on a fresh subscription: `Plan: 6 to add, 0 to change, 0 to destroy.` Stop and review unexpected changes or any error. Send the plan summary (redact subscription/tenant IDs); do not upload the binary plan or state. No Azure resource is created by plan. Local state is acceptable for this single-operator foundation; never commit it. Commit `.terraform.lock.hcl` after init. Do not use a different workspace or delete state after deployment. Avoid running concurrent Terraform commands. Remote secured state will be planned before team/CI use.

## Scope

- Resource group `rg-skillpulse-dev`
- VNet `vnet-skillpulse-dev`, 10.0.0.0/16
- Application subnet `snet-app-dev`, 10.0.1.0/24 (explicit outbound access to be provided later by the VM public IP)
- PostgreSQL delegated subnet `snet-postgres-dev`, 10.0.2.0/24
- Application NSG and subnet association; no custom inbound allow rules yet

No public IP, VM, PostgreSQL instance, ACR, Key Vault, private DNS, storage account or secret is created in this stage. Private DNS is intentionally deferred to the database stage, because it can incur charges. It must be created and linked before the database is deployed. The delegated subnet is not a database server and by itself does not establish private DNS. Later stages will extend this configuration or use separate explicitly managed state boundaries, without duplicating these resources. Do not delete the resource group while later resources exist in it.

Stage 1 has no intended metered compute, public IP or database service. Verify account costs and pricing before apply; this is not a guarantee of zero billing. Budget alerts are not hard spending limits. No credentials or passwords are needed for this configuration; IDs and plans still should not be shared unnecessarily. Database secrets must be provisioned outside ordinary Terraform state unless a verified write-only/ephemeral design is used.

## Validation status

Configuration and resource dependencies reviewed against AzureRM 4.x documentation. Terraform binary/provider not available in the authoring environment, so `terraform fmt`, `init`, `validate` and cloud plan must be executed on the user's Windows workstation. No live Azure deployment was performed.

References:
- https://registry.terraform.io/providers/hashicorp/azurerm/4.68.0/docs
- https://learn.microsoft.com/en-us/azure/developer/terraform/azurerm/deploy-postgresql-flexible-server-database
- https://learn.microsoft.com/en-us/azure/postgresql/network/concepts-networking-private
