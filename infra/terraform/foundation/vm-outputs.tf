output "vm_name" {
  value = azurerm_linux_virtual_machine.app.name
}

output "vm_public_ip" {
  value = azurerm_public_ip.app.ip_address
}

output "vm_private_ip" {
  value = azurerm_network_interface.app.private_ip_address
}

output "vm_identity_principal_id" {
  value = azurerm_linux_virtual_machine.app.identity[0].principal_id
}
