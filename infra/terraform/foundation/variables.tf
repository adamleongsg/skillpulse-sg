variable "subscription_id" {
  description = "Verified Azure for Students subscription ID. Set by plan-foundation.ps1."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "subscription_id must be a valid UUID."
  }
}

variable "tenant_id" {
  description = "Tenant ID associated with the verified student subscription."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.tenant_id))
    error_message = "tenant_id must be a valid UUID."
  }
}

variable "location" {
  description = "Approved deployment region for this capstone."
  type        = string
  default     = "eastasia"

  validation {
    condition     = var.location == "eastasia"
    error_message = "Foundation is restricted to the agreed eastasia region."
  }
}
