locals {
  tags = {
    Project     = "SkillPulse-SG"
    Environment = "dev"
    ManagedBy   = "Terraform"
    Purpose     = "Generation-Capstone"
  }
}

resource "azurerm_resource_group" "main" {
  name     = "rg-skillpulse-dev"
  location = var.location
  tags     = local.tags
}
