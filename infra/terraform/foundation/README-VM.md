# Stage 5 - Linux VM and managed identity

Merge the four files into the EXISTING infra/terraform/foundation directory. Do not replace or delete the local state, existing code, or lock file. Use the original Azure for Students operator. Keep the state backed up securely outside Git. Do not use older plan scripts once the new required SSH variables are added.

## Before planning

Check Azure for Students credits, free VM/disk allowances, VM availability and quota in eastasia, and the current price of Standard static IPv4. It can incur charges even if the VM is deallocated. The plan is not a billing estimate. The VM uses B2ats_v2 (2 vCPU, 1 GiB), Ubuntu 24.04 x64 Gen2, 64 GiB Premium_LRS OS disk, Trusted Launch settings, and managed boot diagnostics. No additional disks or paid extensions are configured. Verify Trusted Launch and image availability on the subscription.

```powershell
az vm list-skus --location eastasia --size Standard_B2ats_v2 --all --output table
az vm list-usage --location eastasia --output table
az vm image show --location eastasia --urn Canonical:ubuntu-24_04-lts:server:latest --query '{Version:name,Gen:hyperVGeneration,Arch:architecture}' -o table
```

Create the key outside the Git repository, using a strong passphrase. Do not overwrite an existing key. Keep the private key backed up in a secure location. Only the .pub file is read by Terraform.

```powershell
New-Item -ItemType Directory -Force "$HOME\.ssh" | Out-Null
if (-not (Test-Path "$HOME\.ssh\skillpulse-dev") -and -not (Test-Path "$HOME\.ssh\skillpulse-dev.pub")) {
    ssh-keygen -t rsa -b 4096 -f "$HOME\.ssh\skillpulse-dev" -C "skillpulse-dev"
}
```

Get your current public IPv4 from a trusted IP-check service or your network administrator. The script accepts an IPv4 address and adds /32. Never use your local 192.168.x.x address or a broad CIDR. Keep the same public key and source IP for repeat plans (or explicitly review an SSH rule update when your IP changes). Azure default VNet inbound rules remain in effect; the custom Internet SSH rule is restricted to your IP. Do not open ports 80/443/8080/5432 yet.

```powershell
Get-Content .\plan-vm.ps1
Unblock-File -LiteralPath .\plan-vm.ps1
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\plan-vm.ps1
```

Enter the same PostgreSQL admin password when prompted. The script uses a temporary process environment variable with an ephemeral Terraform input; the public SSH key and CIDR are ordinary plan variables. Expected plan: 6 to add, 0 to change, 0 to destroy. Review before apply. Do NOT apply any prior saved plan. A later apply needs the existing ephemeral PostgreSQL password again. Keep all plans and state out of Git. No application or data-plane tests are performed in this stage.

The VM identity receives AcrPull at the registry and Key Vault Secrets User at the vault. Key Vault public network access remains disabled; a separate private endpoint/DNS stage is needed before secret access. Do not assign Secrets Officer to the application VM or store administrator credentials on it. No Docker or Nginx installation is performed yet. Use SSH after confirming the VM host key fingerprint via a trusted Azure management channel. Do not disable host-key checking. The 1 GiB VM will need resource checks and possibly swap before runtime setup. No source app or existing resources are modified by this package.
