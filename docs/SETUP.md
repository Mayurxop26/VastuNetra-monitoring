# Setup guide (Windows)

## Prerequisites
- Python 3.12 (installed per user; venv at `.venv`)
- Node.js 22+
- PostgreSQL 17 – https://www.postgresql.org/download/windows/ (EDB installer). Remember the `postgres` password.
- Git

## 1. Python environment
```powershell
cd "D:\Vastunetra project"
py -3.12 -m venv .venv          # only if .venv does not exist yet
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 2. Configure `.env`
Copy `.env.example` to `.env` (already done on the dev machine) and set:
- `DATABASE_URL=postgresql+psycopg://postgres:<your password>@localhost:5432/vastunetra`
- `SECRET_KEY`, `JWT_SECRET_KEY` – long random strings
- `ADMIN_EMAIL`, `ADMIN_PASSWORD` – first admin account

## 3. Database
Create the database (SQL Shell / pgAdmin, or):
```powershell
& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -U postgres vastunetra
```
Then:
```powershell
cd backend
flask db upgrade
flask seed-admin
```

## 4. Run
Backend (terminal 1):
```powershell
cd "D:\Vastunetra project\backend"
..\.venv\Scripts\Activate.ps1
flask run
```
Frontend (terminal 2):
```powershell
cd "D:\Vastunetra project\frontend"
npm install
npm run dev
```
Open http://localhost:5173 and log in with the admin from `.env`.

## Demo data
Set `DEMO_PASSWORD` in `.env`, then `cd backend; flask seed-demo; flask ai-worker --once`.
Step-by-step demo: [DEMO.md](DEMO.md). To seed again, start from a new database (the audit log is append-only).

## 5. Tests
```powershell
cd backend; python -m pytest
cd ..\frontend; npm test
```

## AI (Module 4)
One-time install (about 1 GB in total, CPU only – no GPU needed):
```powershell
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU build, much smaller than the default
pip install -r ai/requirements.txt
pip install -e ai                                                     # makes vastunetra_ai importable
python ai/scripts/download_models.py --all                            # Mask2Former, CLIP, SigLIP, AI-image detector
cd backend; flask db upgrade                                          # adds analysis + authenticity tables
```
Run the **AI worker** in a third terminal next to the backend and frontend:
```powershell
cd backend; flask ai-worker          # loads the models once, then processes queued analyses
flask ai-worker --once               # process everything queued, then exit
```
Without the worker, uploads still work; analyses simply stay `queued` until it runs.
Settings in `.env`: `AI_AUTO_ANALYSE`, `AI_AUTO_AUTHENTICITY`, `AI_CONFIDENCE_THRESHOLD`, `AI_SEGMENTATION_MODEL`,
`AI_CLASSIFIER_MODEL`, `AI_MODELS_DIR`.

Measure accuracy on your own labelled photos (`my_photos/<stage>/*.jpg`):
```powershell
python ai/scripts/evaluate.py my_photos
python ai/scripts/evaluate.py my_photos --model siglip
```
AI tests: `cd ai; python -m pytest` (the real-model tests are skipped if the models are not downloaded).

Authenticity checks (Module 5) on your own photos – put genuine phone photos in `ai/test_photos/real/`
(and optionally a few AI-generated images in `ai/test_photos/ai_generated/`; the folder is git-ignored):
```powershell
python ai/scripts/authenticity_check.py ai/test_photos
```
To use the GPS check, edit a project and enter its site latitude/longitude (copy them from a map app).

## Progress monitoring (Module 6)
- `cd backend; flask db upgrade` adds stage dates, notifications and the viewer-image columns.
- The AI worker also checks for delayed stages every `DELAY_CHECK_INTERVAL_MINUTES` (default 60). Without the
  worker running, run the check yourself or schedule it (Windows Task Scheduler):
  ```powershell
  cd backend; flask check-delays
  ```
- `SITE_UTC_OFFSET` (default `+05:30`) decides "today" for stage dates and delays.
- Comparisons analysed before Module 6 have no slider/segmentation images: press "Re-run analysis" on them.

## Photo uploads (Module 3)
- Photos are stored under `uploads/` (git-ignored) unless `UPLOAD_FOLDER` is set in `.env`.
- Limits are configurable in `.env`: `MAX_IMAGE_MB`, `MIN_IMAGE_LONG_SIDE`, `MIN_IMAGE_SHORT_SIDE`.
- After pulling Module 3, run `pip install -r requirements.txt` (adds Pillow) and `flask db upgrade` (adds the image tables).
- On a phone, open the frontend over your LAN (e.g. `npm run dev -- --host`) to use "Take photo" with the camera.
