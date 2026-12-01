# SkillPulse SG 3.1 — PostgreSQL + Azure Key Vault

Career & Skills Development Platform — Generation Singapore Cloud Support & DevOps capstone edition.

This is a runnable refactor of the supplied `skill_pulse.zip`, not a static prototype. It retains the original deterministic matching, resume skill scanner, event bus, QR generator and sample job/course catalogue. Authentication, persistence and UI were redesigned in 2.0. Version 3.0 adds PostgreSQL support while retaining the UI and business features. Version 3.1 adds explicit Azure mode, system-assigned Managed Identity, Key Vault password retrieval and mandatory verified database TLS. The original project and previous database volumes are untouched.

## Quick start (Windows, macOS, Linux)

Install Python 3.10+ (3.12 recommended). Direct Python without a database URL still uses SQLite for backwards compatibility; PostgreSQL uses the psycopg driver in `requirements.txt`. Docker Compose now defaults to PostgreSQL 16. Open a terminal in this directory.

```sh
python app.py --demo
python app.py
```

The first command prompts you to choose a password of at least 12 characters and creates four fictional, pre-approved accounts and sample listings. Run it once per fresh database. The second starts the local server. Open **http://127.0.0.1:8080/** in your browser. If your system calls Python `python3` or `py`, substitute that command.

| Account | Email |
|---|---|
| Job seeker | `candidate@demo.skillpulse.test` |
| Training provider | `vendor@demo.skillpulse.test` |
| Employer | `employer@demo.skillpulse.test` |
| Administrator | `admin@demo.skillpulse.test` |

All four demo accounts use the password **you chose** during setup. Never use the demo database for a public or production environment. Use synthetic resumes and fictional data only in the demonstration.

### Fresh installation without demo data

```sh
python app.py --db data/clean.db --create-admin admin@example.com
python app.py --db data/clean.db
```

The admin password is entered interactively. Public registrations can create only candidate, vendor or employer accounts. Candidates become active immediately. Business accounts require admin approval via **Users**. Administrator accounts are provisioned through the CLI, not public registration. An empty database has no job/course listings until business accounts publish them.

The older pre-2.0 SQLite schema is incompatible. Version 2.0 SQLite files remain usable in the compatibility mode, but existing SQLite records are **not migrated** automatically to PostgreSQL. The Compose upgrade initializes a separate database volume; leave the previous volume intact.

## Features and demo flow

1. Employer: sign in, publish a job specifying required skills, salary, location and work mode. Create a corporate training RFQ.
2. Training provider: publish a course specifying skills, price and seats, then submit a quote on the RFQ.
3. Job seeker: update profile or upload a resume, inspect job-match breakdown and missing skills, view recommended training and estimated fees. Set a job alert. Apply to a job and request a course booking with explicit consent.
4. Employer: review applicants to own jobs, update status, inspect supplier quotes and browse anonymised opted-in talent profiles.
5. Training provider: confirm or waitlist bookings for own courses. Confirmation updates remaining seats atomically.
6. Job seeker: review applications, booking status and notifications. Profile includes self-reported subsidy calculator inputs and QR sharing.
7. Administrator: approve/disable accounts, see platform counts and inspect hash-chained audit entries.

The UI uses a responsive sidebar (horizontal navigation on narrow screens), light/dark mode, account-specific menus, forms with validation and in-app feedback. English is used throughout to support the capstone presentation.

## Architecture

```text
Browser (HTML/CSS/vanilla JavaScript)
   | same-origin JSON API + HttpOnly session cookie
Python threaded HTTP server (app.py)
   | account status + role + ownership checks
   |-- matcher.py: explainable matching and fee estimates
   |-- resume_parser.py: skill extraction and limited PII masking
   |-- event_bus.py: SSE refresh signals
   |-- qr_generator.py: QR sharing
   `-- database.py: PostgreSQL (default Compose), SQLite compatibility, accounts and business records
