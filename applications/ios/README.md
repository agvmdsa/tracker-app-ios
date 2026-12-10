# TrackerApp (iOS)

The iOS app of BluePoint (its code still uses the earlier name, TrackerApp). It has two features:
1:1 tracking between two nearby iPhones (UWB), and indoor positioning with fixed beacons (ESP32
boards, or phones as anchors) and an observer phone, which also records the labelled RSSI dataset
for the machine-learning project. It interoperates with the Android app in
[`../android/`](../android/README.md), the ESP32 firmware in
[`../../esp32-esp8266/`](../../esp32-esp8266/USAGE.md) and the API in [`../api/`](../api/README.md).

All paths below are relative to `applications/ios/` unless stated otherwise.

## Commands (`cd applications/ios`)

Needs Xcode 15 or newer, opened once, with your Apple ID added in Xcode → Settings → Accounts:
`xcodebuild` then creates the signing profile itself (`-allowProvisioningUpdates`). On the iPhone,
turn on Developer Mode (Settings → Privacy & Security), connect the cable and tap "Trust".
`make` with no target lists the targets. From the repository root the same targets are
`make ios`, `make ios-build`, `make ios-test`, `make ios-devices`, `make ios-sim` and
`make ios-open` (see the [root `Makefile`](../../Makefile)).

| Command | What it does |
|---|---|
| `make devices` | Lists the iPhones paired with this Mac (`xcrun devicectl list devices`) |
| `make test` | Unit tests on the simulator (`SIM=iPhone 17` by default) |
| `make test-scripts` | Tests of [`scripts/pick_device.py`](scripts/pick_device.py), which picks the iPhone to install on |
| `make build` | Builds the signed app for iPhone into `.build/DerivedData` |
| `make install` | Builds and installs on the connected iPhone |
| `make run` | Installs and opens the app |
| `make sim` | Builds, installs and opens the app on the simulator |
| `make open` | Opens `TrackerApp.xcodeproj` in Xcode |
| `make clean` | Deletes the build output |

Variables:

- `TEAM=<team ID>` — the signing team. Empty uses the project's, which is someone else's team; with
  a free account use your Personal Team, whose ID shows in Xcode → Settings → Accounts, e.g.
  `make run TEAM=ABCDE12345`.
- `BUNDLE_ID=<bundle>` — if `com.airtagclone.TrackerApp` is already registered by another team,
  e.g. `BUNDLE_ID=com.yourname.TrackerApp`.
- `DEVICE=<name, identifier or UDID>` — which iPhone, when more than one is reachable.
- `SIM=<simulator>` — which simulator for `test` and `sim`.

`install` and `run` stop with a plain message when no iPhone is reachable, or several are and none
was picked. The install from a free account expires after 7 days: run `make run` again.

**API key.** It stays out of Git: the app reads it from `TrackerApp/Core/Positioning/Secrets.swift`
(gitignored), which `make build`/`test`/`sim` create from
[`Secrets.swift.example`](TrackerApp/Core/Positioning/Secrets.swift.example) the first time. The
app builds and runs with the example's placeholder; to upload to the API, put the real key (the
`API_KEY` of the Railway service, see [`../api/README.md`](../api/README.md)) in `Secrets.swift`.

## Build requirements

- **Xcode 15.0+** and an **iOS 17.0+** deployment target (`IPHONEOS_DEPLOYMENT_TARGET = 17.0`) —
  the project uses the `Observation` framework (`@Observable`), which does not exist before
  Xcode 15's SDK. Building with an older Xcode fails with `error: no such module 'Observation'`.
  Last checked with Xcode 26.6 (Swift 6.3.3 toolchain, the project in Swift 5 language mode) on the
  iPhone 17 simulator (iOS 26.5).
- A physical device is strongly recommended for both features: UWB ranging and BLE
  advertising/scanning are not meaningfully testable in the Simulator.
- UWB tracking needs an iPhone with a U1/U2 chip (iPhone 11 or newer; the base iPhone 11 measures
  distance only, no direction). Indoor positioning (BLE) works on any iPhone.
