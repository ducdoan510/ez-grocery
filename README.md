# ez-grocery

A shared family pantry, recipe book, meal brainstormer, and inventory-aware grocery list app built with **FastAPI + SQLAlchemy (SQLite / PostgreSQL)** and **Vite + React**, deployed as a single project on **Vercel** with **Neon Postgres**.

## Features

1. **Pantry & Inventory Logging** — Log groceries bought or already on hand with quantity, unit, storage location (`Fridge`, `Pantry`, `Freezer`, `Counter`), category, and optional expiry date. Automatically merges duplicate entries with compatible units.
2. **On-Demand Updates & Family Activity Log** — Adjust quantities inline with `- / +` steppers, edit details, mark items used up, and see who updated what in a shared household kitchen.
3. **Saved Recipes** — Create, edit, search, and tag recipes with structured ingredients and live pantry readiness percentages.
4. **Hybrid Dish Brainstorming** — Works offline immediately by scoring your saved recipes + a built-in culinary library against your current inventory (with an **Use Expiring First** boost), plus optional **AI Chef** brainstorming when `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured.
5. **Recipe-Driven Shopping List (Delta vs. Inventory)** — Select one or more recipes (with servings multipliers) to compute exact shortfalls on top of your pantry (converting `g`/`kg`/`oz`/`lb`, `ml`/`l`/`tsp`/`tbsp`/`cup`, and flagging unit mismatches). Check off items while shopping and move them straight back into your pantry in one click.
6. **Google Sign-In & Family Sharing** — Sign in with Google OAuth 2.0 (plus an opt-in local Dev Sign-In mode for quick multi-account testing), create personal or family kitchens, and invite members by email or shareable invite link with `owner`, `editor`, or `viewer` roles.

---

## Deploy to Vercel + Neon Postgres

`vercel.json` uses **Vercel Services** to deploy both `frontend/` (Vite React SPA on Vercel's CDN) and `backend/` (FastAPI on Vercel Fluid Compute) inside a single Vercel project on one domain — with `/api/*` routed to FastAPI and everything else (including `/invite/*` deep links) routed to the React SPA.

### Step 1 — Import the Repository on Vercel
1. Open [vercel.com/new](https://vercel.com/new) and import `ducdoan510/ez-grocery`.
2. Keep **Root Directory** at the repository root (`.`) and select the **Services** framework preset (detected from `vercel.json`).

### Step 2 — Add Environment Variables in Vercel
Under **Environment Variables**, add:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | Your Neon pooled `postgresql://...?sslmode=require` connection string |
| `SECRET_KEY` | Your random 40+ character string |
| `GOOGLE_CLIENT_ID` | Your Google OAuth Client ID |
| `GOOGLE_CLIENT_SECRET` | Your Google OAuth Client Secret |
| `ALLOW_DEV_AUTH` | `false` |
| `PUBLIC_URL` *(optional)* | Only needed if pinning a custom domain (otherwise `VERCEL_PROJECT_PRODUCTION_URL` is auto-detected) |
| `GEMINI_API_KEY` *(optional)* | Unlocks AI Chef brainstorming |

Click **Deploy**.

### Step 3 — Update Google OAuth Redirect URI
In **Google Cloud Console → Google Auth Platform → Clients → your Web OAuth Client**, add your Vercel callback URL under **Authorized redirect URIs**:
```text
https://<your-project>.vercel.app/api/auth/google/callback
```
*(If you attach a custom domain to Vercel, add `https://<your-custom-domain>/api/auth/google/callback` as well and set `PUBLIC_URL=https://<your-custom-domain>`.)*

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

## Running Tests

```bash
cd backend
.venv/bin/pytest -v
.venv/bin/ruff check app tests
```
