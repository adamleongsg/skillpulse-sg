# No custom inbound allow rules yet. Azure's default NSG rules deny inbound
# Internet traffic; VNet and Azure load balancer defaults remain in place.
# Add restricted SSH and web ingress deliberately during the compute stage.
resource "azurerm_network_security_group" "app" {
  name                = "nsg-skillpulse-dev"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}

resource "azurerm_subnet_network_security_group_association" "app" {
  subnet_id                 = azurerm_subnet.app.id
  network_security_group_id = azurerm_network_security_group.app.id
}
