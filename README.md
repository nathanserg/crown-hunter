# CrownHunter

Collect the Strava running segments I want to hunt, see them on a map, and compare my times
with the KOMs.

## Layout
- `backend/` – FastAPI + SQLite (SQLModel). Talks to Strava and stores the collection.
- `frontend/` – SvelteKit single-page app (Tailwind, Leaflet).
- `data/crown-hunter.db` – the database (git-ignored). It holds the list of segments you
  collected, and a 7-day cache of their Strava data.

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
1. **Find segments on Strava**, with its own map and filters.
2. **Paste their links** in CrownHunter, one or many at a time
   (`https://www.strava.com/segments/12345`, or just the number). Short `strava.app.link`
   links don't work: open them and copy the address.
3. **Look at them** on the map and in the table. Click a column to sort, or a segment to see
   its details.
4. **Sync with Strava** refreshes the KOM and your times right away. The backend also does it
   by itself for data older than 6 days.

Adding or refreshing a segment costs two Strava calls (details and elevation profile). Strava allows about **100 read calls
per 15 minutes and 1,000 per day**. If a sync reaches the limit, it waits for the reset and
continues by itself, as long as the backend keeps running.

### Predictions
Tick **All-out** on segments where your PR was a real effort: they tell your level, and every
segment then gets an expected time, a likely range and a chance of beating the KOM. Three to
five all-out segments of different lengths and steepness work best. Easy PRs distort it.

- **Hills:** the elevation profile becomes a flat-equivalent distance (Minetti energy cost
  curve, with a reduced downhill benefit).
- **Ground:** *Trail* adds 8% and *Technical* 12%. These are guesses, at the top of
  `backend/app/predictor.py`.
- **Your level:** a fatigue curve fitted to your all-out segments, steeper below 1.5 km. Climbs are predicted mainly
  from climbs, descents mainly from descents.
- **`~` before a time:** the segment's length or steepness is unlike your all-out segments.
- **My level** shows how far off the predictions are, and which segments don't fit the others.

Predictions are calculated on the fly and never saved. The maths comes from my segment-oracle
project.

### What is kept
Strava's [API policy](https://www.strava.com/legal/api_policy) allows keeping its data for
7 days at most. So:
- **Kept for good:** the numbers of the segments you collected, and your ticks.
- **Kept 7 days at most:** everything else (names, map lines, KOMs, your times). It is
  refreshed after 6 days while the backend runs. If the app was off for longer, old data is
  deleted at the next start, then fetched again.
- **Deleted at once:** the data of a segment that is gone from Strava, and all Strava data
  when you click *Disconnect*. Your list stays.

**Backup:** use *Copy my links* (it includes your ticks) and save the text somewhere. Don't copy the database: it
contains Strava data. To restore, paste the links back.

Good to know:
- Starred segments and your runs are not imported: only the links you paste.
- Your times are your PR, its date and your number of attempts, not every past effort.
- A segment that is gone from Strava is listed in the side panel until you remove it.
- "KOM" is Strava's best time for men (on runs, Strava calls it the CR).
- Strava no longer lets personal apps search segments by area (since September 2026,
  `/segments/explore` needs an "Extended Access" approval).
- New Strava API apps allow a single athlete (you) until Strava reviews them.

## Production (mini PC)
CrownHunter runs in Docker on the home server, next to Vault, at
`http://docker.<tailnet>.ts.net:8080`. It has no login, so it is only reachable through
Tailscale.

**Update it** after changing the code, from Git Bash:
```
bash deploy/deploy.sh
```
This builds the web app on the PC, sends the code and restarts the app. The segments and the
Strava login stay in `/opt/crown-hunter/data` on the server.

**First time only:**
1. In the [Strava API settings](https://www.strava.com/settings/api), set the Authorization
   Callback Domain to the server's name (`docker.<tailnet>.ts.net`).
2. Copy the Strava keys, then restart:
   ```
   scp backend/.env nathan@192.168.1.74:/opt/crown-hunter/.env
   ssh nathan@192.168.1.74 bash /opt/crown-hunter/app/deploy/install.sh
   ```
   `APP_URL` in that file is ignored on the server: the install script sets it.
3. Connect with Strava there, and paste the links from *Copy my links*.

Use only one copy at a time: two running copies share Strava's limits and the same login.

## Tests
`cd backend && uv run pytest` · `cd frontend && npm run check`
