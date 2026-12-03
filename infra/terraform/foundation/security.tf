# SSH and web rules are defined in vm.tf and web-access.tf.
# Other Internet ingress remains denied by default.
resource "azurerm_network_security_group" "app" {
  name                = "nsg-skillpulse-${var.deployment_name}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}

resource "azurerm_subnet_network_security_group_association" "app" {
  subnet_id                 = azurerm_subnet.app.id
  network_security_group_id = azurerm_network_security_group.app.id
}
