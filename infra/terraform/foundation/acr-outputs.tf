output "acr_name" {
  description = "Azure Container Registry name."
  value       = azurerm_container_registry.main.name
}

output "acr_login_server" {
  description = "Authenticated Docker registry hostname."
  value       = azurerm_container_registry.main.login_server
}

output "acr_id" {
  description = "Registry resource ID for later scoped role assignments."
  value       = azurerm_container_registry.main.id
}