- **Without a paid developer account**, sign with a free *Personal Team*: in Xcode, sign in with
  an Apple ID (Settings → Accounts), then in the TrackerApp target's Signing & Capabilities pick
  that Personal Team (the project ships with someone else's `DEVELOPMENT_TEAM`), or pass
  `TEAM=` to `make`. If Xcode says the bundle ID is unavailable, change
  `com.airtagclone.TrackerApp` to something unique (`BUNDLE_ID=`). On the iPhone, turn on Developer
  Mode (Settings → Privacy & Security) and trust the certificate (Settings → General → VPN & Device
  Management). The app needs no entitlements (`TrackerApp/App/TrackerApp.entitlements` is empty),
  so nothing is lost. The install **expires after 7 days**: run it again to renew. Recordings
  survive a reinstall over the existing app, but not deleting the app, so export them regularly.

## Architecture

The app follows **MV (Model-View)**, not MVVM or Clean Architecture: `ProximityTracker`,
`BLEHandshake`, `UWBManager`, `BeaconAdvertiser`, and `BeaconScanner` (and the stores, readers and
recorder under `Core/Positioning`) are `@Observable` classes that double as both the data model
and the business logic. Views read them directly — there is no separate ViewModel layer.

Each manager has a matching protocol (`ProximityTracking`, `HandshakeChannel`, `UWBManaging`,
`BeaconAdvertising`, `BeaconScanning`) so views depend on the interface, not the concrete
networking implementation.
Because Swift's `@EnvironmentObject`/`@StateObject`/`@ObservedObject` cannot bind to a protocol
type (only concrete types can satisfy `ObservableObject`'s associated type), these are injected
through a custom `EnvironmentKey` per manager (`EnvironmentValues+Managers.swift`,
`EnvironmentValues+Positioning.swift`) instead — that's what makes the protocols genuinely
swappable (e.g. for a fake in tests or previews, `PositioningPreviewFakes.swift`) rather than
documentation-only.

## Features

### 1. Peer-to-peer tracking (AirTag-style)

Tap **Start** in `TrackingView`. `ProximityTracker` glues two pieces together:

- `BLEHandshake` (CoreBluetooth, behind the `HandshakeChannel` protocol) finds a nearby phone
  running this app and swaps NearbyInteraction discovery tokens with it over a GATT characteristic.
  Every phone is both a peripheral (serving its token) and a central (scanning for the service);
  each advertises a random ID as its local name and only the phone with the smaller ID opens the
  connection, so the two never connect to each other at once. There is no Wi-Fi, local-network
  permission or pairing UI involved. It pairs with whichever nearby phone it finds first, so keep
  other devices running the app out of range while testing.
- `UWBManager` (NearbyInteraction) uses the peer's token to range it, giving live distance,
  azimuth and elevation.

`UWBManager` handles the quirks of newer iPhones: it starts with camera assistance right away on
hardware that can't give a direction otherwise, and on everything else falls back to it when
distance arrives but no angle does within 5 seconds. When the peer times out it retries with the
same configuration, and when the peer ends its session `ProximityTracker` starts the handshake
over, so the pairing recovers on its own. Going to the background pauses the tracking and coming
back resumes it.

The azimuth comes from NearbyInteraction's direction vector as `atan2(x, -z)` (NI space: +x right,
+y up, -z out of the back of the phone), so 0 is straight ahead and positive is to the right. On
camera-assisted-only models (iPhone 14 Pro and later) `direction` stays nil and the angle arrives
as `horizontalAngle` instead, which `UWBManager.azimuth` falls back to.

UWB only ranges iPhone to iPhone: the Android app's UWB ("Find" tab, `androidx.core.uwb`) does not
interoperate with NearbyInteraction.

### 2. Indoor positioning (BLE multilateration)

Lives under `Core/Positioning` and `UI/Positioning`, reached through **Indoor** in the main screen.
Two roles, chosen manually per device in `PositioningModeView`:

- **Anchor** (`AnchorBroadcastView`) — a phone that stays put and just advertises its identity
  over BLE.
- **Observer** (`ObserverView`) — a phone that scans for nearby anchors, is told each anchor's
  physical position, and computes its own position from their signal strength.

An anchor's position can be entered two ways from `ObserverView`: typing x/y in metres by hand
(`AnchorPositionEditor`), or tapping "Medir com AR", walking to it and tapping "Marcar posição
aqui" in the AR capture screen (`ARAnchorCaptureView`, backed by `ARPositionTracker`). The AR path
exists because manually measuring and typing coordinates for every anchor is real, repeated
friction — `ARPositionTracker` runs an `ARWorldTrackingConfiguration` session and reads the
camera's translation since the session started as a live (x, y) in metres, so standing where an
anchor physically is and tapping a button *is* the measurement, no tape measure or hand-drawn
floor plan required. One AR session stays open while placing multiple anchors, so they all share
the same origin/frame. Closing the AR screen ends that session, and opening it again starts a new
one (`.resetTracking`) with a new origin, so place all the anchors in one go.

> The Android app has no AR capture yet: its anchors are typed in by hand. Its ARCore position
> tracker exists (the AR tab) but is not wired to anchor placement
> ([`../android/README.md`](../android/README.md)).

**Wire protocol** (`BeaconProtocol`) — a fixed service UUID marks a BLE advertisement as this
app's, and a 4-byte `BeaconID` (8 hex characters) identifies the specific install, surviving BLE
address rotation. The ID is carried in the advertisement's **local name**, not manufacturer data:
iOS's `CBPeripheralManager` cannot set manufacturer data when advertising (Apple only exposes
`CBAdvertisementDataLocalNameKey` and `CBAdvertisementDataServiceUUIDsKey` to
`startAdvertising(_:)`), so local name is the only field both iOS and Android can use when
*broadcasting* — both can already read manufacturer data fine when *scanning*.

