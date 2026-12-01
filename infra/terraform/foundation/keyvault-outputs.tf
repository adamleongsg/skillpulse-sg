output "key_vault_name" {
  description = "Name of the empty SkillPulse Key Vault."
  value       = azurerm_key_vault.main.name
}

output "key_vault_uri" {
  description = "Non-secret endpoint for KEY_VAULT_URL."
  value       = azurerm_key_vault.main.vault_uri
}

output "key_vault_id" {
  description = "Resource ID for later Managed Identity RBAC."
  value       = azurerm_key_vault.main.id
}
