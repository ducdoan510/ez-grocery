# ez-grocery

A shared family pantry, recipe book, meal brainstormer, and inventory-aware grocery list app built with **FastAPI + SQLAlchemy (SQLite / PostgreSQL)** and **Vite + React**.

## Features

1. **Pantry & Inventory Logging** — Log groceries bought or already on hand with quantity, unit, storage location (`Fridge`, `Pantry`, `Freezer`, `Counter`), category, and optional expiry date. Automatically merges duplicate entries with compatible units.
2. **On-Demand Updates & Family Activity Log** — Adjust quantities inline with `- / +` steppers, edit details, mark items used up, and see who updated what in a shared household kitchen.
3. **Saved Recipes** — Create, edit, search, and tag recipes with structured ingredients and live pantry readiness percentages.
4. **Hybrid Dish Brainstorming** — Works offline immediately by scoring your saved recipes + a built-in culinary library against your current inventory (with an **Use Expiring First** boost), plus optional **AI Chef** brainstorming when `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured.
5. **Recipe-Driven Shopping List (Delta vs. Inventory)** — Select one or more recipes (with servings multipliers) to compute exact shortfalls on top of your pantry (converting `g`/`kg`/`oz`/`lb`, `ml`/`l`/`tsp`/`tbsp`/`cup`, and flagging unit mismatches). Check off items while shopping and move them straight back into your pantry in one click.
6. **Google Sign-In & Family Sharing** — Sign in with Google OAuth 2.0 (plus an opt-in local Dev Sign-In mode for quick multi-account testing), create personal or family kitchens, and invite members by email or shareable invite link with `owner`, `editor`, or `viewer` roles.

---

## Deploy to Google Cloud Run + Neon Postgres ($0/mo Free Tier)

In production, the multi-stage `Dockerfile` builds the React frontend and serves both the UI and API from a single FastAPI container on Cloud Run (`us-central1` Always Free Tier 1, scaling to zero when idle).

### Step 1 — Create a Free Postgres Database (Neon)
1. Sign up at [neon.tech](https://neon.tech) (Free plan: 1 GB storage, 100 CU-hours/mo, never expires).
2. Create a project (`ez-grocery`) and copy the **Connection string** (`postgresql://...?sslmode=require`).

### Step 2 — Create Google OAuth Credentials
1. Open [Google Cloud Console](https://console.cloud.google.com/) and select/create a project.
2. Configure **Google Auth Platform → Audience** (or **APIs & Services → OAuth consent screen**):
   - Choose **External**.
   - For private family/friends use (up to 100 people), keep it in **Testing** mode and add their Gmail addresses under **Test users** (or click **Publish App** for public access).
3. Go to **Clients → + Create Client** (or **Credentials → + Create Credentials → OAuth client ID**):
   - Application type: **Web application**
   - Save your **Client ID** and **Client Secret** (you'll add the Cloud Run callback URI right after Step 4).

### Step 3 — Prepare Your Local (Gitignored) Cloud Run Env File
```bash
cp deploy/env.cloudrun.yaml.example deploy/env.cloudrun.yaml
```
Edit `deploy/env.cloudrun.yaml` and fill in:
- `DATABASE_URL` (your Neon connection string)
- `SECRET_KEY` (run `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`
- Keep `ALLOW_DEV_AUTH: "false"`

*(Never commit `deploy/env.cloudrun.yaml` — it is already listed in `.gitignore`.)*

### Step 4 — Deploy to Google Cloud Run
Install the [Google Cloud CLI (`gcloud`)](https://cloud.google.com/sdk/docs/install), sign in (`gcloud auth login`), enable the required APIs once, and deploy:

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  --project <YOUR_GCP_PROJECT_ID>

./deploy/deploy-cloudrun.sh <YOUR_GCP_PROJECT_ID>
```

### Step 5 — Wire Up the Final Callback URL
1. Copy the printed Cloud Run URL (e.g. `https://ez-grocery-xxxxx-uc.a.run.app`).
2. Put it in `deploy/env.cloudrun.yaml` as `PUBLIC_URL`, then re-run `./deploy/deploy-cloudrun.sh <YOUR_GCP_PROJECT_ID>`.
3. In Google Cloud Console → your OAuth Web Client → **Authorized redirect URIs**, add:
   ```text
   https://<your-cloud-run-url>/api/auth/google/callback
   ```
4. *(Recommended)* Set a **$1 / $5 Billing Budget Alert** in GCP Billing so you always get notified if usage ever leaves the free tier.

---

## Local Development

### 1. Backend (FastAPI + SQLite)
```bash
cd backend
cp .env.example .env
uv venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Vite + React)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` directly to `http://127.0.0.1:8000`.

### Optional AI Chef Setup
Add either (or both) keys in `backend/.env` or `deploy/env.cloudrun.yaml`:
```env
GEMINI_API_KEY=your-gemini-key
# or
OPENAI_API_KEY=your-openai-key
```

## Running Tests

```bash
cd backend
.venv/bin/pytest -v
.venv/bin/ruff check app tests
```
