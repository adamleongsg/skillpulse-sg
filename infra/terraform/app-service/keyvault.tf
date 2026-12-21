resource "azurerm_key_vault" "main" {
  name = "kvsp${substr(replace(var.deployment_name, "-", ""), 0, 8)}${local.name_suffix}"

  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tenant_id           = var.tenant_id
  sku_name            = var.key_vault_sku

  rbac_authorization_enabled    = true
  soft_delete_retention_days    = var.deployment_name == "production" ? 90 : 7
  purge_protection_enabled      = var.deployment_name == "production"
  public_network_access_enabled = false

  network_acls {
    bypass         = "None"
    default_action = "Deny"
  }

  tags = local.tags
}