output "app_service_name" {
  description = "Azure App Service name."
  value       = azurerm_linux_web_app.main.name
}

output "app_service_url" {
  description = "Default HTTPS endpoint of the application."
  value       = "https://${azurerm_linux_web_app.main.default_hostname}"
}

output "app_service_id" {
  description = "Azure App Service resource ID."
  value       = azurerm_linux_web_app.main.id
}

output "app_service_principal_id" {
  description = "System-assigned Managed Identity principal ID."
  value       = azurerm_linux_web_app.main.identity[0].principal_id
}

output "app_service_plan_id" {
  description = "App Service Plan resource ID."
  value       = azurerm_service_plan.main.id
}