resource "azurerm_service_plan" "main" {
  name                = "asp-${local.name_prefix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  os_type  = "Linux"
  sku_name = var.app_service_sku

  tags = local.tags
}

resource "azurerm_linux_web_app" "main" {
  depends_on          = [azurerm_subnet_network_security_group_association.app_service]
  name                = local.app_service_name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  service_plan_id     = azurerm_service_plan.main.id

  enabled                       = var.app_enabled
  https_only                    = true
  public_network_access_enabled = true

  ftp_publish_basic_authentication_enabled       = false
  webdeploy_publish_basic_authentication_enabled = false

  virtual_network_subnet_id = azurerm_subnet.app_service.id

  identity {
    type = "SystemAssigned"
  }

  site_config {
    app_command_line              = var.app_bootstrap_mode ? "python -m http.server 8080 --bind 0.0.0.0 --directory /app/static" : ""
    ip_restriction_default_action = var.app_bootstrap_mode ? "Deny" : "Allow"
    scm_use_main_ip_restriction   = false

    always_on     = true
    http2_enabled = true
    ftps_state    = "Disabled"

    minimum_tls_version     = "1.2"
    scm_minimum_tls_version = "1.2"

    vnet_route_all_enabled = true

    health_check_path                 = var.app_bootstrap_mode ? "/" : "/api/health"
    health_check_eviction_time_in_min = 5

    container_registry_use_managed_identity = true

    application_stack {
      docker_image_name   = var.app_image
      docker_registry_url = "https://${azurerm_container_registry.main.login_server}"
    }
  }

  app_settings = {
    WEBSITES_PORT = "8080"

    SKILLPULSE_ENV = "azure"

    KEY_VAULT_URL = azurerm_key_vault.main.vault_uri

    DB_PASSWORD_SECRET_NAME = "postgres-password"
    DB_HOST                 = azurerm_postgresql_flexible_server.main.fqdn
    DB_PORT                 = "5432"
    DB_NAME                 = azurerm_postgresql_flexible_server_database.skillpulse.name
    DB_USER                 = "skillpulse_app"

    DB_SSLROOTCERT = "/etc/ssl/certs/ca-certificates.crt"

    SKILLPULSE_SECURE_COOKIE = "1"

    SKILLPULSE_PUBLIC_URL = coalesce(
      var.app_public_url,
      "https://${local.app_service_name}.azurewebsites.net/"
    )
  }

  tags = local.tags
}