output "vault_private_endpoint_ip" {
  description = "Private IPv4 assigned to the Key Vault endpoint."
  value       = azurerm_private_endpoint.vault.private_service_connection[0].private_ip_address
}

output "vault_private_dns_zone" {
  value = azurerm_private_dns_zone.vault.name
}
