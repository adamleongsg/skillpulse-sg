# SkillPulse SG — Terraform Foundation

Follow the [Azure Deployment Guide](../../AZURE-DEPLOYMENT.md) to deploy a fresh installation. Copy `deployment.tfvars.example` to `deployment.tfvars`, configure your region and resource sizes, and follow the guide to supply subscription, tenant, SSH key, SSH source IP and the ephemeral database administrator password.

The foundation provisions a dedicated resource group, VNet, subnets, NSG, public IP, Linux VM, ACR, private PostgreSQL Flexible Server, Key Vault, private endpoint, private DNS and managed identity roles. The default network is `10.0.0.0/16`; use a dedicated VNet without overlapping connected networks. The application uses the Azure public cloud, x86-64 Ubuntu and PostgreSQL 16.

The `plan-*.ps1` scripts and stage-specific `README-*.md` files are historical development records for the original installation. Do not run those scripts for a fresh deployment.

For existing installations, retain the original state and values. Review a plan before changing resource names, region or size; changes may replace resources. The original live HTTPS rule may have been created outside Terraform and must be imported or reconciled before applying against that environment. Never commit state, plan files, secret values or private keys. Do not apply this foundation to an existing installation merely to update the app or documentation.