Android observers read the ID the same way (manufacturer data first, then a local name that is
an ID itself), so they see the ESP32 beacons and iPhone anchors; Android anchors keep advertising
manufacturer data (company `0xFFFF` + the 4 bytes), which iOS reads first.

**Distance/position math** (`Core/Positioning`; the Android app uses the same model, solver and
constants):

- `PathLossModel` — converts RSSI to distance with the log-distance path loss model, calibrated
  from two readings in the Observer screen: **"RSSI no centro"**, heard standing in the middle of
  the anchors and read as their mean distance to the middle (1.77 m in a 2.5 m square), and
  **"RSSI encostado"**, heard touching a beacon and read as 0.1 m. Two readings fix both the RSSI
  at 1 m and the path loss exponent. The defaults are -70 dBm (what the iPhone read on the bench)
  and -30 dBm (touching read -34 to -42), which give about -62 dBm at 1 m and an exponent of 3.2.
  A touching reading no stronger than the center's, or one giving an exponent outside 1–6, is
  ignored and the center alone calibrates with exponent 2. "Usar a leitura de agora" takes the
  mean of the anchors' medians (center) or the strongest one (touching).
- `RSSIWindow` — the median of each beacon's advertisements in the last 3 s. A stray reading does
  not move it, and a beacon heard 30 times does not count more than one heard 3 times.
- `Multilateration` — any N ≥ 3 anchors. Weighted least squares (weight 1/d², since a fixed RSSI
  error in dB is a distance error that grows with the distance), started from the linear solution
  and refined by Gauss-Newton, so the result does not depend on the order of the anchors. Returns
  `nil` for fewer than 3 anchors or anchors in a line.
- **Near a beacon** (`Multilateration`): a beacon clearly nearer than the rest (within 0.5 m by
  its RSSI, the next one more than twice as far) holds the phone, counting from touching it: at
  "RSSI encostado" or stronger the phone is shown on the beacon, a little weaker within the extra
  distance (0.3 m by the model is at most 0.2 m away). The solver also halves a step that makes the
  error worse instead of stopping there, so one far beacon reading badly cannot strand the fix.
- `MotionLimit` (in `Point2D.swift`) — "Limitar pela velocidade" (on by default, 2 km/h,
  0.5–20 km/h): the position shown moves towards each new fix by at most the speed times the time
  since the last one.
- `AnchorStore` — anchor positions are entered per deployment (not a fixed layout) and persisted
  in `UserDefaults`.
- `PositioningEngine` — the contract the rest of the app depends on, the same as the Android app's
  (`:core:positioning`): `record` every advertisement, `refresh` once a second, `rangeAgain` after
  a new setup, `reset`, configured by a `PositioningSetup` (the anchors and the calibration).
  `PathLossPositioningEngine` is the app's: RSSI window → median → calibrated distance → position
  (a `PositionEstimator`, `MultilaterationEstimator` today) → speed limit. A trained model plugs in
  as another estimator or another engine; `PositioningScenarios` (tests) is what any engine has to
  pass, the same scenarios as Android's.
- `PositioningSession` — observing, live: one scanner listener feeds the engine, a timer refreshes it
  every second, and each round (with the sample count, RSSI spread and device model) goes to the API.
- `PositioningReplay` — runs a recording's rows through an engine the way the session does live, so
  what the app would have shown each second can be worked out offline (a test checks live and
  replay match). On a computer, `make android-replay` (repository root) does it over either app's
  recordings.
- `CalibrationStore` — "RSSI no centro", "RSSI encostado" and the speed limit, kept in one place: the
  Observer screen edits it and each fingerprint recording copies it into its metadata.
- `BeaconScanner` — one radio scan shared by every listener (`listen`), so the Observer screen and a
  fingerprint recording never take it from each other.

The Observer screen draws the beacons (orange), a ring per beacon at its RSSI distance with the
distance and dBm next to it, and the phone (blue) with its uncertainty, live (`PositionMapView`).
Positions can be saved and walked back to ("Locais salvos": `SavedLocationStore`,
`NavigateToLocationView`).

