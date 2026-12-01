# Stage 4: authenticated Standard ACR; no Premium networking or paid tasks.
resource "azurerm_container_registry" "main" {
  name                          = "acrspdev${substr(sha256(var.subscription_id), 0, 12)}"
  resource_group_name           = azurerm_resource_group.main.name
  location                      = azurerm_resource_group.main.location
  sku                           = "Standard"
  admin_enabled                 = false
  anonymous_pull_enabled        = false
  public_network_access_enabled = true
  tags                          = local.tags
}

# Initial local image publishing by the same student operator.
# VM AcrPull and CI AcrPush are separate assignments in later stages.
resource "azurerm_role_assignment" "acr_operator" {
  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPush"
  principal_id         = data.azurerm_client_config.current.object_id
  principal_type       = "User"
}
