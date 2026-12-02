# Positioning API

Ingestion API for the TrackerApp indoor positioning feature: receives BLE sighting,
computed-position, and labelled fingerprinting reports from the iOS app (eventually Android, and
an ESP32 acting as a fixed scanning/beacon station too), stores them in Postgres, and exposes that
data to Grafana for dashboards (peak hours, anchor coverage), to the live floor-plan map
(`../web`) via `GET /fixes/stream` (pushed over Server-Sent Events as each fix arrives, not
polled), and — via `/fingerprints`, the one with ground-truth position — to train an
indoor-positioning (fingerprinting) model, which is the actual machine-learning deliverable.

This directory is backend only — the live floor-plan map is a separate Next.js app at `../web`
(a sibling directory, now that this and the iOS app share one repository).

## Stack

- **FastAPI** (Python) — the ingestion endpoints.
- **Postgres** — storage.
- **Mosquitto** (MQTT broker) + `app/mqtt_consumer.py` — the ESP32 collector's continuous,
  unlabelled RSSI telemetry (one MQTT message per advertisement, idle or recording alike; see
  `esp32-esp8266/USAGE.md` chapter 8), as opposed to `POST /sightings`/`/fingerprints`, which are
  HTTP. The consumer subscribes to `tracker/+/sightings`, parses each JSON message, and persists
  it the same way `POST /sightings` does. Optional — does nothing if `MQTT_HOST` isn't set.
- **Grafana** — reads Postgres directly (not through the API) for time-based, historical
  dashboards — the aggregate/time-series views the live floor-plan map (`../web`) doesn't cover.
  Comes pre-provisioned with the Postgres datasource
  (`grafana/provisioning/datasources/datasource.yml`) and a dashboard
  (`grafana/provisioning/dashboards/json/positioning-overview.json`, provider config in
  `grafana/provisioning/dashboards/dashboards.yml`) with 4 panels built from `grafana/queries.sql`:
  peak hours, heatmap density, occupancy, and dwell time per grid cell. No manual setup needed —
  `docker compose up` (or the Railway deploy) shows it immediately.

## Running it

```bash
docker compose up --build
```

- API: http://localhost:8000 (docs at http://localhost:8000/docs)
- Grafana: http://localhost:3000 (user `admin` / password `admin`, change it on first login)
- Frontend (live floor-plan map, `../web`): http://localhost:3001
- Postgres: localhost:5432 (user/password/db: `postgres`/`postgres`/`positioning`)

## Authentication

