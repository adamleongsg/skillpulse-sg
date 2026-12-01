# SkillPulse SG — Stage 2: Key Vault & RBAC v1.0

This update extends the existing `infra/terraform/foundation` root and its local state. Keep the original `.terraform.lock.hcl`, `.terraform/`, `terraform.tfstate`, and all existing source files except the intentional `providers.tf` replacement. Do not use a new workspace or initialize an empty copy. The original `plan-foundation.ps1` remains intact but now plans the expanded configuration; use `plan-keyvault.ps1` for Stage 2.

## Plan only

From that directory, inspect `plan-keyvault.ps1` and the HCL. If Windows marks the script as downloaded, use `Unblock-File -LiteralPath .\plan-keyvault.ps1` after review. Then run:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\plan-keyvault.ps1
```

The script verifies the enabled student subscription, interactive user, original local state and VNet ID, and default workspace. It uses the existing locked provider, validates, and saves `keyvault.tfplan`. It does not apply. Expected first plan after a successful Foundation deployment: 2 to add, 0 to change, 0 to destroy. The data source and outputs are not additional Azure resources. Stop for any unexpected changes, replacement, destroy, authorization error or name collision. Never upload plan/state files. Apply only after review. A no-op plan after successful apply is expected if using the same operator.

## Design

- Standard vault in the existing East Asia resource group. Name uses a deterministic 12-hex suffix derived from the subscription ID; Azure global name availability is not guaranteed. Do not change an existing vault name casually.
- Azure RBAC, no access policies. The same signed-in student user receives Key Vault Secrets Officer, scoped to this vault, not the whole subscription. Creating this assignment requires `Microsoft.Authorization/roleAssignments/write`; if denied, stop and investigate permissions rather than granting broad roles. A future change of operator may propose a role replacement; review carefully.
- Public network access disabled, firewall default deny and no bypass. Control-plane deployment and inspection can work; secret data-plane access is intentionally unavailable until a restricted network path is configured. No private endpoint is purchased at this stage. Later we will explicitly configure the VM subnet/service endpoint and narrowly scoped operator access or an approved private path. Never use open-to-all network settings for convenience.
- Soft delete 7 days and purge protection enabled. Purge protection cannot be disabled once enabled; a deleted vault name remains reserved during retention. Provider is configured not to automatically purge or recover deleted vaults. This is a conscious tradeoff for a student project; do not delete the vault to troubleshoot a deployment.
- No secret resources, secret values, database, VM, ACR or public IP in this stage. Later, the database/application secret will be set using a controlled data-plane workflow outside ordinary Terraform state. Do not use `azurerm_key_vault_secret` with a normal `value` or read secrets through Terraform data sources.
- VM system-assigned identity and Key Vault Secrets User assignment are deferred until compute exists. The operator role is not an application role. Access still requires network authorization.
- Standard secret operations may be covered by the previously confirmed free allowance; monitor actual usage and cost. No claim of guaranteed zero billing.

## Local validation status

The files are reviewed for compatibility with the existing root, but the authoring runtime has no Terraform executable or Azure access. Run the user's `terraform validate` and `plan` to verify the installed AzureRM 4.68.0 schema and actual permissions. No resources or secrets have been created by this package. The legacy `enable_rbac_authorization` field is selected for AzureRM 4.x compatibility; follow the installed provider validation if a field warning/error occurs. No version upgrade is required for this stage.

References: https://registry.terraform.io/providers/hashicorp/azurerm/4.68.0/docs/resources/key_vault ; https://learn.microsoft.com/en-us/azure/key-vault/general/rbac-guide ; https://learn.microsoft.com/en-us/azure/key-vault/general/network-security
