output "github_actions_client_id" {
  description = "Client ID used by GitHub Actions for OIDC authentication."
  value       = try(azurerm_user_assigned_identity.github_actions[0].client_id, null)
}

output "github_actions_principal_id" {
  description = "Principal ID of the GitHub Actions deployment identity."
  value       = try(azurerm_user_assigned_identity.github_actions[0].principal_id, null)
}

output "github_actions_identity_name" {
  description = "Name of the GitHub Actions deployment identity."
  value       = try(azurerm_user_assigned_identity.github_actions[0].name, null)
}