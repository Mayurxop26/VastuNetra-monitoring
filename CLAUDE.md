# VastuNetra – Project Context for Claude

**VastuNetra – AI-Powered Construction Progress Monitoring and Verification System**
Final-year engineering project, sponsored by **Agrozon Technology Pvt. Ltd.**

## Goal
Monitor construction progress from site photos:
- compare previous vs current images of the same site area
- recognise construction stages (excavation, foundation, RCC/structure, brickwork, plastering, flooring, painting, finishing)
- estimate progress **with confidence scores**
- detect manipulated or AI-generated photos (image authenticity)
- track project finances
- produce dashboards and reports

## Stack
| Layer | Technology |
|---|---|
| Frontend | React 19 + Vite, React Router, axios, plain CSS |
| Backend | Flask 3 (app factory + blueprints), Flask-JWT-Extended, marshmallow |
| Database | PostgreSQL (SQLAlchemy 2 + Flask-Migrate/Alembic). Tests use in-memory SQLite. |
| AI | `ai/` Python package: OpenCV, PyTorch, **pretrained Hugging Face models, local inference only** |
| Mobile | React Native (later, in `mobile/`) |

No paid AI APIs. No training models from scratch (fine-tuning/pretrained only).

## Roles
`admin`, `project_manager`, `site_engineer`, `worker`.
- Admin: everything, including user management.
- Project Manager: creates projects, manages the projects they are a PM member of.
- Site Engineer: sees assigned projects, updates stage status (cannot verify).
- Worker: sees assigned projects only. **The Worker UI must stay very simple** (big buttons, minimal navigation).

## The 8 modules
| # | Module | Status |
|---|---|---|
| 1 | Authentication & RBAC | ✅ Done |
| 2 | Construction project management (projects, areas, stages, members) | ✅ Done |
| 3 | Image upload | ⏳ Next |
| 4 | AI progress detection | – |
| 5 | Image authenticity (manipulation / AI-generated detection) | – |
| 6 | Progress monitoring (previous vs current comparison, timeline) | – |
| 7 | Finance | – |
| 8 | Dashboard & reports | – |

## Hard rules (always follow)
1. **Never fabricate AI results.** No random percentages, no hardcoded/mock outputs presented as real results.
2. Every AI output carries a confidence score. **Low-confidence results must say "Requires manual verification".**
   (Constant: `ai/vastunetra_ai/__init__.py → LOW_CONFIDENCE_MESSAGE`.)
3. Secrets live **only in `.env`** (git-ignored). `.env.example` documents every variable with placeholders.
4. Modular, clean code: blueprints (HTTP) → services (business logic) → models. Validation in `schemas/`.
5. **Write tests for every module.** Backend: pytest. Frontend: Vitest + Testing Library.
6. Keep `docs/API.md` updated with every endpoint change.
7. Build **one module at a time**. **Plan first and wait for the user's approval** before building.
8. Don't break working code: run all tests before finishing a module.
9. All API errors use one JSON format: `{"error": {"code", "message", "details?"}}` (see `backend/app/errors.py`).

## Key design decisions
- **Auth**: JWT access token (15 min) + refresh token (7 days), both sent as `Authorization: Bearer`. Stored in localStorage; axios interceptor refreshes on `TOKEN_EXPIRED`. Logout revokes tokens via the `token_blocklist` table. Deactivated users' tokens stop working immediately (checked in the user loader).
- **Registration**: public `/api/auth/register` always creates a **Worker**; Admin changes roles.
- Admins cannot change their own role or deactivate themselves.
- `@role_required(...)` in `backend/app/utils/security.py` guards routes by system role.
- **Project access** (`backend/app/services/project_service.py`): Admin sees all; others only projects they are members of. Non-members get **404** (not 403). A member's *effective* role = lower of system role and project role.
- **Stages**: every site area automatically gets 8 stages with default weights 5/10/20/15/15/12/13/10 (= 100). Custom weights must be whole numbers totalling exactly 100.
- **Progress (Module 2)** is *manually reported*: area % = Σ weight × factor (not_started 0, in_progress 0.5, completed 1, verified 1); project % = mean of areas, `null` when there are no areas. Computed on read, never stored, labelled `progress_source: "manual_stage_status"`. AI-based progress arrives in Module 4 and must be kept separate and labelled with confidence.
- Only Admin/PM can set or remove `verified`.
- Deleting a project is a **soft delete** (status → `cancelled`), hidden from lists by default. Deleting an area is a hard delete (revisit when Module 3 adds photos).
- Budget is `Numeric(14,2)`, returned as a string (e.g. `"4500000.00"`).

## Layout
```
backend/   app/ (__init__ create_app, config, extensions, errors, cli, models/, blueprints/, services/, schemas/, utils/)
           migrations/ (Alembic), tests/ (pytest), wsgi.py, .flaskenv
ai/        vastunetra_ai/ package (implemented from Module 4); requirements.txt installed separately
frontend/  src/ (api/, context/, components/, pages/, utils/, test/)
mobile/    React Native later
docs/      API.md, ARCHITECTURE.md, SETUP.md
uploads/   local image storage (git-ignored)
```

## Run commands (keep updated)
All from the project root `D:\Vastunetra project` in PowerShell.

```powershell
# one-time setup
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd frontend; npm install; cd ..

# database (PostgreSQL must be running; DATABASE_URL set in .env; database 'vastunetra' created)
cd backend
flask db upgrade            # apply migrations
flask seed-admin            # first Admin from ADMIN_* in .env (safe to re-run)

# run backend  -> http://127.0.0.1:5000
flask run

# run frontend -> http://localhost:5173 (proxies /api to :5000)
cd ..\frontend; npm run dev

# tests
cd backend;  python -m pytest          # backend
cd frontend; npm test                  # frontend

# after changing models
cd backend; flask db migrate -m "describe change"; flask db upgrade
```

## Current state (update at the end of every module)
- Modules 1 and 2 complete: 83 backend tests, 13 frontend tests, all passing.
- Initial migration: `backend/migrations/versions/7767ed8b245d_*.py`.
- Python 3.12 venv at `.venv`. PostgreSQL is **not yet installed** on the dev machine; tests use SQLite.
- Next: Module 3 (image upload) – plan first, wait for approval.
