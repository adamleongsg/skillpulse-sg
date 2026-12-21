resource "azurerm_network_security_group" "app_service" {
  name                = "nsg-app-${local.name_prefix}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}

resource "azurerm_network_security_group" "database" {
  name                = "nsg-db-${local.name_prefix}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tags                = local.tags
}

resource "azurerm_network_security_rule" "app_outbound" {
  for_each = {
    AllowPostgreSQL = {
      priority    = 100
      access      = "Allow"
      protocol    = "Tcp"
      port        = "5432"
      destination = azurerm_subnet.database.address_prefixes[0]
    }

    AllowKeyVaultHTTPS = {
      priority    = 110
      access      = "Allow"
      protocol    = "Tcp"
      port        = "443"
      destination = azurerm_subnet.private_endpoint.address_prefixes[0]
    }

    DenyOtherDatabaseTraffic = {
      priority    = 200
      access      = "Deny"
      protocol    = "*"
      port        = "*"
      destination = azurerm_subnet.database.address_prefixes[0]
    }

    DenyOtherEndpointTraffic = {
      priority    = 210
      access      = "Deny"
      protocol    = "*"
      port        = "*"
      destination = azurerm_subnet.private_endpoint.address_prefixes[0]
    }
  }

  name                        = each.key
  priority                    = each.value.priority
  direction                   = "Outbound"
  access                      = each.value.access
  protocol                    = each.value.protocol
  source_port_range           = "*"
  destination_port_range      = each.value.port
  source_address_prefix       = "*"
  destination_address_prefix  = each.value.destination
  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.app_service.name
}

resource "azurerm_network_security_rule" "database_allow_postgres" {
  name      = "AllowPostgreSQL"
  priority  = 100
  direction = "Inbound"
  access    = "Allow"
  protocol  = "Tcp"

  source_port_range      = "*"
  destination_port_range = "5432"

  source_address_prefixes = [
    azurerm_subnet.app_service.address_prefixes[0],
    azurerm_subnet.administration.address_prefixes[0],
    azurerm_subnet.database.address_prefixes[0]
  ]

  destination_address_prefix = "*"

  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.database.name
}

resource "azurerm_network_security_rule" "database_deny_other_vnet" {
  name      = "DenyOtherVNetInbound"
  priority  = 200
  direction = "Inbound"
  access    = "Deny"
  protocol  = "*"

  source_port_range          = "*"
  destination_port_range     = "*"
  source_address_prefix      = "VirtualNetwork"
  destination_address_prefix = "*"

  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.database.name
}

resource "azurerm_subnet_network_security_group_association" "app_service" {
  subnet_id                 = azurerm_subnet.app_service.id
  network_security_group_id = azurerm_network_security_group.app_service.id

  depends_on = [
    azurerm_network_security_rule.app_outbound
  ]
}

resource "azurerm_subnet_network_security_group_association" "database" {
  subnet_id                 = azurerm_subnet.database.id
  network_security_group_id = azurerm_network_security_group.database.id

  depends_on = [
    azurerm_network_security_rule.database_allow_postgres,
    azurerm_network_security_rule.database_deny_other_vnet
  ]
}