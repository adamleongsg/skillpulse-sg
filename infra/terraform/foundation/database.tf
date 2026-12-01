# Stage 3: private PostgreSQL, no public database endpoint.
# The password is write-only and supplied as an ephemeral input.
variable "postgres_admin_password" {
  description = "Temporary runtime input from the operator's password manager. Never save in tfvars."
  type        = string
  sensitive   = true
  ephemeral   = true
  nullable    = false
}

resource "azurerm_private_dns_zone" "postgres" {
  name                = "skillpulse.private.postgres.database.azure.com"
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}

resource "azurerm_private_dns_zone_virtual_network_link" "postgres" {
  name                  = "link-skillpulse-postgres-dev"
  resource_group_name   = azurerm_resource_group.main.name
  private_dns_zone_name = azurerm_private_dns_zone.postgres.name
  virtual_network_id    = azurerm_virtual_network.main.id
  registration_enabled  = false
  tags                  = local.tags
}

resource "azurerm_postgresql_flexible_server" "main" {
  zone                              = "1"
  name                              = "pg-sp-dev-${substr(sha256(var.subscription_id), 0, 12)}"
  resource_group_name               = azurerm_resource_group.main.name
  location                          = azurerm_resource_group.main.location
  version                           = "16"
  sku_name                          = "B_Standard_B1ms"
  storage_mb                        = 32768
  storage_tier                      = "P4"
  auto_grow_enabled                 = false
  backup_retention_days             = 7
  geo_redundant_backup_enabled      = false
  delegated_subnet_id               = azurerm_subnet.database.id
  private_dns_zone_id               = azurerm_private_dns_zone.postgres.id
  public_network_access_enabled     = false
  administrator_login               = "skillpulse_admin"
  administrator_password_wo         = var.postgres_admin_password
  administrator_password_wo_version = 1

  authentication {
    active_directory_auth_enabled = false
    password_auth_enabled         = true
  }

  depends_on = [azurerm_private_dns_zone_virtual_network_link.postgres]
  tags       = local.tags

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_postgresql_flexible_server_database" "skillpulse" {
  name      = "skillpulse"
  server_id = azurerm_postgresql_flexible_server.main.id
  charset   = "UTF8"
  collation = "en_US.utf8"

  lifecycle {
    prevent_destroy = true
  }
}