`POST /sightings`, `POST /fixes` and `POST /fingerprints` require an `X-API-Key` header matching the server's `API_KEY`
environment variable (no default — the app fails to start if it's not set). `GET /health`,
`GET /fixes/recent` and `GET /fixes/stream` stay open: health checks and the browser-based map
can't send a header a browser's dev tools would expose anyway, and none of the three write
anything or expose anything sensitive. This is a single shared key, not per-client auth — enough
to stop randos on the internet from writing to the database, not a real auth system.

`CORS_ORIGINS` (comma-separated, default `*`) controls which origins may call the `GET` endpoints
above from a browser — set it to the real frontend's origin in production instead of the open
default.

## Endpoints

Payload shapes mirror exactly what `PositioningAPIClient.swift` (in the iOS app) encodes — field
names are camelCase to match Swift's default `JSONEncoder` output, not Python convention.

### `POST /sightings`

One row per anchor a phone currently sees, batched. Mirrors `[PositioningReport]`.

```json
[
  {
    "observerID": "B7E2F910",
    "anchorID": "9F3C1A02",
    "rssi": -58,
    "seenAt": "2026-01-01T12:00:00Z"
  }
]
```

`distanceMeters` is accepted (the iOS app still sends it) but **always ignored** — the server
recomputes it from `rssi` via `app/path_loss.py`, the same log-distance formula as the iOS app's
`PathLossModel.swift`. This is so there's one canonical formula instead of one per client as more
of them show up (an ESP32 sending raw RSSI over Wi-Fi is the reason this changed — firmware
shouldn't have to replicate the math). `observerID` doesn't have to be a real `BeaconID` — any
short string identifying the sender works, so a fixed ESP32 station can use its own id here.

### `POST /fixes`

The observer's own computed position for that refresh cycle. Mirrors `ObserverFixReport`. This is
the one that matters for a heatmap or an occupancy count ("how many distinct `observerID`s were
seen in this area recently") — `/sightings` alone doesn't carry a computed position.

```json
{
  "observerID": "B7E2F910",
  "x": 1.84,
  "y": -0.62,
  "uncertaintyMeters": 0.31,
  "recordedAt": "2026-01-01T12:00:00Z"
}
```

### `GET /fixes/recent`

```
GET /fixes/recent?limit=200   # limit 1..1000, default 200
```

Most recent fixes, newest first, as a one-shot JSON array. Doesn't need `X-API-Key` (see
"Authentication" above). Each row is the same shape as `POST /fixes`'s body, plus `id` and
`receivedAt`. Superseded by `GET /fixes/stream` for the live map — kept for anything that just
wants a snapshot (e.g. a quick `curl`) rather than an open connection.

### `GET /fixes/stream`

```
GET /fixes/stream?limit=200   # limit 1..1000, default 200 — size of the initial snapshot
```

Server-Sent Events (`text/event-stream`) — the read side the live floor-plan map (`../web`)
actually subscribes to, in place of polling. On connect, sends one `snapshot` event (a JSON
array of recent fixes, oldest first); after that, one `fix` event per new position as `POST
/fixes` receives it, for as long as the connection stays open:

```
event: snapshot
data: [{"id":1,"observerID":"B7E2F910","x":1.84,"y":-0.62,"uncertaintyMeters":0.31,"recordedAt":"2026-01-01T12:00:00Z","receivedAt":"2026-01-01T12:00:00.1Z"}]

event: fix
data: {"id":2,"observerID":"B7E2F910","x":1.9,"y":-0.55,"uncertaintyMeters":0.28,"recordedAt":"2026-01-01T12:00:01Z","receivedAt":"2026-01-01T12:00:01.1Z"}
```

In-process pub/sub (`app/broadcast.py`), not a message broker — works because this API runs as a
single process. A subscriber's queue is bounded (100 pending fixes); if a client stalls long
enough to fill it, further fixes are dropped for that one client rather than blocking the
`POST /fixes` request that's trying to publish them. Doesn't need `X-API-Key`, same reasoning as
`/fixes/recent`.

### `POST /fingerprints`

Labelled training data for an indoor-positioning (fingerprinting) model — this is the actual ML
deliverable; `/sightings` and `/fixes` carry a computed *estimate*, not ground truth, so they
can't train a model that's supposed to predict position. Mirrors one row of the iOS app's
`FingerprintRecorder` CSV, or one `R` record from the ESP32 collector, batched.

```json
[
  {
    "nodeID": "9F3C1A02",
    "platform": "iOS",
    "model": "iPhone15,2",
    "systemVersion": "iOS 26.0.1",
    "beaconID": "1A2B3C4D",
    "rssi": -61,
    "roll": 0.01,
    "pitch": -0.02,
    "yaw": -0.999,
    "relativeAltitudeM": 1.2,
    "pressureKPa": 101.3,
    "motionState": "stationary",
    "motionConfidence": 2,
    "session": "S1",
    "point": "P3",
    "x": 2.0,
    "y": 4.5,
    "seenAt": "2026-01-01T12:00:00Z"
  }
]
```

`model`/`systemVersion`/`roll`/`pitch`/`yaw`/`relativeAltitudeM`/`pressureKPa`/`motionState`/
`motionConfidence` are all optional — the ESP32 collector has none of a phone's motion/orientation
sensors, so its rows only ever send `nodeID`, `platform` (`"ESP32"`), `beaconID`, `rssi`, `session`,
`point`, `x`, `y`, `seenAt`. `x`/`y` here are the **known** position entered by whoever was
recording, not an estimate — that's what makes this table usable as training data and `fixes`
not.

### `GET /health`

Plain liveness check, `{"status": "ok"}`.

## Deploying to Railway

The API runs on Railway at `https://tracker-app-ios-production.up.railway.app` (`/health` →
`{"status": "ok"}`). It ran on Render for a while, after Railway paused deploys across the whole
project during an outage on their side; it has since moved back to Railway, and the iOS and
Android clients and the ESP32 config template point at the Railway URL.

Railway doesn't run `docker-compose.yml` directly: each piece is its own service in one project.

1. **Postgres** — in the Railway project, "+ New" → "Database" → "Add PostgreSQL". Railway
   provisions and manages it (including the persistent volume).
2. **API** — "+ New" → "GitHub Repo" → this repo, with **Root Directory** `applications/api`, so
   Railway builds that folder's `Dockerfile`. Set the `DATABASE_URL` environment variable to
   Railway's Postgres connection string, but **add `+psycopg` to the scheme** — Railway's
   variable is `postgresql://...`, this code needs `postgresql+psycopg://...` (reference the
   Postgres service's variable, then edit the scheme, rather than retyping the whole URL). Set
   `API_KEY` to the same value the apps send in their `X-API-Key` header (`Secrets.swift` on iOS,
   `Secrets.kt` on Android, `API_KEY` in the ESP32's `config.h`): the values have to match
   exactly. Under Settings → Networking, generate a public domain: that's the URL the clients
   point at.
3. **Grafana** — "+ New" → "GitHub Repo" → this repo again, with **Root Directory**
   `applications/api/grafana`, so it builds `grafana/Dockerfile` (which bakes the provisioning
   files from `grafana/provisioning` into the image — Railway can't bind-mount a volume from the
   repo the way local `docker compose` does). Set these environment variables, pointing at the
   same Postgres service as the API:
   - `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` —
     reference them from the Postgres service's own variables.
   - `POSTGRES_SSLMODE=require` (Railway's Postgres expects TLS; the local default is `disable`).
   - `GF_SECURITY_ADMIN_USER`/`GF_SECURITY_ADMIN_PASSWORD` — **set these to something other than
     `admin`/`admin` here.** Unlike local `docker compose`, this Grafana is reachable from the
     public internet once you generate a domain for it — leaving the default credentials would let
     anyone who finds the URL into it.
   - Generate a public domain for this service (Settings → Networking) to open the dashboards.
4. **Live map** (`../web`) — "+ New" → "GitHub Repo" → this repo again, with **Root Directory**
   `applications/web`; Railway builds its `Dockerfile`. It needs no variables: it reads the API
   above by default (`NEXT_PUBLIC_API_BASE_URL`, baked in at build time, overrides it). Generate a
   public domain (port 3000).

> ✅ **The `$VARIABLE` expansion in `datasource.yml` was confirmed working** on a real Railway
> deployment: `GET /api/datasources` showed the Postgres datasource provisioned with the env var
> values correctly substituted, and `GET /api/datasources/uid/.../health` returned `"Database
> Connection OK"`.

## Known gaps / next steps

- **Auth is a single shared API key**, not per-device — fine for a class project (stops random
  internet traffic, not a motivated attacker who gets the key), but it's not what a real
  multi-device deployment would use (that'd need per-device keys/tokens, so a leaked or revoked
  key doesn't affect every phone).
- **No migrations** — tables are created with `Base.metadata.create_all()` on startup, which only
  creates tables that don't exist yet; it never alters an existing one. A local Postgres volume
  from before a column was added keeps missing it until the volume is reset (`docker compose down
  -v`) — this bit the Grafana dashboard panels below during their own validation. Switch to
  Alembic once the schema stabilizes.
- **`GET /fixes/stream`'s pub/sub is in-process memory** (`app/broadcast.py`) — correct for the
  single Railway instance this runs as today, but if this API is ever scaled to more than one
  worker/instance, a client connected to one process won't see fixes published on another. That'd
  need a real broker (Redis pub/sub, or Postgres `LISTEN`/`NOTIFY`) instead.
