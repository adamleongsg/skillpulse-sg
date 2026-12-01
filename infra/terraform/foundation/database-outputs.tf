output "postgres_server_name" {
  description = "PostgreSQL Flexible Server name."
  value       = azurerm_postgresql_flexible_server.main.name
}

output "postgres_fqdn" {
  description = "Use this hostname for TLS verification from within the VNet."
  value       = azurerm_postgresql_flexible_server.main.fqdn
}

output "postgres_database_name" {
  description = "Application database name."
  value       = azurerm_postgresql_flexible_server_database.skillpulse.name
}

output "postgres_private_dns_zone" {
  description = "Private DNS zone for the delegated subnet deployment."
  value       = azurerm_private_dns_zone.postgres.name
}
