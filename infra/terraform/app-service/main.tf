locals {
  name_prefix = "skillpulse-${var.deployment_name}"

  name_suffix = substr(
    sha256("${var.subscription_id}:${var.deployment_name}"),
    0,
    12
  )

  tags = {
    Project     = "SkillPulse-SG"
    Environment = var.deployment_name
    ManagedBy   = "Terraform"
    Purpose     = "Generation-Capstone"
  }

  app_service_name = "app-${local.name_prefix}-${local.name_suffix}"
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${local.name_prefix}"
  location = var.location
  tags     = local.tags
}