# CrownHunter

Find Strava running segments around a pin on the map, filter them, and spot the KOMs worth
chasing.

## Layout
- `backend/` – FastAPI + SQLite (SQLModel). Talks to Strava and caches everything it gets.
- `frontend/` – SvelteKit single-page app (Tailwind, Leaflet).
- `data/crown-hunter.db` – the database (git-ignored). It's mostly a cache: deleting it is
  safe, you'll just have to connect to Strava again.

## First-time setup

### 1. Create a Strava API application
1. Go to <https://www.strava.com/settings/api> (logged in to your Strava account).
2. Fill in the form:
   - **Application Name**: CrownHunter
   - **Category**: Training (any category works)
   - **Website**: `http://localhost` (anything valid; it's not used)
   - **Authorization Callback Domain**: `localhost`
3. Upload any icon when asked (Strava requires one), then save.
4. The page now shows your **Client ID** and **Client Secret** (click *show*).

### 2. Configure the backend
Copy `backend/.env.example` to `backend/.env` and fill in the client ID and secret.

### 3. Run
Double-click `dev.bat`. It starts the API on :8000 and the app on <http://localhost:5173>.
Click **Connect with Strava** and keep every permission box ticked: CrownHunter needs
*View data about your activities* to know your PRs.

## How it works
Since September 2026 Strava no longer lets personal apps search segments by area (the
`/segments/explore` endpoint needs an "Extended Access" approval). So CrownHunter keeps its
own **segment library** in SQLite and searches that:

- **Your runs:** *Sync with Strava* reads every run's segment efforts. It costs one API call
  per run, so the first import of a long history takes a while. It runs in the background,
  pauses at Strava's rate limit and continues by itself. Later syncs only read new runs.
- **Your starred segments:** star segments you'd like to hunt in the Strava app or website
  (Premium lets you explore segments on the map there), then sync.
- **A pasted link:** `https://www.strava.com/segments/12345` in the Add box.

A search keeps the library segments that start inside the circle and pass the filters. It
then fetches each one's details (KOM, your best time, number of athletes): one call per
segment, cached for 7 days.

Strava allows about **100 read calls per 15 minutes and 1,000 per day**. The background sync
leaves 25 calls per 15 minutes free for searches. If a search hits the limit, you get the
results found so far, and searching again after the reset finishes the job.

Good to know:
- Segments you've never run only show up if you starred them or pasted their link.
- "KOM" is Strava's best time for men (on runs, Strava calls it the CR).
- New Strava API apps allow a single athlete (you) until Strava reviews them.

## Production (mini PC)
```
cd frontend && npm run build
cd ../backend && uv run fastapi run app/main.py --port 8000
```
The backend serves the built app. Set `APP_URL` in `backend/.env` to the address you open
it with (e.g. `http://minipc:8000`). Then set the Strava app's Authorization Callback
Domain to that host (e.g. `minipc`, or the Tailscale name).

## Tests
`cd backend && uv run pytest` · `cd frontend && npm run check`
