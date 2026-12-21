output "resource_group_name" {
  description = "Application infrastructure resource group."
  value       = azurerm_resource_group.main.name
}

output "virtual_network_name" {
  description = "Virtual network name."
  value       = azurerm_virtual_network.main.name
}

output "administration_subnet_id" {
  description = "Subnet reserved for private administration."
  value       = azurerm_subnet.administration.id
}

output "deployment_environment" {
  description = "Current SkillPulse deployment environment."
  value       = var.deployment_name
}