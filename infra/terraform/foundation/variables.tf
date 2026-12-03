variable "subscription_id" {
  description = "Azure subscription ID selected for this deployment."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "subscription_id must be a valid UUID."
  }
}

variable "tenant_id" {
  description = "Microsoft Entra tenant ID of the selected subscription."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.tenant_id))
    error_message = "tenant_id must be a valid UUID."
  }
}

variable "location" {
  description = "Azure public-cloud region name."
  type        = string
  default     = "eastasia"

  validation {
    condition     = can(regex("^[a-z0-9]+$", var.location))
    error_message = "Use an Azure region name, for example southeastasia."
  }
}

# Defaults preserve the original deployment settings. New installations may override them.
variable "deployment_name" {
  description = "Short deployment identifier; use a different value for a separate installation."
  type        = string
  default     = "dev"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{1,4}$", var.deployment_name))
    error_message = "Use 2–5 lowercase letters or digits, starting with a letter."
  }
}

variable "public_dns_label" {
  description = "Optional unique Azure public DNS label. Null generates a name."
  type        = string
  default     = null

  validation {
    condition     = var.public_dns_label == null ? true : can(regex("^[a-z][a-z0-9-]{1,61}[a-z0-9]$", var.public_dns_label))
    error_message = "Use a valid lowercase Azure DNS label or null."
  }
}

variable "vm_size" {
  description = "An available x86-64 Azure VM size supporting Trusted Launch and the chosen disk type."
  type        = string
  default     = "Standard_B2ats_v2"
}

variable "vm_disk_size_gb" {
  type    = number
  default = 64
}

variable "vm_disk_type" {
  type    = string
  default = "Premium_LRS"

  validation {
    condition     = contains(["Standard_LRS", "StandardSSD_LRS", "Premium_LRS"], var.vm_disk_type)
    error_message = "Choose Standard_LRS, StandardSSD_LRS or Premium_LRS."
  }
}

variable "acr_sku" {
  type    = string
  default = "Standard"

  validation {
    condition     = contains(["Basic", "Standard", "Premium"], var.acr_sku)
    error_message = "Choose Basic, Standard or Premium."
  }
}

variable "postgres_sku" {
  description = "PostgreSQL Flexible Server SKU, including its tier prefix."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_zone" {
  description = "Availability zone; null allows Azure to select a zone."
  type        = string
  default     = "1"
}

variable "postgres_storage_mb" {
  type    = number
  default = 32768
}

variable "postgres_storage_tier" {
  description = "Compatible storage performance tier; null uses the service default."
  type        = string
  default     = "P4"
}

variable "postgres_auto_grow" {
  type    = bool
  default = false
}

variable "postgres_backup_retention_days" {
  type    = number
  default = 7

  validation {
    condition     = var.postgres_backup_retention_days >= 7 && var.postgres_backup_retention_days <= 35 && floor(var.postgres_backup_retention_days) == var.postgres_backup_retention_days
    error_message = "Choose a whole number from 7 to 35."
  }
}

variable "key_vault_sku" {
  type    = string
  default = "standard"

  validation {
    condition     = contains(["standard", "premium"], var.key_vault_sku)
    error_message = "Choose standard or premium."
  }
}
