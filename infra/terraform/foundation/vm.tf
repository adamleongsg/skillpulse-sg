# Application compute, SSH access and managed identity.
variable "vm_ssh_public_key" {
  type        = string
  description = "Existing OpenSSH RSA public key; never supply a private key."
  validation {
    condition     = can(regex("^ssh-rsa [A-Za-z0-9+/=]+$", var.vm_ssh_public_key))
    error_message = "Provide an OpenSSH RSA public key (type and base64 data only)."
  }
}

variable "vm_ssh_source_cidr" {
  type        = string
  description = "Operator's current public IPv4 address with /32 suffix."
  validation {
    condition     = can(cidrnetmask(var.vm_ssh_source_cidr)) && can(regex("/32$", var.vm_ssh_source_cidr))
    error_message = "SSH requires a single IPv4 address with /32, not a broad CIDR."
  }
}

resource "azurerm_public_ip" "app" {
  name                = "pip-skillpulse-${var.deployment_name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  allocation_method   = "Static"
  sku                 = "Standard"
  ip_version          = "IPv4"
  domain_name_label   = local.public_dns_label
  tags                = local.tags
}

resource "azurerm_network_interface" "app" {
  name                = "nic-skillpulse-${var.deployment_name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags

  ip_configuration {
    name                          = "primary"
    subnet_id                     = azurerm_subnet.app.id
    private_ip_address_allocation = "Static"
    private_ip_address            = "10.0.1.10"
    public_ip_address_id          = azurerm_public_ip.app.id
  }
}

resource "azurerm_network_security_rule" "ssh_operator" {
  name                        = "Allow-SSH-Operator"
  priority                    = 1000
  direction                   = "Inbound"
  access                      = "Allow"
  protocol                    = "Tcp"
  source_port_range           = "*"
  destination_port_range      = "22"
  source_address_prefix       = var.vm_ssh_source_cidr
  destination_address_prefix  = "10.0.1.10"
  resource_group_name         = azurerm_resource_group.main.name
  network_security_group_name = azurerm_network_security_group.app.name
}

resource "azurerm_linux_virtual_machine" "app" {
  name                            = "vm-skillpulse-${var.deployment_name}"
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  size                            = var.vm_size
  admin_username                  = "skillpulseops"
  disable_password_authentication = true
  network_interface_ids           = [azurerm_network_interface.app.id]
  secure_boot_enabled             = true
  vtpm_enabled                    = true
  tags                            = local.tags

  admin_ssh_key {
    username   = "skillpulseops"
    public_key = var.vm_ssh_public_key
  }

  os_disk {
    name                 = "osdisk-skillpulse-${var.deployment_name}"
    caching              = "ReadWrite"
    storage_account_type = var.vm_disk_type
    disk_size_gb         = var.vm_disk_size_gb
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  identity {
    type = "SystemAssigned"
  }

  boot_diagnostics {}

  depends_on = [
    azurerm_subnet_network_security_group_association.app,
    azurerm_network_security_rule.ssh_operator
  ]
}

resource "azurerm_role_assignment" "vm_acr_pull" {
  scope                            = azurerm_container_registry.main.id
  role_definition_name             = "AcrPull"
  principal_id                     = azurerm_linux_virtual_machine.app.identity[0].principal_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "vm_vault_read" {
  scope                            = azurerm_key_vault.main.id
  role_definition_name             = "Key Vault Secrets User"
  principal_id                     = azurerm_linux_virtual_machine.app.identity[0].principal_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}
