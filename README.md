# SkillPulse SG v3.2

Skills-based recruitment and training platform — Generation Singapore Cloud Support & DevOps Capstone Project.

## 1. Project overview

SkillPulse SG connects job seekers, employers and training providers through skills-based job matching, training recommendations, recruitment and corporate training workflows.

- **Live demo:** [skillpulse.adamleong.sg](https://skillpulse.adamleong.sg)

## 2. Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript |
| Backend | Python 3.12, standard-library HTTP server, JSON API |
| Database | PostgreSQL 16 (Docker Compose and Azure), SQLite (local option) |
| Development & testing | Docker Compose, Python unittest, Node.js, GitHub Actions |

## 3. Local development setup

**Requirements:** Git; Docker with Compose v2 for Option A, or Python 3.12 for Option B; Node.js for JavaScript tests. No Azure account or production credentials are required.

```bash
git clone https://github.com/adamleongsg/skillpulse-sg.git
cd skillpulse-sg
```

### Option A — Docker Compose (recommended)

For a new local installation, copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` to a long random alphanumeric password. Do not overwrite an existing `.env` or change an existing database volume's password without a password migration.

```bash
docker compose up --build -d --wait
# First run only, on a fresh empty local database:
docker compose exec app python app.py --demo
```

Choose a demo password of at least 12 characters when prompted. Open [http://localhost:8080](http://localhost:8080).

After code changes, rebuild with `docker compose up --build -d --wait`. View logs with `docker compose logs -f app`. Stop with `docker compose down` (without `-v` to preserve data).

### Option B — Python and SQLite

Use a local terminal without Azure or PostgreSQL environment overrides. Ensure port 8080 is free and activate a Python virtual environment before installing dependencies.

```bash
python -m pip install -r requirements.txt
# First run only, on a fresh empty local database:
python app.py --db data/demo.db --demo
python app.py --db data/demo.db
```

Choose a demo password of at least 12 characters when prompted. Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Restart the server after backend changes and refresh the browser after frontend changes. SQLite and PostgreSQL data are separate.

### Local demo accounts

| Role | Email |
| --- | --- |
| Candidate | `candidate@demo.skillpulse.test` |
| Employer | `employer@demo.skillpulse.test` |
| Vendor | `vendor@demo.skillpulse.test` |
| Administrator | `admin@demo.skillpulse.test` |

All local demo accounts use the password chosen during `--demo` setup. These are not live-site credentials. Public registration supports Candidate, Employer and Vendor; business accounts require administrator approval. Administrator accounts are provisioned through the CLI.

## 4. Repository structure

| File / directory | Purpose |
| --- | --- |
| `app.py` | HTTP server, JSON API, authentication, authorisation and business logic |
| `database.py` | SQLite/PostgreSQL connections, schema, migrations and data operations |
| `matcher.py` | Job matching, skills gaps and training recommendations |
| `resume_parser.py` | Resume parsing and skills extraction |
| `event_bus.py`, `qr_generator.py` | Event handling and QR code generation |
| `secrets_manager.py` | Environment configuration and Azure credential retrieval |
| `static/app.js`, `static/styles.css`, `templates/` | Frontend logic, styles and HTML |
| `sample_catalog.json` | Sample jobs and courses for local demo setup |
| `tests/` | Python and JavaScript regression tests |
| `requirements.txt`, `.env.example` | Dependencies and local configuration template |
| `Dockerfile`, `compose.yaml` | Image build and local application/database stack |
| `.github/workflows/ci.yml` | Automated CI checks |
| `infra/` | Azure infrastructure and deployment reference (not required for local development) |

## 5. Quick user guide

| Role | Main interfaces and functions |
| --- | --- |
| Candidate (Job Seeker) | Overview, Find jobs, My skills, Training, My activity, Job alerts and Profile. Match jobs, identify skills gaps, manage applications and bookings, respond to invitations. |
| Employer | Overview, My jobs, Applicants, Talent pool, RFQs & quotes and Profile. Manage recruitment, invite candidates and request corporate training. |
| Vendor (Training Provider) | Overview, My courses, Bookings, RFQs & quotes and Profile. Manage training courses, learners and quotations. |
| Administrator | Overview, Users, Audit log and Profile. Approve business accounts, administer users and review activity. |

All roles have notifications, account management, light/dark mode and role-specific access permissions. See the [Quick User Guide](docs/USER-GUIDE.md) for the full interface reference.

## 6. Testing

With dependencies installed, run the relevant tests locally:

```bash
python -m unittest discover -s tests -v
node --check static/app.js
node --test tests/test_markdown.js
```

Python tests use SQLite by default. For PostgreSQL integration tests, set `SKILLPULSE_TEST_DATABASE_URL` to a dedicated, empty disposable database. Never point it at production or your regular local demo database.

[GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions) runs Python, PostgreSQL, JavaScript and Docker Compose checks. Verify CI and test the affected workspace and cross-role workflows before merging changes.

## 7. Development notes

- Do not commit credentials, `.env` files, private keys, database files or dumps, personal data, or Terraform state.
- Use synthetic data and local or disposable databases. Never run demo seeding or tests against production.
- Preserve server-side role-based access control, record-ownership checks and input validation.
- Preserve existing data during schema changes and test migrations on SQLite and PostgreSQL where relevant.
- Update the relevant documentation and tests when functionality changes. Production deployment is coordinated separately by the team.

## 8. Documentation

- [Quick User Guide](docs/USER-GUIDE.md) — interfaces and functions for all four roles.
- [Application Improvements — V1 to V3](docs/APPLICATION-IMPROVEMENTS.md) — application changes and rationale.
- [Azure Cloud Architecture](docs/CLOUD-ARCHITECTURE.md) — diagram, services and design decisions.
- [Azure Deployment Guide](infra/AZURE-DEPLOYMENT.md) — operator-only cloud deployment and recovery reference.