```

Scoring: 75 points weighted skills, 15 salary fit, 10 location/work-mode fit. The old five-point identity/residency verification component has been removed and reassigned to skill alignment. Self-declared skills have a confidence multiplier of 0.75, scanned skills 0.90; the app does not certify credentials. Recommended training gains are projections, not a guarantee. Residency, age and credit balance are self-reported only and used solely for illustrative fee estimates. No official government eligibility, credential, payment or employment verification is performed.

## Access controls

| Capability | Candidate | Employer | Vendor | Admin |
|---|---|---|---|---|
| Own profile & notifications | Yes | Yes | Yes | Yes |
| Match jobs, apply, book courses, alerts | Yes | No | No | No |
| Publish jobs, review own applicants | No | Yes | No | No |
| Opt-in anonymised talent pool | No | Yes | No | No |
| Create RFQs, view own RFQ quotes | No | Yes | No | No |
| Publish courses, manage own bookings | No | No | Yes | No |
| Quote on RFQs, view own quotes | No | No | Yes | No |
| Approve/disable accounts, audit logs | No | No | No | Yes |

Controls are enforced in the server, not just the UI. Passwords are PBKDF2-HMAC-SHA256 hashed with random salts and 600,000 iterations. Session tokens are random, hashed at rest, expire after eight hours, and are revoked on logout or account status changes. State-changing requests require a custom header and JSON; cookies are HttpOnly and SameSite=Strict. Set `SKILLPULSE_SECURE_COOKIE=1` when deploying behind HTTPS. Login/registration rate limiting is in-process and IP-based. No CORS is enabled. User input is escaped when rendered into HTML. A hash chain makes audit changes detectable but is not an immutable or externally anchored ledger.

## Docker (recommended PostgreSQL local development)

From the project folder on Windows PowerShell, stop the old stack first (`docker compose down`, **without -v**, before replacing the files). Keep the existing repository and SQLite volumes. Copy `.env.example` to `.env` if there is no `.env` yet, then set `POSTGRES_PASSWORD` to a long random alphanumeric password. The `.env` file is ignored by Git. For a fresh `.env` you may generate a random password instead:

```powershell
if (-not (Test-Path .env)) { "POSTGRES_PASSWORD=$([guid]::NewGuid().ToString('N'))$([guid]::NewGuid().ToString('N'))" | Set-Content -Encoding ascii .env }
docker compose up --build -d --wait
docker compose ps
Invoke-RestMethod -Uri http://localhost:8080/api/health
# Only for a fresh, empty database; skip on upgrade from 3.0:
docker compose exec app python app.py --demo
```

If `.env` already exists, add `POSTGRES_PASSWORD` without changing existing values or deleting anything. Use letters/digits for the Compose database password (it is embedded in a URL); do not change it after the PostgreSQL volume initializes unless you also rotate it in PostgreSQL. The application has a separate interactive password for demo accounts. `db` is not published to the host. `skillpulse-postgres` persists the PostgreSQL data. `docker compose down` retains volumes; do not use `down -v` on your local stack. The previous `skillpulse-data` SQLite volume is no longer mounted and is retained separately. There is no automatic data migration. Start with synthetic demo records or create a fresh administrator (`docker compose exec app python app.py --create-admin admin@example.com`).

Open http://localhost:8080/. Health API must report `version: 3.1` and `database: postgresql`. To verify SQL directly: `docker compose exec db psql -U skillpulse -d skillpulse -c "SELECT role, count(*) FROM users GROUP BY role;"`.

### Direct Python with PostgreSQL

Install `python -m pip install -r requirements.txt`, set the `SKILLPULSE_DATABASE_URL` environment variable to a PostgreSQL connection URL, then use the usual CLI commands. For remote servers configure TLS with certificate verification. Do not pass secrets on command lines or commit them. In local mode only, `--db` overrides the configured destination. Without a URL the local direct Python server falls back to SQLite. In Azure mode the URL and path overrides are rejected, so the application cannot fall back to a local database.

### Upgrade from 3.0 to 3.1 (existing PostgreSQL volume)

On a clean feature branch, stop the old application if necessary, copy the update files over the existing project, leave `.env` and the PostgreSQL named volume untouched, then run `docker compose up --build -d --wait`. Do not use `down -v` and do not reseed demo users. Confirm `/api/health` returns `3.1` and `postgresql`, and check the existing users. No schema or UI changes are needed.

## Tests

```sh
python -m unittest discover -s tests -v
node --check static/app.js
```

The default suite checks SQLite compatibility plus offline Key Vault/Managed Identity mocks and fail-closed configuration tests. Set `SKILLPULSE_TEST_DATABASE_URL` to a **dedicated empty disposable PostgreSQL database** to run the same HTTP integration tests against PostgreSQL. Never point integration tests at development or production records: the tests create and mutate demo accounts. GitHub Actions provisions a disposable PostgreSQL service and runs both suites, builds the Compose stack and checks PostgreSQL health. PostgreSQL verification is pending until CI runs successfully.

## Cloud deployment

See [Azure deployment notes](infra/AZURE-DEPLOYMENT.md). Azure mode obtains the application database password from Key Vault via system-assigned Managed Identity, keeps it only in process memory, uses `sslmode=verify-full`, and rejects a configured database URL or local password. Configure the nonsecret `.env.azure.example` template separately from local `.env`. Cloud resources, Terraform and CD have not yet been provisioned. The server uses a transaction-scoped advisory lock for PostgreSQL writes to preserve consistent booking counts and audit-chain order; this intentionally limits write concurrency for a small capstone. JSON payloads remain text for compatibility and are cast to JSONB in PostgreSQL queries.

## Limitations / verification status

- Version 3.1 Python compilation, JavaScript syntax, 7 SQLite HTTP regression tests and 9 offline security tests passed in the development environment. PostgreSQL driver/server, Azure SDK and Docker were unavailable here; actual 3.1 PostgreSQL integration, Compose build, GitHub CI, live Azure identity/TLS and browser click-through remain pending.
- Version 3.0 local Compose, PostgreSQL health, 11 tables and four roles were verified by the user; PR #1 was merged. Version 3.1 has not yet run on the user’s PC or Azure.
- SQLite compatibility and the Python standard-library server are retained; PostgreSQL is now the default in Compose. This is a capstone/development build, not production-hardened infrastructure. The in-process SSE bus sends content-free refresh signals; notifications are persisted and retrieved through per-user APIs.
- Government sign-in, identity verification, demo persona switching, old static GitHub Pages deployment, old service worker/PWA offline shell and simulated event injection were removed. A normal server-backed application replaces them. QR sharing is retained (use `SKILLPULSE_PUBLIC_URL` for the actual LAN/HTTPS address).
- Real email verification, password-reset emails, MFA, malware scanning, formal privacy compliance assessment, backups, distributed rate limiting, independent security testing and real provider/hiring platform integrations are not implemented. Resume extraction uses the original simple parser: TXT and DOCX work best; complex or scanned PDFs may fail. PII matching is limited and not a guarantee of de-identification. Resume files and text are not persisted by the new service; detected skills and an audit count are stored.
- The original job/course titles are sample content; the demo catalogue uses fictional example account owners, not live listings. Fee rules are illustrative and not current verified government funding policies.
