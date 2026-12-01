# Stage 2: an empty vault and a scoped secret-operator role.
# No secrets are created or read by Terraform.
data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "main" {
  name                          = "kv-sp-dev-${substr(sha256(var.subscription_id), 0, 12)}"
  location                      = azurerm_resource_group.main.location
  resource_group_name           = azurerm_resource_group.main.name
  tenant_id                     = var.tenant_id
  sku_name                      = "standard"
  rbac_authorization_enabled    = true
  soft_delete_retention_days    = 7
  purge_protection_enabled      = true
  public_network_access_enabled = false

  network_acls {
    bypass         = "None"
    default_action = "Deny"
  }

  tags = local.tags
}

# The interactive student operator only, at this vault's scope.
# Use the same operator for subsequent plans; review any principal change.
resource "azurerm_role_assignment" "secret_operator" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
  principal_type       = "User"
}
