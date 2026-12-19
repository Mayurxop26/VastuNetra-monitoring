# VastuNetra

**AI-Powered Construction Progress Monitoring and Verification System**
Final-year engineering project, sponsored by Agrozon Technology Pvt. Ltd.

Site photos are uploaded from the field. The system compares each new photo with the previous photo of the same
area, recognises the construction stage, estimates progress **with a confidence score**, checks whether the photo
was manipulated or AI-generated, and routes it through a review workflow (Site Engineer / Project Manager) before
stage status is updated. All AI runs locally on the CPU with free, pretrained models: no paid APIs, no training.

| # | Module | Status |
|---|---|---|
| 1 | Authentication & role-based access (Admin, PM, Site Engineer, Worker) | ✅ |
| 2 | Projects, site areas, 8 construction stages, members | ✅ |
| 3 | Photo upload & storage (validation, EXIF, thumbnails, comparisons) | ✅ |
| 4 | AI progress detection (alignment, segmentation, change detection, stage classification, confidence) | ✅ |
| 5 | Image authenticity (metadata, ELA, noise, copy-move, reuse, AI-image detector) | ✅ |
| 6 | Progress monitoring (review workflow, verified vs AI progress, timeline, viewer, delays, notifications) | ✅ |
| – | Home dashboard per role | ✅ (demo phase, extended in Module 8) |
| 7 | Finance (budgets, expenses with receipts, approvals, vendors, labour payments, budget vs actual, spend vs progress) | ✅ |
| 8 | Dashboards, analytics (charts), PDF reports, CSV/Excel export, UI pass, demo seed | ✅ |
| – | Mobile app (Flutter, Android) | ✅ Worker upload, Engineer review, AI verification – [mobile/README.md](mobile/README.md) |

Docs: [demo script + viva questions](docs/DEMO.md) · [AI pipeline](docs/AI_PIPELINE.md) ·
[workflow](docs/WORKFLOW.md) · [finance](docs/FINANCE.md) · [API](docs/API.md) · [architecture](docs/ARCHITECTURE.md) · [full setup](docs/SETUP.md)

---

## Quick start (new computer, 2 commands)

Needs **Python 3.10+** (tick "Add to PATH" when installing) and **Node.js 18+**. Open PowerShell in the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
Run this once. It installs everything, creates `.env` and the database, and asks you to **type the Admin password and the
demo-account password**. Passwords stay in `.env` on that computer and are never on GitHub, so use whatever
passwords you agreed on. Logins and data are per computer, because the database is not on GitHub either.

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```
Run this every time. It opens the backend and website windows and the browser at http://localhost:5173.
Log in as `admin@vastunetra.local`, `pm@demo.vastunetra.test`, `engineer@demo.vastunetra.test` or
`worker@demo.vastunetra.test`.

The AI part (~2 GB) is optional and not installed by `setup.ps1`. Without it, photos wait in "AI analysis". To add
it, follow the AI lines in step 1 below, then run `setup.ps1` again.

## Run it (Windows, PowerShell)

All commands start from the project folder. You need **Python 3.12**, **Node.js 22+** and **Git**.
PostgreSQL 17 is the real database; for a quick demo a SQLite file also works (step 2).

### 1. One-time install (about 15 minutes, ~1.5 GB with the AI models)
```powershell
cd "D:\Vastunetra project"
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r ai/requirements.txt
pip install -e ai
python ai/scripts/download_models.py --all
cd frontend; npm install; cd ..
```
If activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 2. Configure `.env`
```powershell
Copy-Item .env.example .env      # skip if .env already exists
notepad .env
```
Set at least:
- `SECRET_KEY`, `JWT_SECRET_KEY`: long random strings
- `ADMIN_EMAIL`, `ADMIN_PASSWORD`: the first Admin account
- `DEMO_PASSWORD`: password for the three demo users (8+ characters with letters and a digit)
- `DATABASE_URL`, one of:
  - PostgreSQL: `postgresql+psycopg://postgres:<password>@localhost:5432/vastunetra`
    (create the database first: `& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -U postgres vastunetra`)
  - quick demo without PostgreSQL: `sqlite:///D:/Vastunetra project/vastunetra_demo.db`

### 3. Create the database and the demo data (once)
```powershell
cd backend
flask db upgrade
flask seed-admin
flask seed-demo
flask ai-worker --once
cd ..
```
`seed-demo` creates the demo project **"Sai Residency - Demo G+1 House"** (Pune, ₹45 lakh budget) with 3 demo users,
4 site areas (2 with before/after photo pairs from `demo_photos/`), stage statuses and planned dates, a budget split,
4 demo vendors and 12 expenses entered by the Engineer and reviewed by the PM through the normal rules (9 approved,
2 pending, 1 rejected; the RCC stage ends slightly over budget). `ai-worker --once` runs the real AI on the photos
(1–5 minutes; the first run loads the models). The seed never writes AI or authenticity results itself.

