# SkillPulse SG v3.2

A skills-based recruitment and training platform developed for the Generation Singapore Cloud Support & DevOps Capstone Project.

**Live demo:** [skillpulse.adamleong.sg](https://skillpulse.adamleong.sg)

## Features

| Role | Main functions |
| --- | --- |
| Candidate | Job matching, skills gap analysis, training recommendations, applications, bookings and invitations. |
| Employer | Job postings, applicant management, talent search, candidate invitations and training requests (RFQs). |
| Vendor | Course management, training bookings and quotations. |
| Administrator | Account approval, user management and audit logs. |

All roles have notifications, profile management, light/dark mode and role-based access control.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript |
| Backend | Python 3.12, HTTP server, JSON API |
| Database | PostgreSQL 16, SQLite (local option) |
| DevOps | Docker, Docker Compose, GitHub Actions, Terraform |
| Cloud | Microsoft Azure |

## Local Setup

Clone the repository:

```bash
git clone https://github.com/adamleongsg/skillpulse-sg.git
cd skillpulse-sg
```

### Option A — Docker Compose (Recommended)

Requires Docker with Compose v2. For a fresh installation, copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` to a long random password. Do not overwrite an existing `.env` or change the password of an existing database volume without a password migration.

```bash
docker compose up --build -d --wait
# First run only, on an empty local database:
docker compose exec app python app.py --demo
```

Open [http://localhost:8080](http://localhost:8080).

Rebuild using the same `docker compose up` command after code changes. View logs with `docker compose logs -f app` and stop with `docker compose down`.

### Option B — Python & SQLite

Requires Python 3.12. Activate a virtual environment and use a terminal without Azure or PostgreSQL environment overrides.

```bash
python -m pip install -r requirements.txt
# First run only, on an empty local database:
python app.py --db data/demo.db --demo
python app.py --db data/demo.db
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

### Local Demo Accounts

| Role | Email |
| --- | --- |
| Candidate | `candidate@demo.skillpulse.test` |
| Employer | `employer@demo.skillpulse.test` |
| Vendor | `vendor@demo.skillpulse.test` |
| Administrator | `admin@demo.skillpulse.test` |

All accounts use the password (at least 12 characters) chosen during `--demo` setup. These accounts are for local use only.

## Testing

With Python dependencies and Node.js installed:

```bash
python -m unittest discover -s tests -v
node --check static/app.js
node --test tests/test_markdown.js
```

[GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions) runs automated CI checks. Python tests use SQLite by default; for PostgreSQL tests, set `SKILLPULSE_TEST_DATABASE_URL` to a dedicated empty disposable database.

Never run tests or demo seeding against production. Do not commit secrets, `.env` files, private keys, database files or dumps, personal data, or Terraform state.

## Documentation

- [Quick User Guide](docs/USER-GUIDE.md)
- [Application Improvements — V1 to V3](docs/APPLICATION-IMPROVEMENTS.md)
- [Azure Cloud Architecture](docs/CLOUD-ARCHITECTURE.md)
- [Azure Deployment Guide](infra/AZURE-DEPLOYMENT.md)
