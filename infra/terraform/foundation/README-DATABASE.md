# Stage 3 — PostgreSQL Flexible Server and Private DNS

Merge the `infra` folder into the existing repository. Only replace `versions.tf`.
Keep the deployed `foundation` directory, existing state, lock file and all prior code.
Do not apply earlier saved plans or run earlier stage plan scripts after this update.

## Planned resources

* Private DNS zone and VNet link (Azure DNS resources are global).
* PostgreSQL 16 Flexible Server, East Asia, B_Standard_B1ms, 32 GiB P4 storage,
  auto-grow off, 7-day backup, no geo redundancy or HA, no public access.
* Empty `skillpulse` database. No migration of the local PostgreSQL data.

Private DNS zone and DNS queries can incur charges. Compute, storage and backups
are subject to actual free offer eligibility and usage; the plan is not a cost estimate.
Azure Policy may deny global DNS resources, and a listed PostgreSQL SKU does not
ensure capacity. Do not bypass policy or switch subscriptions to resolve failures.

## Password handling

Terraform 1.11+ supports write-only arguments; the pinned provider must support
`administrator_password_wo` and `administrator_password_wo_version` (validate on your PC).
The ephemeral, sensitive password input is not intended to persist in plan/state.
Do not replace these with the ordinary `administrator_password` argument.
Create a new 20–64 character unique administrator password in a trusted password
manager (upper/lowercase, digits and allowed symbols !@#%_+=-). It is different from
local PostgreSQL, demo users and the future application database password.
Never put this password in source, tfvars, chat, terminal commands or screenshots.
The script reads a masked input and temporarily exposes it to the Terraform child
process via an environment variable. It clears the variable and BSTR afterwards;
this does not guarantee zero plaintext copies in process memory. Do not enable
Terraform debug logging or run on an untrusted/shared computer.
The Key Vault is still network-restricted, so keep the administrator password in the
password manager until approved private or narrowly restricted vault access exists.
The same password must be available at apply and future plan runs. Rotation requires
an intentional version increment and coordinated credential update.

## Plan only

From `infra/terraform/foundation`:

```powershell
Get-Content .\plan-database.ps1
Unblock-File -LiteralPath .\plan-database.ps1
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\plan-database.ps1
```

Expected first plan: 4 to add, 0 to change, 0 to destroy. Inspect actual resource
addresses, region, SKU, storage, public access, backup and absence of other changes.
The script never applies. Do not run a plain apply: saved plan apply needs the
runtime ephemeral variable provided again. Obtain reviewed apply instructions first.
Do not share the binary plan, state or debug logs. Treat even state without passwords
as confidential, and keep encrypted backups outside the repository.

## Deferred work

No Key Vault network change, secret creation, VM, application role or SQL connection
is performed by this package. After a VM is available inside the VNet, create a
separate least-privileged `skillpulse_app` role with schema creation/ownership as
needed by the application's startup schema initializer. Store its own password as
`postgres-password` in Key Vault, not the administrator password. Configure TLS
verify-full using the server FQDN and a trusted CA bundle. Confirm private network
reachability, login, data and application health. Key Vault data-plane access will
require an approved private endpoint or selected-network configuration and RBAC.
`prevent_destroy` is intentional for the server and database; any eventual teardown
requires an explicit review, data backup, and deliberate configuration change.