### 4. Start the app (3 terminals)
```powershell
# terminal 1: backend  -> http://127.0.0.1:5000
cd "D:\Vastunetra project\backend"; ..\.venv\Scripts\Activate.ps1; flask run
```
```powershell
# terminal 2: AI worker (analyses new uploads; without it they stay "queued")
cd "D:\Vastunetra project\backend"; ..\.venv\Scripts\Activate.ps1; flask ai-worker
```
```powershell
# terminal 3: frontend -> http://localhost:5173
cd "D:\Vastunetra project\frontend"; npm run dev
```
Open **http://localhost:5173**.

### Demo logins
| Role | Email | Password |
|---|---|---|
| Admin | `ADMIN_EMAIL` from `.env` | `ADMIN_PASSWORD` from `.env` |
| Project Manager | `pm@demo.vastunetra.test` | `DEMO_PASSWORD` from `.env` |
| Site Engineer | `engineer@demo.vastunetra.test` | `DEMO_PASSWORD` from `.env` |
| Worker | `worker@demo.vastunetra.test` | `DEMO_PASSWORD` from `.env` |

### Start again from a clean demo
The audit log is append-only, so demo data is not deleted. To start again, use a new database:
- SQLite: stop the backend and the worker, delete `vastunetra_demo.db` and the files under `uploads/`, then repeat step 3.
- PostgreSQL: `dropdb -U postgres vastunetra`, `createdb -U postgres vastunetra`, clear `uploads/`, repeat step 3.

### Tests
```powershell
cd backend;  python -m pytest      # 262 tests
cd frontend; npm test              # 116 tests
cd ai;       python -m pytest      # 47 tests (3 use the real models)
```

### AI models (local, free, downloaded once to `ai/models_cache/`)
| Purpose | Model | Licence |
|---|---|---|
| Scene segmentation (wall / floor / sky …) | `facebook/mask2former-swin-tiny-ade-semantic` | MIT |
| Construction stage (zero-shot) | `openai/clip-vit-base-patch32` (default) or `google/siglip-base-patch16-224` | MIT / Apache-2.0 |
| AI-generated image detector | `buildborderless/CommunityForensics-DeepfakeDet-ViT` (pinned revision) | MIT |

`python ai/scripts/download_models.py --all` downloads them (~1 GB). Everything else (alignment, change detection,
ELA, noise, copy-move, photo reuse) is classic computer vision with OpenCV / scikit-image. Details and limits:
[docs/AI_PIPELINE.md](docs/AI_PIPELINE.md).

### Troubleshooting
| Problem | Fix |
|---|---|
| Login fails on a new computer | Logins live in that computer's database: run `setup.ps1` (or steps 2–3). Edit `.env`, not `.env.example`. |
| "Cannot reach the server" in the website | The backend is not running: start terminal 1 (`flask run`). |
| Photos stay in "AI analysis" | Start the AI worker (terminal 2) or run `flask ai-worker --once`. Without the AI install they wait. |
| `flask db upgrade` fails with PostgreSQL | Check `DATABASE_URL` and that the `vastunetra` database exists; or use the SQLite line for a demo. |
| PowerShell blocks `Activate.ps1` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| A tab shows the wrong user | All tabs share one login; the last login wins in every tab (by design). |
| PDF download says "Forbidden" | Finance PDF is for Admin / PM; Workers have no reports. |

---

## What is real and what is not
- Every figure on screen comes from database rows; missing data is shown as "–" with a reason, never as 0.
- AI outputs always carry a confidence score; low-confidence results say **"Requires manual verification"**.
- The AI never changes a stage: it suggests, a person confirms.
- Confidence is a transparent rule, not a calibrated probability, and stage accuracy on Indian site photos has not
  been measured yet (`ai/scripts/evaluate.py` does that once labelled photos exist). See
  [AI pipeline limitations](docs/AI_PIPELINE.md).
- Finance figures come only from expenses people enter; "spent" counts approved expenses only, and the
  spend-vs-progress check uses verified progress (never the AI estimate). The demo seed's expenses are entered
  through the same rules and use fictitious vendors marked "(demo)".
- Charts and PDF reports read the same rows as the screens at the moment you open them. "Progress over time" is
  rebuilt from the audit log; on a freshly seeded demo it has one point (today), because nothing is back-dated.
- PDF amounts are printed as "Rs 12,34,567.50" (the built-in PDF fonts have no ₹ sign).

## Demo photo credits
The 5 photos in `demo_photos/` show one house being built (Trat, Thailand, 2011). They are unmodified copies from
Wikimedia Commons by **Khaosaming**, licensed **CC BY-SA 3.0**. Details and links: [demo_photos/CREDITS.md](demo_photos/CREDITS.md).
Because they were taken in 2011, the authenticity check correctly marks them "Suspicious" (taken long before upload).