**Positioning API** (`PositioningReporting` / `PositioningAPIClient`) — every second the observer
posts its readings to `POST /sightings` (observer, anchor, RSSI, distance, sample count, RSSI
spread, device model) and its fix to `POST /fixes` (with the anchor count), for cross-device
aggregation (peak hours, a floor-plan heatmap). The API runs on Railway
(`https://tracker-app-ios-production.up.railway.app`) behind an `X-API-Key` header, whose value
`PositioningAPIClient` takes from the gitignored `Secrets.swift` (see "API key" above). The Android
app and the ESP32 collector post to the same API ([`../api/README.md`](../api/README.md)).

### 3. Fingerprinting data collection

**Indoor → "Coletar dados para fingerprinting"** (`FingerprintCollectorView`) records a labelled
RSSI dataset for training a fingerprinting model later. It is the iPhone counterpart of the ESP32
collector's `label` / `rec start` / `rec stop` ([`esp32-esp8266/USAGE.md`](../../esp32-esp8266/USAGE.md),
chapter 6), except that a recording lasts a set time: type the session, the point and its x/y in
metres, pick the duration (1–60 minutes), tap **Gravar por N min** and stay at the point until it
stops on its own. Every point then gets the same amount of data. **Cancelar e descartar** stops
early and deletes the file, since a shorter recording would unbalance the dataset; leaving the
screen is blocked while recording for the same reason.

When a recording ends, the screen shows how many rows each beacon produced and the rate per
second, like the ESP32's `S` lines. The app writes a row for **every advertisement CoreBluetooth
delivers**, with no sampling or deduplication. CoreBluetooth doesn't deliver every advertisement
the beacons send, though: iOS picks its own scan duty cycle (there is no API for the scan
interval/window the ESP32 collector sets), and shares the radio with Wi-Fi and other Bluetooth
traffic. The ESP32 beacons advertise 10 times a second at the default 100 ms interval, so the rate
shows what fraction reached the app.

`FingerprintRecorder` writes one CSV per recording to
`Documents/Fingerprints/<yyyyMMdd-HHmmss>_<session>_<point>.csv`, one row per advertisement
received (`FingerprintRecord`):

| Column | Content |
|---|---|
| `t_ms` | monotonic milliseconds when the advertisement arrived (`CLOCK_MONOTONIC`: never jumps, keeps counting in sleep, restarts on reboot). Order and window the rows by this one |
| `timestamp_ms` | Unix time the advertisement arrived, in milliseconds. Only for lining up recordings from different devices: the wall clock can jump |
| `node` | this phone's install ID (`DeviceIdentity.beaconID`) |
| `model` | hardware model identifier, e.g. `"iPhone15,2"` — quoted, since it contains a comma |
| `system_version` | e.g. `"iOS 26.0.1"` |
| `beacon` | the 8-hex beacon ID, from the advertisement's manufacturer data or local name |
| `rssi` | dBm, as CoreBluetooth reported it |
| `roll`, `pitch`, `yaw` | the phone's attitude in radians, as Android's `SensorManager.getOrientation()` gives it (the iOS app computes it from CoreMotion's gravity and magnetic field): `roll`/`pitch` are tilt against gravity, `yaw` is the azimuth from magnetic north, so it needs the compass calibrated (empty when there is none) |
| `relative_altitude_m`, `pressure_kpa` | barometer: metres relative to where altitude updates started, and the pressure (empty without a barometer) |
| `motion_state`, `motion_confidence` | `stationary`, `walking`, `running`, `automotive`, `cycling` or `unknown`, and 0–100 (on iOS CoreMotion only says low, medium or high: 33, 67 or 100). Empty before the permission is granted |
| `session`, `point`, `x`, `y` | the label |

When a recording runs to the end, a **`.json` with the same name** is written next to it
(`FingerprintRecordingMetadata`): the recording's start and end on both clocks
(`started_t_ms`/`ended_t_ms`, `started_timestamp_ms`/`ended_timestamp_ms`), the planned duration,
the rows per beacon, the label, the device, how the scan was done, the sensors' units, and
**`beacons`: where each beacon was** (`id`, `label`, `x`, `y`, `height_m`, the last one `null` when
not entered).

- **The window is what makes absences usable.** A beacon that iOS never delivered leaves no row,
  and the number of advertisements per beacon per second varies on its own (scan duty cycle, radio
  shared with Wi-Fi, body in the way). Without the window, "not heard during this recording" can't
  be told apart from "not part of it", and per-window counts can't be computed for the start and
  end of a recording.
- **`beacons` is a copy of the anchors (`AnchorStore`) taken when the recording starts**, not a
  reference: moving a beacon and correcting its position later doesn't rewrite older recordings,
  so each file carries the layout it was recorded with. Fingerprinting models (kNN, random forest)
  in one fixed room don't need it; models built on distances (path loss, per-beacon or per-phone
  calibration) and checking the data (RSSI falling with distance, swapped IDs, a moved beacon) do.
