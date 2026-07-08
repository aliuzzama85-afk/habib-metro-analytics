# Habib Metro Bank — Branch Performance Analytics Dashboard

> **Predictive Footfall Forecasting & Real-time Operations Intelligence**

---

## Project Information

| | |
|---|---|
| **Institution** | IBA Karachi — Final Year Project |
| **Team** | Afnan Anwer Kiani (26900) · Ali Uzzama (26941) · Hussain Ali Shah (27131) |
| **Advisor** | Ms. Tasbiha Fatima |
| **Stack** | FastAPI · PostgreSQL · Redis · React · Recharts · Docker |

---

## Architecture Overview

```
┌─────────────┐   HTTP/WS   ┌──────────────┐   SQL   ┌───────────────┐
│   React UI  │ ──────────► │  FastAPI API │ ──────► │  PostgreSQL   │
│  (port 3000)│             │  (port 8000) │         │  (port 5432)  │
└─────────────┘             └──────┬───────┘         └───────────────┘
                                   │ Redis pub/sub
                            ┌──────▼───────┐         ┌───────────────┐
                            │  Simulator   │ ──────► │     Redis     │
                            │  (APScheduler│         │  (port 6379)  │
                            │    30s tick) │         └───────────────┘
                            └──────────────┘
```

### Key features
- **5-role RBAC** enforced on every API endpoint (ADMIN, EXECUTIVE, REGIONAL_SUPERVISOR, BRANCH_MANAGER, ANALYST)
- **ARIMA + Facebook Prophet + Ensemble** footfall forecasting with confidence intervals
- **WebSocket live feed** — real-time footfall updates pushed every 30 seconds
- **Audit logging** on every sensitive action
- **MFA (TOTP)** support via pyotp
- **15 seeded branches** across 6 Pakistani cities with 90 days of realistic historical data

---

## Quick Start

```bash
# 1. Clone
git clone <repo-url>
cd habib-metro-analytics

# 2. Copy environment file (values are already filled for local dev)
cp .env.example .env

# 3. Build and start all services
docker-compose up --build

# Services will be available at:
#   Frontend  →  http://localhost:3000
#   API docs  →  http://localhost:8000/docs
#   API redoc →  http://localhost:8000/redoc
```

The simulator seeds the database on first startup (takes ~2 minutes). Watch the `simulator` container logs to see progress.

---

## Default Login Credentials

| Role | Email | Password |
|------|-------|----------|
| **Admin** | admin@habibmetro.com | Admin2025! |
| **Executive** | exec@habibmetro.com | Exec2025! |
| **Regional Supervisor** | regional@habibmetro.com | Regional2025! |
| **Branch Manager** | manager@habibmetro.com | Manager2025! |
| **Analyst** | analyst@habibmetro.com | Analyst2025! |

---

## Role Permissions

| Feature | Admin | Executive | Regional Sup. | Branch Mgr | Analyst |
|---------|:-----:|:---------:|:-------------:|:----------:|:-------:|
| Dashboard KPIs | ✓ (all) | ✓ (all) | ✓ (region) | ✓ (own branch) | ✓ |
| Forecasts | ✓ | ✓ | ✓ | ✓ (own) | ✓ |
| Generate Forecasts | ✓ | ✓ | ✓ | ✗ | ✗ |
| Branch List | ✓ | ✓ | ✓ (region) | ✗ | ✗ |
| User Management | ✓ | ✗ | ✗ | ✗ | ✗ |
| Audit Logs | ✓ | ✗ | ✗ | ✗ | ✗ |
| System Health | ✓ | ✗ | ✗ | ✗ | ✗ |

---

## Project Structure

```
habib-metro-analytics/
├── docker-compose.yml
├── backend/               # FastAPI application
│   ├── app/
│   │   ├── api/           # Routers: auth, branches, dashboard, forecasts, admin, ws
│   │   ├── core/          # Config, DB engine, JWT/bcrypt security
│   │   ├── models/        # SQLAlchemy ORM models
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   └── services/      # Business logic: forecasting, analytics, audit
│   └── alembic/           # Database migrations
├── simulator/             # Data seeding + live simulation engine
└── frontend/              # React + Vite + Tailwind CSS
    └── src/
        ├── api/           # Axios API wrappers
        ├── store/         # Zustand state management
        ├── hooks/         # useWebSocket, useAuth
        ├── components/    # Charts, UI primitives, Layout
        └── pages/         # Dashboard, Forecast, Branches, Admin, Audit
```

---

## Development Notes

- The backend auto-reloads on code changes (uvicorn `--reload`)
- The frontend hot-reloads via Vite HMR
- Run `docker-compose logs -f simulator` to watch the data seeding progress
- API interactive docs: http://localhost:8000/docs
- Forecast models require at least 14 days of historical data to train
