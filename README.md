# SkillPulse SG 2.0

Career & Skills Development Platform — Generation Singapore Cloud Support & DevOps capstone edition.

This is a runnable refactor of the supplied `skill_pulse.zip`, not a static prototype. It retains the original deterministic matching, resume skill scanner, event bus, QR generator and sample job/course catalogue. Authentication, persistence and UI have been redesigned. The original project is untouched.

## Quick start (Windows, macOS, Linux)

Install Python 3.10+ (3.12 recommended). There are **no third-party runtime dependencies**. Open a terminal in this directory.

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

The original database schema is incompatible with this release. The application detects the old schema and refuses to overwrite it. Use a new DB path. Existing users and credentials have **not** been migrated.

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
   `-- database.py: SQLite, accounts, sessions and business records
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

## Docker (requires Docker Engine / Docker Desktop)

```sh
docker compose up --build -d
docker compose exec app python app.py --demo
```

Open http://localhost:8080/. The named volume stores SQLite data across restarts. `docker compose down` stops the app without deleting data; `docker compose down -v` destroys the database volume. For a non-demo installation, use `docker compose exec app python app.py --create-admin admin@example.com` instead of `--demo`.

## Tests

```sh
python -m unittest discover -s tests -v
node --check static/app.js  # optional, requires Node.js
```

The automated integration suite starts the actual HTTP server on a temporary port using an isolated temporary database, tests the four roles and checks access/ownership, account approval, resume scan, matching, alerts, applications, bookings, quotes, sessions and audit integrity. GitHub Actions CI is provided in `.github/workflows/ci.yml`; it also builds the Docker image and checks container health when run on GitHub.

## Cloud deployment

See [Azure deployment notes](infra/AZURE-DEPLOYMENT.md). The current implementation is designed for a single instance with persistent storage. Keep the SQLite database outside ephemeral container storage. For horizontal scaling, migrate to PostgreSQL and a shared event/session architecture. The CI workflow does not deploy to Azure automatically; cloud resource provisioning, credentials, OIDC, infrastructure as code and CD are separate tasks.

## Limitations / verification status

- Python compilation, JavaScript syntax and HTTP integration tests were run successfully. Browser automation was attempted but the environment blocked Chromium access to the local server (`ERR_BLOCKED_BY_ADMINISTRATOR`). Visual rendering, full browser click-through, screen-reader and mobile testing remain unverified.
- Docker and Terraform executables were not available in the development environment. Docker build, Compose startup, GitHub Actions and Azure deployment were not executed here.
- SQLite and the Python standard-library server are retained to minimise installation complexity. This is a capstone/development build, not production-hardened infrastructure. The in-process SSE bus sends content-free refresh signals; notifications are persisted and retrieved through per-user APIs.
- Government sign-in, identity verification, demo persona switching, old static GitHub Pages deployment, old service worker/PWA offline shell and simulated event injection were removed. A normal server-backed application replaces them. QR sharing is retained (use `SKILLPULSE_PUBLIC_URL` for the actual LAN/HTTPS address).
- Real email verification, password-reset emails, MFA, malware scanning, formal privacy compliance assessment, backups, distributed rate limiting, independent security testing and real provider/hiring platform integrations are not implemented. Resume extraction uses the original simple parser: TXT and DOCX work best; complex or scanned PDFs may fail. PII matching is limited and not a guarantee of de-identification. Resume files and text are not persisted by the new service; detected skills and an audit count are stored.
- The original job/course titles are sample content; the demo catalogue uses fictional example account owners, not live listings. Fee rules are illustrative and not current verified government funding policies.