- **A CSV without its JSON is incomplete**: the app was killed before the time was up. The list
  marks it "Incompleta — descarte"; leave it out of the dataset.
- Sharing a recording, or "Exportar todas", sends the CSV and the JSON together (and the
  `.route.json` of a walk, below).

**Beacon positions.** The collector's **Beacons** section lists every beacon that is heard or has a
position. Tap one (outside a recording) to enter or correct its x/y and, optionally, its height
above the floor (`AnchorPositionEditor`, the same one the observer uses). Two warnings, also
summarised next to the record button, catch a layout that would go out incomplete:

- **"Sem posição cadastrada"** — heard, but with no position;
- **"Não ouvido nos últimos segundos"** — has a position, but nothing heard in the last 5 s (off,
  out of battery, or a wrong ID).

Positions have to use **the same origin and axes as the points' x/y**. A room corner works well as
(0, 0), with x and y along two walls, measured with a tape: in a 5×5 m room with one beacon at the
middle of each wall, 0.75 m in, they are (2.5, 0.75), (4.25, 2.5), (2.5, 4.25) and (0.75, 2.5). The
AR capture also works, but its origin and axes are wherever the phone was and faced when the AR
session started, so start it at that corner facing along the y wall.

**ESP32 beacons.** Give each board a fixed, readable ID of 8 hex characters (e.g. `id BEAC0001` …
`BEAC0004`, see [`esp32-esp8266/USAGE.md`](../../esp32-esp8266/USAGE.md)) and a sticker with it.
The ID names the physical board, not the spot: a replacement board gets a new ID, since boards
differ slightly in antenna and power. The phone can't read a beacon's transmit power or
advertising interval from its advertisement, so they aren't in the JSON: keep them the same on
every board (defaults `0 dBm` / `100 ms`, reported by each board at boot in its
`E,…,advertising,…` line).

**Walking recordings (route).** A recording is normally taken standing at one labelled point. For
a walk, plan a **"Rota (opcional)"** of waypoints before (or during) the recording, the first one
being where the walk starts; while recording, tap "Saindo de…" when starting to walk and
"Cheguei em…" on reaching each next waypoint ("Terminar e salvar agora" ends it early and keeps
it). The rows still carry the starting point's label; the moments each waypoint was passed go to
a **`<same name>.route.json`** (`FingerprintRoute`: the planned waypoints and the marks, on both
clocks), from which the position at each moment is interpolated afterwards. Recordings with a
route **stay on the phone and are not sent to the API**, since their rows' x/y are not where the
phone was at each moment.

- **Mergeable with the ESP32 data.** Column names match the ESP32's `R` records wherever they
  overlap, and `FingerprintLabel` applies the same rules as the ESP32's `label` command (session
  and point are 1–16 characters of `[A-Za-z0-9_-]`), so the two datasets can be concatenated.
- **Motion sensors.** Each row gets the latest attitude (`DeviceMotionReader`, 50 Hz), barometer
  reading (`AltitudeReader`) and motion activity (`MotionActivityReader`, which asks for the
  Motion & Fitness permission). Attitude tells how the phone was being held, which affects RSSI
  through antenna orientation and body shadowing; the barometer separates floors; the activity
  marks rows where the phone was not actually still.
- **Uploaded to the API, from the files.** When a recording without a route ends,
  `FingerprintUploadQueue` sends its CSV to `POST /fingerprints` in batches of 1,000
  (`RecordingUpload`), saving after each batch how many rows the API has, so a new attempt carries
  on and no row is sent twice. It waits for a network, tries again with a backoff from 30 s
  (doubling, up to 10 attempts) on a dropped connection, 408, 429 or 5xx, and gives up on other
  refusals. Each recording shows its upload (sending, attempt n, sent with its row count, or failed
  with the reason and "Tentar de novo"); deleting one stops it. The Android app does this with
  WorkManager, which also runs with the app closed; on iOS it runs with the app open, and what was
  pending when it closed goes on the next launch. The files are written either way.
