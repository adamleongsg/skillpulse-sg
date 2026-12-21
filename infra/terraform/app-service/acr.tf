resource "azurerm_container_registry" "main" {
  name = "acrsp${replace(var.deployment_name, "-", "")}${local.name_suffix}"

  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = var.acr_sku

  admin_enabled                 = false
  anonymous_pull_enabled        = false
  public_network_access_enabled = true

  tags = local.tags
}