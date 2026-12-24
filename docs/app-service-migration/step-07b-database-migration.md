# Step 7 (continued) — Database Migration and Production Activation (7.10–7.20)

[← Previous: Step 7](step-07a-production-infrastructure.md) | [Table of Contents](README.md) | [Next: Step 8 →](step-08-production-cicd.md)

> **Practice safely:** This chapter records the original migration. Use only your own disposable lab resources and verified backups. Do not stop, reroute, migrate or delete the current SkillPulse SG production or a teammate's resources. Substitute your own resource names, domains and account identifiers before running commands.

**In this chapter**

- [Step 7.10 — Prepare the Existing VM for Database Migration](#step-710--prepare-the-existing-vm-for-database-migration)
- [Step 7.11 — Inspect the Existing PostgreSQL Database](#step-711--inspect-the-existing-postgresql-database)
- [Step 7.12 — Create the Production PostgreSQL Application User](#step-712--create-the-production-postgresql-application-user)
- [Step 7.13 — Configure Temporary Migration Security Rules](#step-713--configure-temporary-migration-security-rules)
- [Step 7.14 — Establish Temporary VNet Peering and Private DNS Resolution](#step-714--establish-temporary-vnet-peering-and-private-dns-resolution)
- [Step 7.15 — Create a Pre-Migration Database Backup](#step-715--create-a-pre-migration-database-backup)
- [Step 7.16 — Perform the Final Database Migration](#step-716--perform-the-final-database-migration)
- [Step 7.17 — Verify the Restored Production Database](#step-717--verify-the-restored-production-database)
- [Step 7.18 — Remove Temporary Migration Networking](#step-718--remove-temporary-migration-networking)
- [Step 7.19 — Prepare Production Website Activation](#step-719--prepare-production-website-activation)
- [Step 7.20 — Activate the Production SkillPulse Website](#step-720--activate-the-production-skillpulse-website)

---

## Step 7.10 — Prepare the Existing VM for Database Migration

We will reuse the existing VM as our temporary migration host. There is no need to provision another VM.

We will use PostgreSQL's native `pg_dump` and `pg_restore` utilities to migrate the database schema and existing records. This is also a migration method supported by Microsoft.

![Step 7.10 — Prepare the Existing VM for Database Migration — reference image (original page 267)](../images/app-service-migration/page-267-image-01.png)

After the migration, we will remove the temporary network connection to restore full environment isolation.

### Step 7.10.1 — Verify both virtual networks

Open a new PowerShell terminal.

Keep the production App Service shell available for later use.

```powershell
az network vnet show `
    --name vnet-skillpulse-dev `
    --resource-group rg-skillpulse-dev `
    --query "{Name:name,AddressSpace:addressSpace.addressPrefixes}" `
    --output json

az network vnet show `
    --name vnet-skillpulse-production `
    --resource-group rg-skillpulse-production `
    --query "{Name:name,AddressSpace:addressSpace.addressPrefixes}" `
    --output json
```

Expected configuration, based on our Terraform code:

| **Virtual Network** | **Address space** |
| --- | --- |
| Existing VM VNet | `10.0.0.0/16` |
| Production VNet | `10.40.0.0/16` |

**Why?**

We must confirm that the two networks do not have overlapping IP address ranges before creating temporary VNet peering.

### Step 7.10.2 — Verify the existing VM

```powershell
az vm show `
    --name vm-skillpulse-dev `
    --resource-group rg-skillpulse-dev `
    --show-details `
    --query "{Name:name,PowerState:powerState,PrivateIP:privateIps,AdminUsername:osProfile.adminUsername}" `
    --output table
```

Expected configuration:

| **Property** | **Expected value** |
| --- | --- |
| VM | `vm-skillpulse-dev` |
| Power State | VM running |
| Private IP | `10.0.1.10` |
| Admin Username | `skillpulseops` |

**Why?**

We will use the existing VM's private IP address to restrict migration access to production PostgreSQL.

### Step 7.10.3 — Connect to the existing VM

Retrieve its public DNS hostname:

```powershell
$oldVmHost = az network public-ip show `
    --name pip-skillpulse-dev `
    --resource-group rg-skillpulse-dev `
    --query dnsSettings.fqdn `
    --output tsv
```

Connect using your existing SSH key:

```powershell
ssh -i "$HOME\.ssh\skillpulse-dev" "skillpulseops@$oldVmHost"
```

Use your existing SSH key passphrase if prompted.

**Why?**

The existing VM already has network access to the original private PostgreSQL server. We can perform the migration operations directly from this VM.

### Step 7.10.4 — Check the migration tools

Inside the Ubuntu VM, run:

```bash
for tool in psql pg_dump pg_restore; do
    if command -v "$tool" >/dev/null 2>&1; then
        "$tool" --version
    else
        echo "$tool: Not installed"
    fi
done
```

Check available disk space:

```bash
df -h /
```

Check the existing application container:

```bash
sudo docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"
```

**Why?**

| **Tool** | **Purpose** |
| --- | --- |
| `psql` | Connect to and inspect PostgreSQL |
| `pg_dump` | Export database schema and records |
| `pg_restore` | Import the backup into production PostgreSQL |
| `df` | Verify available storage for the database backup |
| `docker ps` | Identify the existing running application container |

## Step 7.11 — Inspect the Existing PostgreSQL Database

Before migrating, we need to understand the existing database structure, ownership and permissions.

### Step 7.11.1 — Connect to the source database

Continue inside the existing Ubuntu VM.

```bash
psql "host=pg-sp-dev-12a66522db31.postgres.database.azure.com port=5432 dbname=skillpulse user=skillpulse_admin sslmode=verify-full sslrootcert=/etc/ssl/certs/ca-certificates.crt connect_timeout=10" -W -X
```

Enter your **original VM environment's PostgreSQL administrator password**, not the new production password.

Expected prompt:

```text
skillpulse=>
```

**Why?**

We are connecting to the original PostgreSQL database to inspect the data that needs to be migrated.

The `verify-full` setting verifies both the server's TLS certificate and hostname.

### Step 7.11.2 — Verify database information

Inside PostgreSQL, run:

```sql
SELECT
    current_database() AS database,
    current_user AS connected_user,
    current_setting('server_version') AS version,
    pg_size_pretty(pg_database_size(current_database())) AS database_size;
```

**Why?**

This confirms the source database identity, PostgreSQL version and database size before migration.

### Step 7.11.3 — Inspect application schema

```sql
SELECT
    nspname AS schema_name,
    pg_get_userbyid(nspowner) AS schema_owner
FROM pg_namespace
WHERE nspname NOT LIKE 'pg_%'
  AND nspname <> 'information_schema'
ORDER BY nspname;
```

**Why?**

A PostgreSQL database can contain multiple schemas. We need to identify which schemas contain SkillPulse application data and who owns them.

### Step 7.11.4 — Inspect application tables and permissions

```sql
SELECT
    schemaname,
    tablename,
    tableowner,
    has_table_privilege(
        current_user,
        format('%I.%I', schemaname, tablename),
        'SELECT'
    ) AS admin_can_read
FROM pg_tables
WHERE schemaname NOT LIKE 'pg_%'
  AND schemaname <> 'information_schema'
ORDER BY schemaname, tablename;
```

**Why?**

We need to identify all existing application tables and verify whether the PostgreSQL administrator has sufficient read permissions to export them.

This will also help us preserve application ownership correctly when restoring into production.

### Step 7.11.5 — Inspect the application database user

```sql
SELECT
    rolname,
    rolcanlogin,
    rolsuper,
    rolcreatedb,
    rolcreaterole,
    pg_has_role(current_user, oid, 'SET') AS admin_can_assume_role
FROM pg_roles
WHERE rolname = 'skillpulse_app';
```

**Why?**

We want to preserve the existing application privileges without copying the original database password into production.

Production will have its own independently generated application password.

### Step 7.11.6 — Check installed PostgreSQL extensions

```sql
SELECT
    extname,
    extversion
FROM pg_extension
ORDER BY extname;
```

**Why?**

If the source database depends on PostgreSQL extensions, we must ensure those dependencies are also available in production.

### Step 7.11.7 — Exit PostgreSQL

```sql
\q
```

## Step 7.12 — Create the Production PostgreSQL Application User

We will follow the same initialization procedure as Adam DEV, with one additional database permission needed for migration.

We will create an empty `skillpulse` schema with the original ownership configuration. **We will not create any application tables or sample data yet.** The tables and records will be restored from the original database later.

### Step 7.12.1 — Grant temporary Key Vault write permission

Return to your Windows PowerShell terminal.

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$vaultId = terraform output -raw key_vault_id
$appPrincipalId = terraform output -raw app_service_principal_id

$bootstrapRoleId = az role assignment create `
    --assignee-object-id $appPrincipalId `
    --assignee-principal-type ServicePrincipal `
    --role "Key Vault Secrets Officer" `
    --scope $vaultId `
    --query id `
    --output tsv

$bootstrapRoleId
```

Allow approximately five minutes for RBAC permission propagation.

**Why?**

The App Service currently has the `Key Vault Secrets User` role, which permits reading secrets but not creating them. The temporary `Key Vault Secrets Officer` role enables us to store the newly generated PostgreSQL application password.

### Step 7.12.2 — Create the production application user and password

Return to your **production App Service container shell**, not the existing Ubuntu VM.

Run:

```bash
python -c '
import getpass
import secrets
import psycopg
from psycopg import sql
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.core.exceptions import ResourceNotFoundError
from secrets_manager import AzureDatabaseConfig

config = AzureDatabaseConfig.from_environment()

if (
    config.host != "pg-sp-production-67eb19668882.postgres.database.azure.com"
    or config.vault_url != "https://kvspproducti67eb19668882.vault.azure.net"
    or config.user != "skillpulse_app"
    or config.dbname != "skillpulse"
):
    raise SystemExit("Unexpected production configuration.")

app_password = secrets.token_urlsafe(32)

with ManagedIdentityCredential() as credential:
    with SecretClient(vault_url=config.vault_url, credential=credential) as client:

        try:
            client.get_secret(config.secret_name)
        except ResourceNotFoundError:
            pass
        else:
            raise SystemExit("Secret already exists. Initialization stopped.")

        with psycopg.connect(
            host=config.host,
            port=config.port,
            dbname=config.dbname,
            user="skillpulse_admin",
            password=getpass.getpass("Enter Production PostgreSQL admin password: "),
            sslmode="verify-full",
            sslrootcert=config.sslrootcert,
            connect_timeout=10
        ) as conn:

            if conn.execute("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = %s)", (config.user,)).fetchone()[0]:
                raise SystemExit("Application user already exists.")

            verifier = conn.pgconn.encrypt_password(
                app_password.encode(),
                config.user.encode(),
                b"scram-sha-256"
            ).decode()

            conn.execute(
                sql.SQL("CREATE ROLE skillpulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}").format(sql.Literal(verifier))
            )

            conn.execute("GRANT CONNECT ON DATABASE skillpulse TO skillpulse_app")
            conn.execute("CREATE SCHEMA skillpulse")
            conn.execute("GRANT USAGE, CREATE ON SCHEMA skillpulse TO skillpulse_app")
            conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            conn.execute("ALTER ROLE skillpulse_app IN DATABASE skillpulse SET search_path TO skillpulse, pg_temp")

            conn.execute("GRANT skillpulse_app TO skillpulse_admin WITH SET TRUE")

            client.set_secret(config.secret_name, app_password)

        print("Production application user created successfully.")
        print("Empty application schema created successfully.")
        print("Production application password stored in Key Vault.")
        print("Database migration permission configured.")
'
```

Expected result:

```text
Production application user created successfully.
Empty application schema created successfully.
Production application password stored in Key Vault.
Database migration permission configured.
```

#### Why is there an additional GRANT statement?

```sql
GRANT skillpulse_app TO skillpulse_admin WITH SET TRUE;
```

This allows the database administrator to temporarily operate as `skillpulse_app` during the migration using PostgreSQL's `SET ROLE` functionality.

When we restore the tables, they will belong to `skillpulse_app`, preserving the original ownership architecture without granting the application user administrative privileges.

### Step 7.12.3 — Remove temporary Key Vault write permission

Return to the Windows PowerShell terminal.

```powershell
az role assignment delete --ids $bootstrapRoleId
```

Verify the remaining permission:

```powershell
az role assignment list `
    --scope $vaultId `
    --query "[?principalId=='$appPrincipalId'].roleDefinitionName" `
    --output table
```

Expected result:

```text
Result
----------------------
Key Vault Secrets User
```

**Why?**

During normal operation, the production App Service only needs to retrieve the database password. It should not have permission to modify Key Vault secrets.

### Step 7.12.4 — Verify production application authentication

Return to the production App Service container shell.

```bash
python -c '
import psycopg
from secrets_manager import AzureDatabaseConfig, connection_kwargs

config = AzureDatabaseConfig.from_environment()

with psycopg.connect(**connection_kwargs(config)) as conn:
    print("Connection:", conn.execute("SELECT current_database(), current_user, current_schema()").fetchone())

    print("Schema creation permission:", conn.execute("SELECT has_schema_privilege(current_user, %s, %s)", ("skillpulse", "CREATE")).fetchone()[0])

    print("Application tables:", conn.execute("SELECT COUNT(*) FROM pg_tables WHERE schemaname = %s", ("skillpulse",)).fetchone()[0])

    print("Database authentication: OK")
'
```

Expected result:

```text
Connection: ('skillpulse', 'skillpulse_app', 'skillpulse')
Schema creation permission: True
Application tables: 0
Database authentication: OK
```

**The application table count must be zero** because we have not migrated the existing database records yet.

## Step 7.13 — Configure Temporary Migration Security Rules

Before connecting the two virtual networks, we should configure their Network Security Groups (NSGs).

We want to temporarily permit only the database migration traffic from the existing VM while restricting other cross-environment connections.

![Step 7.13 — Configure Temporary Migration Security Rules — reference image (original page 280)](../images/app-service-migration/page-280-image-01.png)

### Step 7.13.1 — Define migration network variables

In Windows PowerShell:

```powershell
$sourceRg = "rg-skillpulse-dev"
$prodRg = "rg-skillpulse-production"

$sourceNsg = "nsg-skillpulse-dev"
$prodDbNsg = "nsg-db-skillpulse-production"
$prodAppNsg = "nsg-app-skillpulse-production"

$sourceVmIp = "10.0.1.10/32"
$sourceVnetCidr = "10.0.0.0/16"
$prodVnetCidr = "10.40.0.0/16"
$prodDbSubnet = "10.40.2.0/24"
```

**Why?**

Defining these variables makes the migration commands easier to understand and reduces the risk of targeting the wrong environment.

### Step 7.13.2 — Verify existing NSG rules

```powershell
az network nsg rule list `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --output table

az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodDbNsg `
    --output table

az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodAppNsg `
    --output table
```

**Why?**

We must ensure that our temporary security rule priorities do not conflict with the existing Terraform-managed rules.

The following priorities must be available in their respective NSGs before continuing:

| **NSG** | **Temporary rule priorities** |
| --- | --- |
| Existing VM NSG | 150, 160, 170 |
| Production database NSG | 150 |
| Production App Service NSG | 150 |

### Step 7.13.3 — Allow the existing VM to access production PostgreSQL

```powershell
az network nsg rule create `
    --resource-group $prodRg `
    --nsg-name $prodDbNsg `
    --name AllowTemporaryDatabaseMigration `
    --priority 150 `
    --direction Inbound `
    --access Allow `
    --protocol Tcp `
    --source-address-prefixes $sourceVmIp `
    --source-port-ranges '*' `
    --destination-address-prefixes $prodDbSubnet `
    --destination-port-ranges 5432 `
    --output none
```

**Why?**

Only the existing VM's private IP is permitted to initiate PostgreSQL connections through this temporary rule.

The database remains private, and no public database access is enabled.

### Step 7.13.4 — Restrict outbound traffic from the existing VM

First, allow the migration traffic:

```powershell
az network nsg rule create `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --name AllowTemporaryProductionPostgreSQL `
    --priority 150 `
    --direction Outbound `
    --access Allow `
    --protocol Tcp `
    --source-address-prefixes $sourceVmIp `
    --source-port-ranges '*' `
    --destination-address-prefixes $prodDbSubnet `
    --destination-port-ranges 5432 `
    --output none
```

Then block other outbound traffic to the production VNet:

```powershell
az network nsg rule create `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --name DenyOtherTemporaryProductionTraffic `
    --priority 160 `
    --direction Outbound `
    --access Deny `
    --protocol '*' `
    --source-address-prefixes '*' `
    --source-port-ranges '*' `
    --destination-address-prefixes $prodVnetCidr `
    --destination-port-ranges '*' `
    --output none
```

**Why?**

The existing VM needs access to production PostgreSQL, but it does not need access to production Key Vault, App Service or other resources.

### Step 7.13.5 — Restrict connections in the opposite direction

Block new inbound connections from production to the existing VM subnet:

```powershell
az network nsg rule create `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --name DenyTemporaryProductionInbound `
    --priority 170 `
    --direction Inbound `
    --access Deny `
    --protocol '*' `
    --source-address-prefixes $prodVnetCidr `
    --source-port-ranges '*' `
    --destination-address-prefixes '*' `
    --destination-port-ranges '*' `
    --output none
```

Prevent production App Service from accessing the existing VM environment:

```powershell
az network nsg rule create `
    --resource-group $prodRg `
    --nsg-name $prodAppNsg `
    --name DenyTemporarySourceEnvironment `
    --priority 150 `
    --direction Outbound `
    --access Deny `
    --protocol '*' `
    --source-address-prefixes '*' `
    --source-port-ranges '*' `
    --destination-address-prefixes $sourceVnetCidr `
    --destination-port-ranges '*' `
    --output none
```

**Why?**

Production App Service should continue using only its own database and private services. The temporary network connection is for migration, not normal application operation.

### Step 7.13.6 — Verify the temporary rules

```powershell
az network nsg rule list `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --query "[?contains(name, 'Temporary')].{Name:name,Priority:priority,Direction:direction,Access:access}" `
    --output table

az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodDbNsg `
    --query "[?contains(name, 'Temporary')].{Name:name,Priority:priority,Direction:direction,Access:access}" `
    --output table

az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodAppNsg `
    --query "[?contains(name, 'Temporary')].{Name:name,Priority:priority,Direction:direction,Access:access}" `
    --output table
```

Expected total: **five temporary security rules**.

## Step 7.14 — Establish Temporary VNet Peering and Private DNS Resolution

We will now establish the private network connection needed for database migration.

![Step 7.14 — Establish Temporary VNet Peering and Private DNS Resolution — reference image (original page 285)](../images/app-service-migration/page-285-image-01.png)

### Step 7.14.1 — Retrieve the virtual network resource IDs

Continue in Windows PowerShell.

```powershell
$sourceVnet = "vnet-skillpulse-dev"
$prodVnet = "vnet-skillpulse-production"

$sourceVnetId = az network vnet show `
    --resource-group $sourceRg `
    --name $sourceVnet `
    --query id `
    --output tsv

$prodVnetId = az network vnet show `
    --resource-group $prodRg `
    --name $prodVnet `
    --query id `
    --output tsv
```

**Why?**

Azure uses resource IDs to identify the virtual networks when creating a peering connection.

### Step 7.14.2 — Create VNet peering

Create the connection from the existing VM environment to production:

```powershell
az network vnet peering create `
    --resource-group $sourceRg `
    --vnet-name $sourceVnet `
    --name peer-temporary-source-to-production `
    --remote-vnet $prodVnetId `
    --allow-vnet-access true `
    --allow-forwarded-traffic false `
    --allow-gateway-transit false `
    --use-remote-gateways false `
    --output none
```

Create the corresponding connection from production to the existing environment:

```powershell
az network vnet peering create `
    --resource-group $prodRg `
    --vnet-name $prodVnet `
    --name peer-temporary-production-to-source `
    --remote-vnet $sourceVnetId `
    --allow-vnet-access true `
    --allow-forwarded-traffic false `
    --allow-gateway-transit false `
    --use-remote-gateways false `
    --output none
```

**Why?**

Azure VNet peering requires a peering configuration on both virtual networks to establish connectivity.

### Step 7.14.3 — Verify VNet peering

```powershell
az network vnet peering list `
    --resource-group $sourceRg `
    --vnet-name $sourceVnet `
    --query "[].{Name:name,State:peeringState}" `
    --output table

az network vnet peering list `
    --resource-group $prodRg `
    --vnet-name $prodVnet `
    --query "[].{Name:name,State:peeringState}" `
    --output table
```

Expected result:

| **Peering** | **State** |
| --- | --- |
| `peer-temporary-source-to-production` | Connected |
| `peer-temporary-production-to-source` | Connected |

### Step 7.14.4 — Create a temporary Private DNS link

```powershell
$prodDnsZone = terraform output -raw postgres_private_dns_zone

az network private-dns link vnet create `
    --resource-group $prodRg `
    --zone-name $prodDnsZone `
    --name link-temporary-source-migration `
    --virtual-network $sourceVnetId `
    --registration-enabled false `
    --output none
```

**Why?**

VNet peering provides network connectivity, but it does not automatically provide access to the other network's private DNS zone.

The temporary DNS link allows the existing VM to resolve the production PostgreSQL hostname to its private IP address.

We do not need to link the production Key Vault DNS zone.

### Step 7.14.5 — Verify the Private DNS link

```powershell
az network private-dns link vnet list `
    --resource-group $prodRg `
    --zone-name $prodDnsZone `
    --query "[].{Name:name,State:virtualNetworkLinkState,Registration:registrationEnabled}" `
    --output table
```

Expected result:

| **Link** | **State** | **Registration** |
| --- | --- | --- |
| `link-skillpulse-postgres-production` | Completed | False |
| `link-temporary-source-migration` | Completed | False |

### Step 7.14.6 — Test DNS resolution from the existing VM

Return to the existing Ubuntu VM's SSH terminal.

```bash
getent ahostsv4 pg-sp-production-67eb19668882.postgres.database.azure.com
```

Expected result: a private IP address within the production PostgreSQL subnet, `10.40.2.0/24`.

**Why?**

This confirms that the existing VM can resolve the production database hostname using Azure Private DNS.

### Step 7.14.7 — Test the production database connection from the existing VM

```bash
psql "host=pg-sp-production-67eb19668882.postgres.database.azure.com port=5432 dbname=skillpulse user=skillpulse_admin sslmode=verify-full sslrootcert=/etc/ssl/certs/ca-certificates.crt connect_timeout=10" -W -X
```

Enter your **Production PostgreSQL administrator password**.

Inside PostgreSQL, run:

```sql
SELECT
    inet_server_addr() AS server_ip,
    current_database() AS database,
    current_user AS connected_user;
```

Then verify that the administrator can assume the application role:

```sql
SET ROLE skillpulse_app;

SELECT
    current_user,
    has_schema_privilege(
        current_user,
        'skillpulse',
        'CREATE'
    ) AS schema_create_permission;

RESET ROLE;
```

Expected result:

| **current_user** | **schema_create_permission** |
| --- | --- |
| skillpulse_app | t |

Exit PostgreSQL:

```sql
\q
```

## Step 7.15 — Create a Pre-Migration Database Backup

Before stopping the existing website, we will create an initial backup and verify that PostgreSQL can export the existing application database successfully.

### Step 7.15.1 — Create a secure backup directory

Continue inside the existing Ubuntu VM.

```bash
umask 077

backupDir="$HOME/skillpulse-migration"

mkdir -p "$backupDir"
chmod 700 "$backupDir"

ls -ld "$backupDir"
```

**Why?**

The database backup may contain personal information, password hashes and session records. We must restrict access to the backup files and keep them outside Git.

### Step 7.15.2 — Export the existing database

```bash
preCutoverDump="$backupDir/skillpulse-precutover-$(date -u +%Y%m%dT%H%M%SZ).dump"

pg_dump \
    --dbname="host=pg-sp-dev-12a66522db31.postgres.database.azure.com port=5432 dbname=skillpulse user=skillpulse_admin sslmode=verify-full sslrootcert=/etc/ssl/certs/ca-certificates.crt connect_timeout=10" \
    --role=skillpulse_app \
    --schema=skillpulse \
    --format=custom \
    --file="$preCutoverDump" \
    --password
```

Enter your **original PostgreSQL administrator password**.

**Why?**

| **Parameter** | **Purpose** |
| --- | --- |
| `--role=skillpulse_app` | Export using the application database role |
| `--schema=skillpulse` | Export only the application schema |
| `--format=custom` | Create a compressed archive suitable for `pg_restore` |
| `--file` | Save the backup to the protected directory |
| `--password` | Prompt securely for authentication |

PostgreSQL can create a consistent database backup while the application is still running.

#### tep 7.15.3 — Verify the backup file

```bash
ls -lh "$preCutoverDump"

sha256sum "$preCutoverDump"
```

**Why?**

We need to confirm that the backup file exists and record its SHA-256 checksum for integrity verification.

### Step 7.15.4 — Inspect the backup contents

```bash
pg_restore --list "$preCutoverDump"
```

You should see entries for:

- Application schema
- All 12 application tables
- Table data
- Sequences
- Primary keys
- Foreign keys
- Indexes and other constraints

This command displays the archive's table of contents, not actual user records.

### Step 7.15.5 — Verify that the archive is readable

```bash
pg_restore --file=/dev/null "$preCutoverDump" && echo "Backup archive readable: OK"
```

Expected result:

```text
Backup archive readable: OK
```

**Why?**

This checks that PostgreSQL can read the archive and generate its restoration SQL without modifying any database.

## Step 7.16 — Perform the Final Database Migration

We are now ready to migrate the existing SkillPulse database into production.

**From Step 7.16.2 onward, the original SkillPulse website will be temporarily offline.** We will leave its VM and PostgreSQL server running.

### Step 7.16.1 — Define the database connections

Inside the existing Ubuntu VM:

```bash
sourceConn="host=pg-sp-dev-12a66522db31.postgres.database.azure.com port=5432 dbname=skillpulse user=skillpulse_admin sslmode=verify-full sslrootcert=/etc/ssl/certs/ca-certificates.crt connect_timeout=10"

prodConn="host=pg-sp-production-67eb19668882.postgres.database.azure.com port=5432 dbname=skillpulse user=skillpulse_admin sslmode=verify-full sslrootcert=/etc/ssl/certs/ca-certificates.crt connect_timeout=10"

backupDir="$HOME/skillpulse-migration"

umask 077
```

**Why?**

Keeping the source and destination connection configurations separate reduces the risk of accidentally restoring to the wrong database. Neither variable contains a password.

### Step 7.16.2 — Stop the Existing Application Container

```bash
sudo docker stop --timeout 30 skillpulse-app
```

Verify the container status:

```bash
sudo docker inspect \
    --format '{{.Name}}: {{.State.Status}}' \
    skillpulse-app
```

Expected result:

```text
/skillpulse-app: exited
```

**Why?**

- Allow the application up to 30 seconds to shut down gracefully.
- Prevent new database writes during migration.
- Preserve the existing container for recovery if required.

### Step 7.16.3 — Verify that the source application has disconnected

```bash
psql "$sourceConn" -W -X -c "SELECT COUNT(*) AS application_connections FROM pg_stat_activity WHERE datname = 'skillpulse' AND usename = 'skillpulse_app';"
```

Enter the original PostgreSQL administrator password.

Expected result:

```text
 application_connections
-------------------------
                       0
```

**Why?**

This verifies that there are no remaining database connections using the application's database account before we create the final backup.

Proceed only when the application connection count is zero.

### Step 7.16.4 — Record the source table counts

```bash
psql "$sourceConn" -W -X -qAt -F '|' -v ON_ERROR_STOP=1 <<'SQL' > "$backupDir/source-counts.txt"
SELECT format(
    'SELECT %L, COUNT(*) FROM %I.%I',
    tablename,
    schemaname,
    tablename
)
FROM pg_tables
WHERE schemaname = 'skillpulse'
ORDER BY tablename
\gexec
SQL
```

Display the results:

```bash
cat "$backupDir/source-counts.txt"
```

**Why?**

We need a baseline of the exact number of records in each source table so that we can verify the production database after restoration.

There should be 12 table entries.

### Step 7.16.5 — Create the final database backup

```bash
finalDump="$backupDir/skillpulse-final-$(date -u +%Y%m%dT%H%M%SZ).dump"

pg_dump \
    --dbname="$sourceConn" \
    --role=skillpulse_app \
    --schema=skillpulse \
    --format=custom \
    --file="$finalDump" \
    --password
```

Enter the original PostgreSQL administrator password.

Verify the backup:

```bash
ls -lh "$finalDump"

sha256sum "$finalDump"

pg_restore --file=/dev/null "$finalDump" && echo "Final backup readable: OK"
```

Expected result:

```text
Final backup readable: OK
```

**Why?**

Unlike the pre-migration backup, this final backup is created after stopping the application. It captures the latest committed records without ongoing application writes.

### Step 7.16.6 — Prepare the restoration contents

```bash
restoreList="$backupDir/skillpulse-restore.list"

pg_restore --list "$finalDump" > "$restoreList"
```

Exclude the existing schema creation entry:

```bash
sed -i -E '/^[0-9]+;.* SCHEMA - skillpulse skillpulse_admin$/s/^/;/' "$restoreList"
```

Verify the excluded entry:

```text
grep -E '^;[0-9]+;.* SCHEMA - skillpulse skillpulse_admin$' "$restoreList"
```

Expected result, based on the previous backup:

```text
;6; 2615 24773 SCHEMA - skillpulse skillpulse_admin
```

The numerical identifiers may differ. There must be exactly one excluded schema creation entry.

**Why?**

We have already created the production `skillpulse` schema in Step 7.12. Therefore, we do not want `pg_restore` to create that schema again.

PostgreSQL supports selectively excluding archive entries by commenting them out in a restoration list.

All application tables, table data, sequences, indexes and constraints remain included.

### Step 7.16.7 — Restore the database into production

```bash
pg_restore \
    --dbname="$prodConn" \
    --role=skillpulse_app \
    --use-list="$restoreList" \
    --no-owner \
    --no-privileges \
    --single-transaction \
    --exit-on-error \
    --verbose \
    --password \
    "$finalDump" && echo "Production database restoration: SUCCESS"
```

Enter your **new production PostgreSQL administrator password**.

#### Why do we use these parameters?

| **Parameter** | **Purpose** |
| --- | --- |
| `--role=skillpulse_app` | Restore tables under the application user |
| `--use-list` | Skip the pre-existing schema creation |
| `--no-owner` | Let the application role own the restored objects |
| `--no-privileges` | Preserve the permissions configured independently in production |
| `--single-transaction` | Perform the restoration within one transaction |
| `--exit-on-error` | Stop immediately if the restoration encounters an error |

The single-transaction option prevents a partially completed restore from being committed.

Expected final result:

```text
Production database restoration: SUCCESS
```

### Step 7.16.8 — Compare source and production table counts

```bash
psql "$prodConn" -W -X -qAt -F '|' -v ON_ERROR_STOP=1 <<'SQL' > "$backupDir/production-counts.txt"
SELECT format(
    'SELECT %L, COUNT(*) FROM %I.%I',
    tablename,
    schemaname,
    tablename
)
FROM pg_tables
WHERE schemaname = 'skillpulse'
ORDER BY tablename
\gexec
SQL
```

Enter the production PostgreSQL administrator password.

Display the restored record counts:

```bash
cat "$backupDir/production-counts.txt"
```

Compare the two files:

```bash
diff -u \
    "$backupDir/source-counts.txt" \
    "$backupDir/production-counts.txt" \
    && echo "All source and production table counts match."
```

Expected result:

```text
All source and production table counts match.
```

**Why?**

Matching record counts provide an initial verification that records from all 12 source tables have been restored into production. We will also verify permissions and application functionality before declaring the migration complete.

#### Migration status after this step

| **Environment** | **Application** | **Database** |
| --- | --- | --- |
| Original VM | Stopped | Running — preserved |
| Adam DEV | Running | Unchanged |
| Production | Bootstrap mode | Restored |

Keep the original application container stopped to prevent the old and new databases from diverging.

## Step 7.17 — Verify the Restored Production Database

We will now verify the restored database directly from the production App Service using its own application credentials.

### Step 7.17.1 — Verify application access, ownership and audit integrity

Return to your production App Service container shell.

```bash
python - <<'PY'
import database as db

with db.connect() as conn:

    print("Connection:", dict(conn.execute(
        "SELECT current_database() AS db, current_user AS db_user, current_schema() AS schema"
    ).fetchone()))

    tables = conn.execute(
        "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = ?",
        ("skillpulse",)
    ).fetchall()

    sequences = conn.execute(
        "SELECT sequencename, sequenceowner FROM pg_sequences WHERE schemaname = ?",
        ("skillpulse",)
    ).fetchall()

    print("Application tables:", len(tables))
    print("All tables owned by application user:",
          all(t["tableowner"] == "skillpulse_app" for t in tables))

    print("Application sequences:", len(sequences))
    print("All sequences owned by application user:",
          all(s["sequenceowner"] == "skillpulse_app" for s in sequences))

    print("User accounts:", conn.execute(
        "SELECT COUNT(*) AS total FROM users"
    ).fetchone()["total"])

    print("Active administrator accounts:", conn.execute(
        "SELECT COUNT(*) AS total FROM users WHERE role = ? AND status = ?",
        ("admin", "active")
    ).fetchone()["total"])

    report = db.audit_report(conn)

    print("Audit log entries:", report["total_entries"])
    print("Audit hash chain verified:", report["chain_verified"])
PY
```

Expected results:

| **Verification** | **Expected value** |
| --- | --- |
| Database | skillpulse |
| Database user | skillpulse_app |
| Schema | skillpulse |
| Application tables | 12 |
| All tables owned by application user | True |
| Application sequences | 10 |
| All sequences owned by application user | True |
| User accounts | 7 |
| Active administrator accounts | At least 1 |
| Audit log entries | 134 |
| Audit hash chain verified | True |

**Why?**

Matching record counts alone are not sufficient to verify a successful migration.

This additional test confirms:

- App Service can retrieve its database password from production Key Vault.
- The production application user can access the migrated data.
- Tables and sequences have the correct ownership.
- Existing administrator accounts have been preserved.
- SkillPulse's hash-linked audit trail remains intact.

I checked our repository's `database.py` and confirmed that it already contains an `audit_report()` function that verifies the audit hash chain. We can reuse this functionality rather than designing a separate verification tool.

## Step 7.18 — Remove Temporary Migration Networking

Proceed with this step after the verification in Step 7.17 passes.

The database migration no longer requires communication between the original VM environment and production. We will restore our fully isolated architecture.

### Step 7.18.1 — Remove temporary database access

In Windows PowerShell:

```powershell
az network nsg rule delete `
    --resource-group $prodRg `
    --nsg-name $prodDbNsg `
    --name AllowTemporaryDatabaseMigration `
    --output none
```

**Why?**

The existing VM no longer needs permission to access production PostgreSQL.

### Step 7.18.2 — Remove the temporary Private DNS link

```powershell
az network private-dns link vnet delete `
    --resource-group $prodRg `
    --zone-name $prodDnsZone `
    --name link-temporary-source-migration `
    --yes `
    --output none
```

**Why?**

The existing VM no longer needs to resolve the production PostgreSQL private DNS records.

The permanent production DNS link will remain unchanged.

### Step 7.18.3 — Remove temporary VNet peering

```powershell
az network vnet peering delete `
    --resource-group $sourceRg `
    --vnet-name $sourceVnet `
    --name peer-temporary-source-to-production `
    --output none
```

Check whether the corresponding production-side peering still exists, and remove it if present:

```powershell
$remainingPeering = az network vnet peering list `
    --resource-group $prodRg `
    --vnet-name $prodVnet `
    --query "[?name=='peer-temporary-production-to-source'].name" `
    --output tsv

if ($remainingPeering) {
    az network vnet peering delete `
        --resource-group $prodRg `
        --vnet-name $prodVnet `
        --name peer-temporary-production-to-source `
        --output none
}
```

**Why?**

Removing the peering eliminates the temporary private network connection between the two environments.

### Step 7.18.4 — Remove the remaining temporary NSG rules

```powershell
az network nsg rule delete `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --name AllowTemporaryProductionPostgreSQL `
    --output none

az network nsg rule delete `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --name DenyOtherTemporaryProductionTraffic `
    --output none

az network nsg rule delete `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --name DenyTemporaryProductionInbound `
    --output none

az network nsg rule delete `
    --resource-group $prodRg `
    --nsg-name $prodAppNsg `
    --name DenyTemporarySourceEnvironment `
    --output none
```

**Why?**

These four rules are no longer necessary after the peering is removed. We want the infrastructure to return to its original Terraform-managed configuration.

### Step 7.18.5 — Verify network isolation

```powershell
az network vnet peering list `
    --resource-group $sourceRg `
    --vnet-name $sourceVnet `
    --output json

az network vnet peering list `
    --resource-group $prodRg `
    --vnet-name $prodVnet `
    --output json
```

Expected result for both:

```text
[]
```

Verify the production PostgreSQL DNS links:

```powershell
az network private-dns link vnet list `
    --resource-group $prodRg `
    --zone-name $prodDnsZone `
    --query "[].{Name:name,State:virtualNetworkLinkState}" `
    --output table
```

Expected result:

```text
Name                                  State
------------------------------------  ---------
link-skillpulse-postgres-production   Completed
```

## Step 7.19 — Prepare Production Website Activation

We are now ready to switch production App Service from bootstrap mode to normal SkillPulse application mode.

![Step 7.19 — Prepare Production Website Activation — reference image (original page 308)](../images/app-service-migration/page-308-image-01.png)

### Step 7.19.1 — Confirm migration verification

Before activating the website, ensure that all checks in Step 7.17 passed.

### Step 7.19.2 — Verify that all temporary NSG rules have been removed

In Windows PowerShell:

```powershell
az network nsg rule list `
    --resource-group $sourceRg `
    --nsg-name $sourceNsg `
    --query "length([?contains(name, 'Temporary')])" `
    --output tsv

az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodDbNsg `
    --query "length([?contains(name, 'Temporary')])" `
    --output tsv

az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodAppNsg `
    --query "length([?contains(name, 'Temporary')])" `
    --output tsv
```

Expected result:

```text
0
0
0
```

**Why?**

We need to confirm that all temporary migration security rules have been removed before resuming Terraform management.

### Step 7.19.3 — Update the production Terraform variables

Open the production configuration file:

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

notepad production.tfvars
```

Change:

```hcl
app_bootstrap_mode = true
```

To:

```hcl
app_bootstrap_mode = false
```

Ensure the following settings remain unchanged:

```hcl
app_service_sku    = "B1"
app_image          = "skillpulse:active"
app_enabled        = true
app_bootstrap_mode = false
app_public_url     = null

github_cd_enabled  = false
```

**Why?**

Disabling bootstrap mode instructs Terraform to:

- Remove the temporary Python HTTP server startup command.
- Start SkillPulse using its Dockerfile command.
- Allow public HTTPS access.
- Change the health check path to `/api/health`.

We will enable production GitHub Actions deployment separately after verifying the website.

### Step 7.19.4 — Format and validate Terraform

```powershell
terraform fmt

terraform validate
```

Expected result:

```text
Success! The configuration is valid.
```

### Step 7.19.5 — Generate the production activation plan

```powershell
$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform plan `
        -input=false `
        -var-file="production.tfvars" `
        -out="production-activate.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform plan failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Expected App Service changes:

| **Configuration** | **Before** | **After** |
| --- | --- | --- |
| Bootstrap mode | True | False |
| Startup command | Python HTTP server | Default Docker command |
| Public access restriction | Deny | Allow |
| Health check path | `/` | `/api/health` |

Expected plan:

```text
Plan: 0 to add, 2 to change, 0 to destroy.
```

The second change may be the recurring App Service diagnostic setting update.

**No PostgreSQL server, database, Key Vault or ACR resources should be replaced or destroyed.**

## Step 7.20 — Activate the Production SkillPulse Website

### Step 7.20.1 — Complete the final verification

verify the remaining NSG:

```powershell
az network nsg rule list `
    --resource-group $prodRg `
    --nsg-name $prodAppNsg `
    --query "length([?contains(name, 'Temporary')])" `
    --output tsv
```

Expected result:

```text
0
```

Once both checks are confirmed, continue with the reviewed Terraform plan.

### Step 7.20.2 — Apply the production activation plan

```powershell
cd D:\Projects\SkillPulse_SG_Production\infra\terraform\app-service

$securePassword = Read-Host "Enter Production PostgreSQL admin password" -AsSecureString

try {
    $env:TF_VAR_postgres_admin_password = [System.Net.NetworkCredential]::new("", $securePassword).Password

    terraform apply -input=false "production-activate.tfplan"

    if ($LASTEXITCODE -ne 0) {
        throw "Terraform apply failed."
    }
}
finally {
    Remove-Item Env:TF_VAR_postgres_admin_password -ErrorAction SilentlyContinue
    $securePassword.Dispose()
    Remove-Variable securePassword
}
```

Expected result:

```text
Apply complete! Resources: 0 added, 2 changed, 0 destroyed.
```

**Why?**

This switches App Service from bootstrap mode to the normal SkillPulse application without rebuilding the infrastructure or replacing the migrated database.

### Step 7.20.3 — Verify production App Service configuration

```powershell
$rg = terraform output -raw resource_group_name
$app = terraform output -raw app_service_name

az webapp config show `
    --name $app `
    --resource-group $rg `
    --query "{Image:linuxFxVersion,MainAccess:ipSecurityRestrictionsDefaultAction,ManagedIdentityPull:acrUseManagedIdentityCreds,StartupCommand:appCommandLine,HealthCheck:healthCheckPath}" `
    --output json
```

Expected configuration:

| **Property** | **Expected value** |
| --- | --- |
| Image | `DOCKER\\|acrspproduction67eb19668882.azurecr.io/skillpulse:active` |
| MainAccess | Allow |
| ManagedIdentityPull | True |
| StartupCommand | Empty or null |
| HealthCheck | `/api/health` |

### Step 7.20.4 — Verify application health

```powershell
$appUrl = terraform output -raw app_service_url

Invoke-RestMethod -Uri "$appUrl/api/health"
```

Expected result:

```text
status version database
------ ------- --------
ok     3.2     postgresql
```

**Why?**

The health check confirms that SkillPulse is running and communicating with its production PostgreSQL database.

### Step 7.20.5 — Open the production website

```powershell
Start-Process $appUrl
```

Production URL:

[https://app-skillpulse-production-67eb19668882.azurewebsites.net](https://app-skillpulse-production-67eb19668882.azurewebsites.net)

Log in using your **existing SkillPulse administrator email and password from the original VM-hosted website**.

---

[← Previous: Step 7](step-07a-production-infrastructure.md) | [Table of Contents](README.md) | [Next: Step 8 →](step-08-production-cicd.md)