- **Version 2 of the metadata** keeps the calibration the recording started with (`positioning`:
  center and touching RSSI, speed limit, the path loss model they give, the engine's window), so a
  replay places the phone as the app did. Version 1 files (no `positioning`) still read.
- **Rows reach the file once a second**, not on every advertisement (`FingerprintRecordingStore`
  keeps the files; the recorder only decides what to record and when).
- **Model and system version are on every row**, so files from different phones can be
  concatenated and still tell apart radios that read RSSI differently.
- **Getting the files off the phone:** share one from the list (AirDrop), use "Exportar todas",
  or open Files → On My iPhone → TrackerApp → Fingerprints (`UIFileSharingEnabled`), or Finder
  over USB.
- **Keep the app in the foreground.** The screen doesn't auto-lock while recording, because iOS
  stops BLE scanning in the background (the app has no `bluetooth-central` background mode).
- `BeaconScanner` drops advertisements with RSSI 127, which is CoreBluetooth's "unavailable" value.

The Android app's collector writes the same CSV and JSON; how each platform difference is handled
is in [`../android/README.md`, "Collecting the same data as the iOS app"](../android/README.md#collecting-the-same-data-as-the-ios-app).

## Project structure

```
project.yml                XcodeGen spec, with the same settings as TrackerApp.xcodeproj
Makefile                   The commands above
scripts/                   pick_device.py (which iPhone to install on) and its tests
TrackerApp/
  App/                     TrackerApp.swift (entry point, scene lifecycle), Info.plist, entitlements
  Assets.xcassets/         App icon
  Core/
    ProximityTracker.swift / ProximityTracking.swift        Handshake + UWB glue, restarts on peer loss
    BLEHandshake.swift / HandshakeChannel.swift             CoreBluetooth token exchange
    UWBManager.swift / UWBManaging.swift                    NearbyInteraction (UWB)
    DeviceIdentity.swift                                    Persisted BeaconID, model, system version
    EnvironmentValues+Managers.swift                        Protocol-based DI for the above
    EnvironmentValues+Positioning.swift                     Protocol-based DI for Positioning
    Positioning/
      BeaconID.swift / BeaconProtocol.swift / BeaconSighting.swift   ID, wire protocol, sighting + MonotonicClock
      BeaconAdvertiser.swift / BeaconAdvertising.swift       CBPeripheralManager (anchor role)
      BeaconScanner.swift / BeaconScanning.swift             CBCentralManager (observer role), shared scan
      Point2D.swift                                          Point2D, MapProjection, DecimalInput, MotionLimit
      Anchor.swift / PathLossModel.swift                     Path loss model, RSSIWindow, calibration
      Multilateration.swift                                  N-anchor weighted least-squares solver
      AnchorStore.swift                                      User-configured anchor positions
      SavedLocation.swift / SavedLocationStore.swift         "Locais salvos"
      PositioningEngine.swift / PositionEstimator.swift      The engine's contract, setup and update
      PathLossPositioningEngine.swift                        The app's engine
      PositioningSession.swift / PositioningReplay.swift     The engine live, and over a recording
      CalibrationStore.swift                                 "RSSI no centro", "RSSI encostado", speed limit
      PositioningReporting.swift / PositioningAPIClient.swift  Positioning API client (Railway)
      Secrets.swift.example                                  Template of the gitignored Secrets.swift (API key)
      FingerprintUploading.swift                             Uploads fingerprint rows for ML training
      ARPositionTracker.swift / ARPositionTracking.swift     ARKit-based anchor position capture
      DeviceMotionReader.swift / DeviceMotionReading.swift   CoreMotion orientation (roll/pitch/yaw)
      AltitudeReader.swift / AltitudeReading.swift           CoreMotion relative altitude
      MotionActivityReader.swift / MotionActivityReading.swift CoreMotion activity (stationary/walking/...)
      FingerprintRecord.swift / FingerprintRecorder.swift    Labelled RSSI dataset -> CSV + metadata (+ route)
      FingerprintCSV.swift / FingerprintRecordingStore.swift Reading recordings back; the files
      FingerprintUpload.swift                                Upload from the files, with retries
      PositioningPreviewFakes.swift                          Fakes for SwiftUI previews (DEBUG only)
  Models/                  HandshakeState, RangingState, TrackingLogEntry
  UI/
    MainView.swift / TrackingView.swift                      Main screen (Bluetooth permission check), UWB tracking
    Positioning/
      PositioningModeView.swift / AnchorBroadcastView.swift
      ObserverView.swift / AnchorPositionEditor.swift        Observer screen, live map, calibration
      NavigateToLocationView.swift                           Walking back to a saved location
      ARAnchorCaptureView.swift / FingerprintCollectorView.swift
  Tests/TrackerAppTests/   XCTest — see below
```

## Testing

`make test` (or `make ios-test` from the repository root) runs the `TrackerAppTests` target on a
simulator; it is a wrapper around `xcodebuild test`, which can also be run directly:

```bash
xcodebuild -project TrackerApp.xcodeproj -scheme TrackerApp -configuration Debug \
  -derivedDataPath .build/DerivedData -destination 'platform=iOS Simulator,name=iPhone 17' test
```

(`make test` also creates `Secrets.swift` from its example first, which the build needs; run it
once, or copy the file by hand, before calling `xcodebuild` directly.) `Product > Test` in Xcode
works too. CI (`.github/workflows/ios.yml`) runs `make test` on the first available iPhone
simulator, and `make test-scripts`. Last run (Xcode 26.6, iPhone 17 simulator): 241 tests, 0
failures, 1 skipped (`UWBManagerTests.test_prepareSession_onUnsupportedHardware_throwsUnsupported`,
which skips itself unless the device reports no UWB support).

- `ProximityTrackerTests` — the handshake → ranging flow against fake `UWBManaging` and
  `HandshakeChannel` implementations: start/stop, peer token handling, restart when the peer ends
  its session, error surfacing, pause/resume (background/foreground).
- `BLEHandshakeTests` — which side initiates the connection, oversized tokens. The CoreBluetooth
  exchange itself needs two real phones.
- `UWBManagerTests` — ranging state updates, signal loss handling, azimuth/elevation math.
- `PositioningTests` — `Multilateration` (exact/inconsistent/degenerate ranges, N > 3 anchors,
  weighting, order independence, equal RSSI from a square's corners giving its center, a beacon
  read as touching holding the phone on it, the bench square end to end, the speed limit),
  `PathLossModel` and the center-RSSI calibration, `RSSIWindow`, `MapProjection` and `DecimalInput`
  (comma or dot). In the same file, `PositioningSessionTests` (medians, stale readings, beacons
  heard at different rates, the two calibration readings, the speed limit, "Usar a leitura de
  agora", live and replay giving the same result) and `PositionMapViewTests` (rendering the map in
  light and dark, with and without a fix). The Android app's counterparts are in
  `applications/android/core/positioning` (`MultilaterationTest`, `PathLossModelTest`,
  `RssiWindowTest`, `MotionLimitTest`) and `DeviceListReducerTest`.
- `BeaconIDTests` — identity encoding/validation, and reading the ID from an advertisement (local
  name, Android's manufacturer data, which one wins).
- `FingerprintRecorderTests` — label validation, the CSV row format (quoting, empty
  sensor fields), and the recorder against fake `BeaconScanning` and sensor implementations: only
  advertisements received while recording are written, a recording stops on its own when its time
  is up, cancelling discards the file, per-beacon counts and rates, the metadata JSON (window on
  both clocks, counts, the beacon positions and the calibration copied when the recording
  started), rows flushed once a second, finished recordings handed over to be sent and deleted ones
  stopped, the beacon-layout warnings, anchors saved before `height` existed still loading, how a
  CSV without its JSON is reported, file listing and deletion, and walking routes (planning and
  editing, marking and undoing, the `.route.json`, not sending a walk). In the same file,
  `MotionActivityConfidenceTests` (low/medium/high → 33/67/100) and `DeviceMotionOrientationTests`
  (roll/pitch/yaw against Android's convention).
- `PositioningScenarios` / `PathLossPositioningScenariosTests` — what any `PositioningEngine` has to
  do (the middle for equal RSSIs, on a beacon read as touching, order and strangers changing nothing,
  stale and removed anchors left out, the speed limit, `rangeAgain`, `reset`, the API's counts);
  `PathLossPositioningEngineTests` and `PositioningReplayTests` (both in
  `PathLossPositioningEngineTests.swift`), the same cases as Android's.
- `ContractTests` — the CSV, the metadata JSON (versions 1 and 2), the JSON sent to `/sightings`,
  `/fixes` and `/fingerprints` (times with their milliseconds) and the BLE constants, against the
  Android contract tests' expected files (`ContractFixtures`): the two apps write and send the same.
- `FingerprintCSVTests`, `FingerprintRecordingStoreTests`, `RecordingUploadTests`,
  `FingerprintUploadQueueTests`, `CalibrationStoreTests`, `ScanListenersTests` — reading recordings
  back, the files (including a route next to its recording), the upload (batches, resuming, what is
  retried), the queue (backoff, waiting for a network, cancelling, resuming after a relaunch), the
  calibration settings and the shared scan.

The positioning math and engine (`Point2D`, `Anchor`, `BeaconID`, `PathLossModel`,
`Multilateration`, `PositionEstimator`, `PositioningEngine`, `PathLossPositioningEngine`,
`PositioningReplay`) depend only on Foundation (and CoreGraphics, in `Point2D.swift`), so they
typecheck outside Xcode: `swiftc -typecheck` on those nine files in `TrackerApp/Core/Positioning`
comes back clean on macOS.

## Concurrency

The app target builds with `SWIFT_STRICT_CONCURRENCY = complete` in Swift 5 language mode
(`SWIFT_VERSION = 5.0`; the test target does not set strict concurrency). Every `@Observable`
manager (`ProximityTracker`, `BLEHandshake`, `UWBManager`, `BeaconAdvertiser`, `BeaconScanner`,
`AnchorStore`, `SavedLocationStore`, `CalibrationStore`, `PositioningSession`,
`FingerprintUploadQueue`, `ARPositionTracker`, the motion sensor readers, `FingerprintRecorder`,
`BluetoothPermissionMonitor`), the `PositioningPreviewFakes`, and their matching protocols
(`ProximityTracking`, `HandshakeChannel`, `UWBManaging`, `BeaconAdvertising`, `BeaconScanning`,
`ARPositionTracking` and the sensor reading protocols) are `@MainActor` — this is true in practice
already (every delegate is registered with `queue: nil`, i.e. the main queue, and every `Timer` is
scheduled from a main-actor context), so this just makes the compiler aware of it. Timer and
CoreMotion callbacks hop back with `MainActor.assumeIsolated { ... }` (`PositioningSession`,
`FingerprintRecorder`, `DeviceMotionReader`, `AltitudeReader`, `MotionActivityReader`).
Designated initializers referenced from an `EnvironmentKey`'s `defaultValue` (a non-isolated
context) are marked `nonisolated`, along with any `private static` helper they call during `init`
(e.g. `AnchorStore.load()`). `PositioningReport`, `PositioningReportingError`, and
`PositioningReporting`/`PositioningAPIClient` are `Sendable` instead, since reporting genuinely
runs off the main actor inside `PositioningSession`'s `Task { }`.

> **Known gap: the build still has strict-concurrency warnings** (warnings, not errors, in Swift 5
> mode; each says it would be an error in Swift 6 mode). From the last build with Xcode 26.6:
>
> - The delegate conformances of `BLEHandshake` (central, peripheral and peripheral manager),
>   `UWBManager` (`NISessionDelegate`), `BeaconAdvertiser`, `BeaconScanner`,
>   `BluetoothPermissionMonitor` (`UI/MainView.swift`) and `ARPositionTracker` (`ARSessionDelegate`):
>   "conformance of '…' to protocol '…' crosses into main actor-isolated code and can cause data
>   races". The delegate methods are still plain main-actor methods; the usual fix — marking each
>   one `nonisolated` and wrapping its body in `MainActor.assumeIsolated { ... }`, an API this
>   toolchain has (the app already uses it for timers) — has not been applied to them.
> - The `nonisolated` initializers of `ProximityTracker`, `BeaconAdvertiser`, `BeaconScanner` and
>   `ARPositionTracker`, and `AnchorStore.load()`/`SavedLocationStore.load()`, touch main-actor
>   state; `BeaconScanner`'s pruning timer calls a main-actor method without `assumeIsolated`.
> - The `EnvironmentKey` `defaultValue`s of protocol type are not `Sendable`, nor is
>   `BeaconProtocol.serviceUUID` (`CBUUID`).
>
> Moving to Swift 6 language mode needs these fixed first.

## Known gaps / next steps

- **On real devices.** UWB ranging between two iPhones (BLE handshake included) was tested by the
  team and measured the distance with an error under 30 cm, by manual checks rather than a
  measurement protocol. The fingerprint collector was used with the iOS app and four ESP32 beacons
  for every collection the ML evaluation is built on (21 S1 recordings, 67 D1 recordings on 25 and
  26/11, eight walks) — see the report,
  [`docs/relatorio/relatorio.html`](../../docs/relatorio/relatorio.html) (sections 3.9, 3.10 and
  4.7). Only the unit tests on the Simulator run automatically; the CoreBluetooth exchange, UWB and
  ARKit have no automated test on a device.
- The Android app has no AR anchor capture yet (anchors are typed in by hand there), and its UWB has
  not been tried on real hardware ([`../android/README.md`](../android/README.md)).
- The path loss model is calibrated with one number for all beacons ("RSSI no centro"); boards
  that read a few dB apart still pull the fix towards the weaker one. Per-beacon calibration is a
  possible next step.
- Uploads need the real API key in the gitignored `Secrets.swift`; with the example's placeholder
  the API answers 401 (the files are still written).
- Recordings are uploaded only while the app is open (no background upload, unlike Android's
  WorkManager), and walking recordings (with a route) are not uploaded at all.
- The AR capture's origin is reset each time the AR screen opens, so anchors measured in different
  openings don't share a frame.
- The strict-concurrency warnings listed under "Concurrency".
