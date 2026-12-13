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
| 3 | Image upload & storage (validation, EXIF, thumbnails, comparisons) | ✅ Done |
| 4 | AI progress detection | ⏳ Next |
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
- **Images (Module 3)** – `backend/app/services/image_processing.py` (Pillow validation/EXIF/thumbnail), `image_service.py` (upload, pairing, review), `storage.py` (`StorageService` + `LocalStorage`; keys like `<project>/<area>/<YYYY-MM-DD>/<uuid>.<ext>`, thumbnails in `thumbs/`).
  - Every project member (incl. Workers) can upload and view; only Admin/PM approve or flag. Non-members get 404. Files are served only via authenticated endpoints; the React app fetches them as blobs (`AuthImage`).
  - Validation: jpg/jpeg/png/webp, ≤10 MB (`MAX_IMAGE_MB`), full Pillow decode, real format must match extension, ≤50 MP, min 640×480, SHA-256 unique **system-wide** (duplicate id revealed only to members), previous ≠ current. All-or-nothing: failed uploads leave no rows or files.
  - **Original bytes are stored unmodified** (needed for Module 5 forensics). EXIF (capture time, camera, lens, software, GPS decimal, raw tags, PNG text chunks) saved in `exif_json`; `captured_at` only from EXIF, otherwise `null` – never guessed. Suspicious capture-time order is a *warning* ("Requires manual verification"), not a rejection.
  - Single photo → paired with the latest `approved` image of the same area (any stage); none → no comparison and an explicit reason.
  - Image statuses: `pending_analysis` → `analysed` (AI only, Module 4) / `flagged` / `approved` (people). Comparison statuses: `pending_analysis`, `analysed`, `failed`.
  - Areas with photos cannot be deleted (`409 AREA_HAS_IMAGES`). No image deletion yet (flag instead).
  - Pillow only for now; add OpenCV in Module 4.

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

# tests (backend tests write uploads to a temp folder, never to uploads/)
cd backend;  python -m pytest          # backend
cd frontend; npm test                  # frontend

# after changing models
cd backend; flask db migrate -m "describe change"; flask db upgrade
```

## Current state (update at the end of every module)
- Modules 1–3 complete: 119 backend tests, 22 frontend tests, all passing.
- Migrations: `7767ed8b245d` (users, projects, areas, stages, members) → `d22fe4419971` (site_images, comparisons).
  Note: Alembic autogenerate writes `Text()` for JSONB columns – change it to `sa.Text()`.
- Python 3.12 venv at `.venv`. PostgreSQL is **not yet installed** on the dev machine; tests use SQLite.
- Next: Module 4 (AI progress detection) – plan first, wait for approval.
