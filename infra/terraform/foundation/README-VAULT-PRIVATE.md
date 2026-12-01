# Stage 6A — Key Vault private connectivity

Add these four files to the existing foundation directory. Do not replace the state, lockfile or existing Terraform sources. Keep the vault public access disabled. This uses the existing application subnet (private endpoint network policies were already Disabled); no new subnet, VM, RBAC assignment or secret is planned. Private endpoint network policies are not changed by this update.

Before copying, run plan-vm.ps1 and confirm no changes. From the VM verify PostgreSQL TCP 5432. Review credit balance and Azure Private Link and DNS pricing: endpoint hours, data processing and DNS can be billable even while the VM is stopped.

Inspect the script, unblock it if trusted, then run:

    powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\plan-vault-private.ps1

Provide the already-deployed SSH allowlisted public IPv4 and the existing PostgreSQL administrator password via the masked prompt. The script only plans; never paste the password into commands or files. Keep logs redacted. Expect 3 to add, 0 to change, 0 to destroy: DNS zone, VNet link, private endpoint (DNS zone group is nested). Stop if any other change appears. Do not apply until reviewed. Existing VM SSH access may need a separately reviewed change if your network IP changes.

After approved deployment, compare terraform output -raw vault_private_endpoint_ip against DNS resolution from inside the VM using the existing vault hostname (not the private IP for TLS). Confirm private endpoint approval and that vault public network access remains Disabled. RBAC alone does not prove data-plane access. No secrets are created here; the VM identity remains read-only.

This package has not been validated against the local installed provider or live subscription. Keep terraform.tfstate, backups, *.tfplan and .terraform outside Git. The original local state must be retained. Do not run destroy or delete the resource group.
