variable "subscription_id" {
  description = "Azure subscription ID."
  type        = string
  nullable    = false
}

variable "tenant_id" {
  description = "Microsoft Entra tenant ID."
  type        = string
  nullable    = false
}

variable "location" {
  description = "Azure deployment region."
  type        = string
  default     = "eastasia"
}

variable "deployment_name" {
  description = "Unique deployment environment name."
  type        = string

  validation {
    condition = contains([
      "adam-dev",
      "arun-dev",
      "hanita-dev",
      "production"
    ], var.deployment_name)

    error_message = "Select a valid SkillPulse environment."
  }
}

variable "use_oidc" {
  description = "Enable OIDC authentication for CI/CD."
  type        = bool
  default     = false
}

variable "vnet_cidr" {
  description = "Private IPv4 address space for the environment."
  type        = string
  nullable    = false

  validation {
    condition = (
      can(cidrnetmask(var.vnet_cidr)) &&
      startswith(var.vnet_cidr, "10.") &&
      endswith(var.vnet_cidr, "/16")
    )

    error_message = "Use a valid private 10.x.x.x/16 IPv4 CIDR."
  }
}

variable "acr_sku" {
  description = "Azure Container Registry pricing tier."
  type        = string
  default     = "Basic"

  validation {
    condition = contains([
      "Basic",
      "Standard",
      "Premium"
    ], var.acr_sku)

    error_message = "Choose Basic, Standard or Premium."
  }
}

variable "postgres_sku" {
  description = "PostgreSQL Flexible Server compute SKU."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_zone" {
  description = "PostgreSQL availability zone."
  type        = string
  default     = null
}

variable "postgres_storage_mb" {
  description = "PostgreSQL storage capacity in MB."
  type        = number
  default     = 32768
}

variable "postgres_storage_tier" {
  description = "PostgreSQL storage performance tier."
  type        = string
  default     = "P4"
}

variable "postgres_auto_grow" {
  description = "Enable automatic database storage expansion."
  type        = bool
  default     = false
}

variable "postgres_backup_retention_days" {
  description = "Database backup retention period."
  type        = number
  default     = 7

  validation {
    condition = (
      var.postgres_backup_retention_days >= 7 &&
      var.postgres_backup_retention_days <= 35 &&
      floor(var.postgres_backup_retention_days) ==
      var.postgres_backup_retention_days
    )

    error_message = "Choose a whole number from 7 to 35."
  }
}

variable "postgres_admin_password_version" {
  description = "Write-only database password rotation version."
  type        = number
  default     = 1
}

variable "key_vault_sku" {
  description = "Azure Key Vault pricing tier."
  type        = string
  default     = "standard"

  validation {
    condition = contains([
      "standard",
      "premium"
    ], var.key_vault_sku)

    error_message = "Choose standard or premium."
  }
}

variable "app_service_sku" {
  description = "Azure App Service Plan pricing tier."
  type        = string
  default     = "B1"

  validation {
    condition = contains([
      "B1", "B2", "B3",
      "S1", "S2", "S3"
    ], var.app_service_sku)

    error_message = "Choose a supported Basic or Standard SKU."
  }
}

variable "app_image" {
  description = "Container repository and image tag."
  type        = string
  default     = "skillpulse:bootstrap"
}

variable "app_enabled" {
  description = "Enable the application after deployment preparation."
  type        = bool
  default     = false
}

variable "app_public_url" {
  description = "Optional custom HTTPS application URL."
  type        = string
  default     = null
}

variable "bootstrap_operator_object_id" {
  description = "Microsoft Entra object ID of the authorised development operator."
  type        = string
  default     = null
}

variable "log_retention_days" {
  description = "Log Analytics data retention period."
  type        = number
  default     = 30
}

variable "log_daily_quota_gb" {
  description = "Daily Log Analytics ingestion cap in GB."
  type        = number
  default     = 0.5
}

variable "app_bootstrap_mode" {
  description = "Temporarily run the container for environment initialization."
  type        = bool
  default     = false
}

variable "github_cd_enabled" {
  description = "Enable GitHub Actions deployment identity and OIDC federation."
  type        = bool
  default     = false
}