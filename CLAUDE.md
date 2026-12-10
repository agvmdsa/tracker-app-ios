# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

BluePoint: indoor positioning with BLE. ESP32 beacons sit at fixed spots; a phone (iOS/Android) estimates its position from their RSSI and reports it to an API; two phones can also locate each other via UWB. The same BLE data feeds an ML fingerprinting deliverable. Docs, comments and Makefile help text are mostly in Portuguese (some English).

Legacy names still in code: the iOS app is `TrackerApp`, the Android package is `br.org.cesar.blueguide` (BlueGuide). The repo directory is `tracker-app-ios` and is its own git repo (nested inside the outer `Projeto` repo, which doesn't track it).

## Layout (each subproject is independent and has its own Makefile)

- `esp32-esp8266/` — PlatformIO/Arduino firmware (C++17). Roles: **beacon** (advertises a BLE ID) and **collector** (scans RSSI, publishes MQTT / HTTP fingerprints). See `USAGE.md`.
- `applications/ios/` — SwiftUI app; Xcode project generated from `project.yml` (XcodeGen).
- `applications/android/` — Kotlin, multi-module Gradle (`app`, `core:model`, `core:positioning`, `core:dataset`, `tools:replay`).
- `applications/api/` — FastAPI + Postgres ingestion API, Mosquitto MQTT, Grafana (docker compose). Its README is the reference for endpoints and payloads.
- `applications/web/` — Next.js live floor-plan map (consumes the API's SSE `GET /fixes/stream`).
- `applications/ml/` — Dockerized ML demo/training stack (Airflow DAGs, MLflow, MQTT→Postgres→predictions, dashboard). Python 3.12 with pinned lock files (`requirements-{windows,linux}.lock.txt`); the docs assume Windows/PowerShell + Docker Desktop. See `TRAINING.md`, `API.md`. Needs a private data package (`bluepoint-insumos-avaliacao.zip`) that is not in the repo.
- `notebooks/ml/` — EDA/training/evaluation notebooks; `reproduce.py` re-executes and validates them (`--check-only` verifies saved outputs). Versioned inputs in `data/`.
- `docs/`, `schematics/` — report PDFs, architecture diagram, report build (`docs/relatorio/build.py`).

## Commands

Root `Makefile` forwards to the subprojects (`make` lists targets): `make android|android-test|android-build|android-replay`, `make ios|ios-test|ios-sim|ios-build`. Variables: `DEVICE=`, `TEAM=`, `BUNDLE_ID=`.

**Firmware** (`cd esp32-esp8266`): `make setup` (venv + PlatformIO + `include/config.h` from example), `make test` (host-side Unity tests, env `native`, no board), `make test-one T=test_label`, `make test-scripts`, `make build`, `make flash ID=9F3C1A01 [PORT=...]`, `make monitor`.
- New hardware-free source files under `src/app` must be added to `build_src_filter` of `[env:native]` in `platformio.ini` to be testable on the host. Logic in `lib/domain` is pure; `src/hal` holds hardware interfaces (`*_port.h`, `publisher.h`, `store.h`) and their ESP implementations, so `src/app` (supervisor, roles) is tested against mocks in `test/mocks`.
- Wi-Fi/MQTT credentials live in `include/config.h` (gitignored).

**iOS** (`cd applications/ios`): `make test SIM="iPhone 17"` (simulator), `make test-scripts`, `make run TEAM=<id>` (device), `make sim`. Single test: run `xcodebuild ... test -only-testing:TrackerAppTests/<Class>` using the flags from the Makefile's `XCODEBUILD` variable. After editing `project.yml`, regenerate the project with XcodeGen.

**Android** (`cd applications/android`): `make setup` once, then `make test`, `make lint`, `make build`, `make run`. CI runs `./gradlew spotlessCheck lintDebug testDebugUnitTest :core:model:test :core:positioning:test :core:dataset:test :tools:replay:test assembleDebug`. Single test: `./gradlew :core:positioning:test --tests '<Class>'`.

**Secrets**: iOS `Core/Positioning/Secrets.swift` and Android `.../core/network/http/Secrets.kt` are gitignored but compiled in; Makefiles copy them from `*.example` automatically (placeholder key is fine for tests/CI).

**API** (`cd applications/api`): `docker compose up --build` → API :8000 (`/docs`), Grafana :3000, web :3001, Postgres :5432. `API_KEY` env var is required or the app won't start.

**Web** (`cd applications/web`): `npm run dev | build | lint | typecheck` (copy `.env.local.example` to `.env.local`).

**ML** (`cd applications/ml`): tests are top-level `test_*.py` plus `tests/`, run with pytest inside the Python 3.12 locked environment.

CI (`.github/workflows/`): `ios.yml` (macos-26, `make test` + `make test-scripts`) and `android.yml`, triggered by changes under the respective app directory; they target the `master` branch.

## Architecture notes (cross-component)

- **Data flow**: phones → `POST /sightings` (per-anchor RSSI), `POST /fixes` (computed position), `POST /fingerprints` (labelled, ground-truth position for ML) with `X-API-Key`. The ESP32 collector instead streams unlabelled RSSI over MQTT (`tracker/+/sightings`) to `app/mqtt_consumer.py`, which persists it the same way. The web map reads `GET /fixes/recent` and the SSE stream (no auth); Grafana reads Postgres directly.
- **Payload contract**: JSON fields are camelCase to match Swift's default `JSONEncoder` (`observerID`, `anchorID`, `rssi`, `seenAt`). Keep API schemas, iOS `PositioningAPIClient.swift`, Android client and firmware `lib/domain/*_payload.*` in sync.
- **Distance is server-authoritative**: the API ignores any client `distanceMeters` and recomputes it from RSSI in `app/path_loss.py` (log-distance model, mirrored by iOS `PathLossModel.swift`). Firmware must not replicate that math.
- **Beacon IDs** are 8 hex chars (e.g. `9F3C1A02`), set on the board over serial (`make id`) — shared concept across firmware, apps and API.
- The positioning algorithms exist twice (Swift in `ios/TrackerApp/Core/Positioning`, Kotlin in `android/core/positioning`); the Android `tools:replay` CLI (`make android-replay ARGS=...`) recomputes recorded fingerprint sessions offline.
