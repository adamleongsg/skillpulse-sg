# Authenticated ACR; the guide configures registry-level RBAC using Azure CLI.
resource "azurerm_container_registry" "main" {
  name                          = "acrsp${var.deployment_name}${local.name_suffix}"
  resource_group_name           = azurerm_resource_group.main.name
  location                      = azurerm_resource_group.main.location
  sku                           = var.acr_sku
  admin_enabled                 = false
  anonymous_pull_enabled        = false
  public_network_access_enabled = true
  tags                          = local.tags
}

# Image publishing by the interactive deployment operator.
resource "azurerm_role_assignment" "acr_operator" {
  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPush"
  principal_id         = data.azurerm_client_config.current.object_id
  principal_type       = "User"
}
