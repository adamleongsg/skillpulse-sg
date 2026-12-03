locals {
  # Keep the legacy dev suffix stable; other deployments get a separate suffix.
  name_suffix      = substr(sha256(var.deployment_name == "dev" ? var.subscription_id : "${var.subscription_id}:${var.deployment_name}"), 0, 12)
  public_dns_label = coalesce(var.public_dns_label, "skillpulse-${var.deployment_name}-${local.name_suffix}")

  tags = {
    Project     = "SkillPulse-SG"
    Environment = var.deployment_name
    ManagedBy   = "Terraform"
    Purpose     = "Generation-Capstone"
  }
}

resource "azurerm_resource_group" "main" {
  name     = "rg-skillpulse-${var.deployment_name}"
  location = var.location
  tags     = local.tags
}
