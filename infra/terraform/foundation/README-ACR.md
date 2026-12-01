# Stage 4 - Azure Container Registry

Add these four files to the existing `infra/terraform/foundation` directory. Do not replace existing files, state, lock file or the Stage 3 drift corrections. This package assumes Stage 3 is deployed and its plan is clean.

## Design

Standard SKU in East Asia, authenticated public network endpoint, admin and anonymous pull disabled, registry-wide RBAC (`LegacyRegistryPermissions`). The initial student operator receives `AcrPush` scoped to this registry. Future VM and CI identities receive separate scoped roles. No tokens, images, webhooks, tasks, private endpoints or additional subscriptions are created by this stage. Standard does not support Premium Private Link; public network reachability is not public image access. The registry name is deterministic, but global availability is not guaranteed.

## Cost gate

Verify the active Azure for Students subscription's free-service eligibility in Azure Portal before any apply. Microsoft's public offer lists one Standard registry with 100 GB storage and 10 webhooks for 12 months for eligible customers. Charges may occur if not eligible or exceeding free limits; billing can lag. Check existing registries and budget. Do not upgrade the subscription or enable paid services to work around restrictions.

## Plan only

Inspect `plan-acr.ps1`, unblock only the trusted script, and run:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\plan-acr.ps1
```

The existing PostgreSQL ephemeral variable requires an input for full-stack planning; use the original administrator password from the password manager. The script uses a temporary process environment variable, not a tfvars file or command argument. Do not enable debug logs or share the password. Expect exactly two creates (`azurerm_container_registry.main`, `azurerm_role_assignment.acr_operator`), zero changes, zero destroys. Do not apply until reviewed. Never apply an old plan after an error. A later saved-plan apply needs the ephemeral password again. No database password rotation is intended.

## Verification after later approved apply

Read registry name from `terraform output -raw acr_name`, verify SKU, admin/anonymous/public network settings and role assignment mode with `az acr show`, check the scoped role assignment, then repeat the full plan to verify no changes. A local Docker push/pull test is a separate step. Keep state and plan files local and protected; commit source and lock file only. No secrets should be baked into container images.

## References

- https://azure.microsoft.com/en-us/free/students
- https://learn.microsoft.com/en-us/azure/container-registry/container-registry-skus
- https://learn.microsoft.com/en-us/azure/container-registry/container-registry-rbac-built-in-roles-overview
- https://registry.terraform.io/providers/hashicorp/azurerm/4.68.0/docs/resources/container_registry
