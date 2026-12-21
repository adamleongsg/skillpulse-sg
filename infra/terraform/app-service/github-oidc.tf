resource "azurerm_user_assigned_identity" "github_actions" {
  count = var.github_cd_enabled ? 1 : 0

  name                = "id-${local.name_prefix}-github"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  tags = local.tags
}

resource "azurerm_federated_identity_credential" "github_actions" {
  count = var.github_cd_enabled ? 1 : 0

  name                      = "github-${var.deployment_name}"
  user_assigned_identity_id = azurerm_user_assigned_identity.github_actions[0].id

  issuer   = "https://token.actions.githubusercontent.com"
  audience = ["api://AzureADTokenExchange"]
  subject  = "repo:adamleongsg@266286466/skillpulse-sg@1477791055:environment:${var.deployment_name}"
}

resource "azurerm_role_assignment" "github_acr_push" {
  count = var.github_cd_enabled ? 1 : 0

  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPush"
  principal_id         = azurerm_user_assigned_identity.github_actions[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "github_acr_reader" {
  count = var.github_cd_enabled ? 1 : 0

  scope                = azurerm_container_registry.main.id
  role_definition_name = "Reader"
  principal_id         = azurerm_user_assigned_identity.github_actions[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "github_app_deploy" {
  count = var.github_cd_enabled ? 1 : 0

  scope                = azurerm_linux_web_app.main.id
  role_definition_name = "Website Contributor"
  principal_id         = azurerm_user_assigned_identity.github_actions[0].principal_id
  principal_type       = "ServicePrincipal"

  skip_service_principal_aad_check = true
}