import Foundation
import Observation
import os

/// Records every advertisement the scanner hears, labelled with where the phone is, to train a
/// fingerprinting model. Each recording lasts a set time and stops on its own, so every point gets the
/// same amount of data: one row per advertisement (see `FingerprintRecord`), plus the recording's
/// window and context (`FingerprintRecordingMetadata`) once it ends. The recorder keeps what to record
/// and when; where the recordings live is `FingerprintRecordingStore`'s, and sending them to the API is
/// `FingerprintUploadScheduling`'s — the split of the Android app's recorder.
@Observable
@MainActor
final class FingerprintRecorder {
    private static let logger = Logger(subsystem: "com.airtagclone.TrackerApp", category: "FingerprintRecorder")
    /// Rows wait in memory and reach the file at most this often, not on every advertisement.
    static let flushInterval: TimeInterval = 1

    struct ActiveRecording {
        let label: FingerprintLabel
        let startedAt: Date
        let endsAt: Date
        /// `startedAt` on the rows' monotonic clock.
        let startedMonotonicMs: Int64
        /// The beacons' positions and the calibration when the recording started: a copy, so moving a
        /// beacon or recalibrating later doesn't rewrite it.
        let setup: PositioningSetup
    }

    /// The recording in progress; nil when not recording.
    private(set) var activeRecording: ActiveRecording?
    /// Rows recorded so far by the recording in progress.
    private(set) var recordsPerBeacon: [BeaconID: Int] = [:]
    /// What the last recording that ran to the end captured.
    private(set) var lastRecording: FingerprintRecordingSummary?
    /// The recordings on this phone, newest first.
    private(set) var recordings: [StoredRecording]
    private(set) var errorMessage: String?

    let node: BeaconID
    let model: String
    let systemVersion: String

    var isRecording: Bool { activeRecording != nil }

    /// The planned route for walking recordings; empty for a recording standing at one point.
    private(set) var route: [RouteWaypoint] = []
    /// When the recording in progress passed each waypoint, in order.
    private(set) var marks: [RouteMark] = []
    /// The waypoint to pass next: the first one of the route not marked yet.
    var nextWaypoint: RouteWaypoint? { marks.count < route.count ? route[marks.count] : nil }

    /// The route can be planned and extended before and during a recording.
    func addWaypoint(_ waypoint: RouteWaypoint) {
        route.append(waypoint)
    }

    func removeWaypoints(at offsets: IndexSet) {
        for index in offsets.sorted(by: >) where route.indices.contains(index) { route.remove(at: index) }
    }

    /// `List.onMove`'s convention: `destination` is the index before which the moved waypoints land, counted
    /// before they are taken out.
    func moveWaypoints(from source: IndexSet, to destination: Int) {
        let moving = source.sorted().filter(route.indices.contains).map { route[$0] }
        let insertAt = destination - source.filter { $0 < destination }.count
        removeWaypoints(at: source)
        route.insert(contentsOf: moving, at: min(max(insertAt, 0), route.count))
    }

    /// Records that the phone is at the next waypoint now: leaving the origin for the first one, arriving
    /// at each of the others.
    func markNextWaypoint() {
        guard activeRecording != nil, let waypoint = nextWaypoint else { return }
        marks.append(RouteMark(point: waypoint.point, x: waypoint.x, y: waypoint.y, tMs: MonotonicClock.nowMs(), timestampMs: Self.unixMs(Date())))
    }

    /// For a mark tapped at the wrong moment: that waypoint becomes the next one again.
    func undoLastMark() {
        guard activeRecording != nil, !marks.isEmpty else { return }
        marks.removeLast()
    }

    /// Ends the recording in progress now and keeps it, as if its time were up: a walk ends when the last
    /// waypoint is passed, not when the timer runs out. (`cancelRecording()` is the one that discards.)
    func finishNow() {
        guard activeRecording != nil else { return }
        finishRecording()
    }
    var recordCount: Int { recordsPerBeacon.values.reduce(0, +) }

    @ObservationIgnored private let scanner: any BeaconScanning
    @ObservationIgnored private let deviceMotion: any DeviceMotionReading
    @ObservationIgnored private let altimeter: any AltitudeReading
    @ObservationIgnored private let motionActivity: any MotionActivityReading
    @ObservationIgnored private let store: any FingerprintRecordingStore
    /// Where finished recordings go to be sent to the API. Nil just means "don't upload": the files are
    /// written either way.
    @ObservationIgnored private let uploads: (any FingerprintUploadScheduling)?
    /// The anchors and the calibration now (`CalibrationStore.positioningSetup` in the app), copied into
    /// each recording.
    @ObservationIgnored private let setup: @MainActor () -> PositioningSetup

    @ObservationIgnored private var listener: ScanListener?
    @ObservationIgnored private var writer: (any FingerprintRecordingWriter)?
    @ObservationIgnored private var endTask: Task<Void, Never>?
    @ObservationIgnored private var flushTimer: Timer?

    init(
        scanner: any BeaconScanning,
        deviceMotion: any DeviceMotionReading,
        altimeter: any AltitudeReading,
        motionActivity: any MotionActivityReading,
        store: any FingerprintRecordingStore = CSVFingerprintRecordingStore(),
        uploads: (any FingerprintUploadScheduling)? = nil,
        setup: @escaping @MainActor () -> PositioningSetup = { PositioningSetup() },
        node: BeaconID = DeviceIdentity.beaconID,
        model: String = DeviceIdentity.model,
        systemVersion: String = DeviceIdentity.systemVersion
    ) {
        self.scanner = scanner
        self.deviceMotion = deviceMotion
        self.altimeter = altimeter
        self.motionActivity = motionActivity
        self.store = store
        self.uploads = uploads
        self.setup = setup
        self.node = node
        self.model = model
        self.systemVersion = systemVersion
        do {
            recordings = try store.list()
        } catch {
            Self.logger.error("could not list the recordings: \(error.localizedDescription, privacy: .public)")
            recordings = []
            errorMessage = "Não foi possível listar as gravações: \(error.localizedDescription)"
        }
    }

    /// Positioned beacons that aren't heard right now, and heard beacons without a position.
    var layoutCheck: BeaconLayoutCheck {
        BeaconLayoutCheck(anchors: setup().anchors, heard: scanner.sightings.keys)
    }

    /// Starts listening to the beacons and the sensors; nothing is recorded until
    /// `startRecording(label:duration:)`.
    func start() {
        listener?.cancel()
        listener = scanner.listen { [weak self] sighting in
            self?.record(sighting)
        }
        deviceMotion.start()
        altimeter.start()
        motionActivity.start()
    }

    /// Stops listening. A recording still in progress is discarded, as with `cancelRecording()`.
    func stop() {
        cancelRecording()
        listener?.cancel()
        listener = nil
        deviceMotion.stop()
        altimeter.stop()
        motionActivity.stop()
    }

    /// Records every advertisement for `duration` seconds, then stops on its own.
    func startRecording(label: FingerprintLabel, duration: TimeInterval) {
        cancelRecording()
        marks = []
        errorMessage = nil
        let startedAt = Date()
        do {
            writer = try store.create(label: label, startedAt: startedAt)
        } catch {
            Self.logger.error("could not create the recording: \(error.localizedDescription, privacy: .public)")
            errorMessage = "Não foi possível criar o arquivo: \(error.localizedDescription)"
            return
        }
        activeRecording = ActiveRecording(
            label: label,
            startedAt: startedAt,
            endsAt: startedAt.addingTimeInterval(duration),
            startedMonotonicMs: MonotonicClock.nowMs(),
            setup: setup()
        )
        flushTimer = Timer.scheduledTimer(withTimeInterval: Self.flushInterval, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.flush() }
        }
        endTask = Task { [weak self] in
            try? await Task.sleep(for: .seconds(duration))
            guard !Task.isCancelled else { return }
            self?.finishRecording()
        }
    }

    /// Stops the recording in progress early and deletes it: a recording that didn't last its full
    /// time would leave that point with less data than the others.
    func cancelRecording() {
        guard activeRecording != nil else { return }
        stopTimers()
        writer?.discard()
        writer = nil
        activeRecording = nil
        recordsPerBeacon = [:]
        marks = []
    }

    /// Deletes a recording's files, and stops sending it.
    func deleteRecording(_ recording: StoredRecording) {
        uploads?.cancel(recording)
        do {
            try store.delete(recording)
            recordings.removeAll { $0 == recording }
        } catch {
            errorMessage = "Não foi possível apagar \(recording.csv.lastPathComponent): \(error.localizedDescription)"
        }
    }

    private func finishRecording() {
        guard let activeRecording, let writer else { return }
        stopTimers()
        self.writer = nil
        let endedAt = Date()
        let endedMonotonicMs = MonotonicClock.nowMs()
        let walk = route.isEmpty ? nil : FingerprintRoute(
            csvFile: writer.recording.csv.lastPathComponent, session: activeRecording.label.session, planned: route, marks: marks)
        var finished = writer.recording
        do {
            finished = try writer.finish(metadata: metadata(for: activeRecording, csv: writer.recording.csv, endedAt: endedAt, endedMonotonicMs: endedMonotonicMs), route: walk)
        } catch {
            // The CSV is kept: its rows are fine, it just lacks the window and context.
            Self.logger.error("could not finish the recording: \(error.localizedDescription, privacy: .public)")
            errorMessage = "Gravação salva, mas sem os metadados: \(error.localizedDescription)"
        }
        recordings.insert(finished, at: 0)
        lastRecording = FingerprintRecordingSummary(
            file: finished.csv,
            label: activeRecording.label,
            duration: endedAt.timeIntervalSince(activeRecording.startedAt),
            recordsPerBeacon: recordsPerBeacon
        )
        self.activeRecording = nil
        recordsPerBeacon = [:]
        marks = []
        // A walk's rows carry the starting point, not where the phone was at each moment: they stay on the
        // phone, out of the API's training data.
        if finished.isComplete, walk == nil { uploads?.schedule(finished) }
    }

    private func metadata(for recording: ActiveRecording, csv: URL, endedAt: Date, endedMonotonicMs: Int64) -> FingerprintRecordingMetadata {
        FingerprintRecordingMetadata(
            schemaVersion: FingerprintRecordingMetadata.currentSchemaVersion,
            platform: "iOS",
            node: node.value,
            model: model,
            systemVersion: systemVersion,
            session: recording.label.session,
            point: recording.label.point,
            x: recording.label.x,
            y: recording.label.y,
            csvFile: csv.lastPathComponent,
            startedTMs: recording.startedMonotonicMs,
            endedTMs: endedMonotonicMs,
            startedTimestampMs: Self.unixMs(recording.startedAt),
            endedTimestampMs: Self.unixMs(endedAt),
            plannedDurationS: recording.endsAt.timeIntervalSince(recording.startedAt),
            recordsPerBeacon: Dictionary(uniqueKeysWithValues: recordsPerBeacon.map { ($0.key.value, $0.value) }),
            scanAPI: "CoreBluetooth scanForPeripherals, service UUID filter, allow duplicates, foreground",
            orientationConvention: "radians, as the Android app's SensorManager.getOrientation(): yaw=azimuth (0 = the top of the phone toward magnetic north, positive clockwise seen from above), then pitch (-pi/2 held upright, top up) and roll (positive when the right edge goes down), from CMDeviceMotion gravity and magnetic field in the xMagneticNorthZVertical frame; yaw is tied to magnetic north and needs the compass calibrated",
            orientationRateHz: 1 / DeviceMotionReader.updateInterval,
            altitudeConvention: "metres, CMAltimeter relativeAltitude — relative to wherever altitude updates started this run of the app, not sea level or a floor number; pressure in kPa",
            motionActivityConvention: "CMMotionActivity state (stationary/walking/running/automotive/cycling/unknown) and confidence on the Android app's 0-100 scale; CoreMotion only reports low/medium/high, mapped to 33/67/100; an empty row value means no update had arrived yet or authorization wasn't granted, not literally 'unknown'",
            beacons: recording.setup.anchors
                .sorted { $0.id.value < $1.id.value }
                .map(FingerprintRecordingMetadata.Beacon.init),
            positioning: FingerprintRecordingMetadata.Positioning(recording.setup)
        )
    }

    private static func unixMs(_ date: Date) -> Int64 {
        Int64((date.timeIntervalSince1970 * 1000).rounded())
    }

    private func stopTimers() {
        endTask?.cancel()
        endTask = nil
        flushTimer?.invalidate()
        flushTimer = nil
    }

    /// Writes the rows kept since the last flush; a failed write discards the recording.
    private func flush() {
        do {
            try writer?.flush()
        } catch {
            Self.logger.error("write failed, discarding the recording: \(error.localizedDescription, privacy: .public)")
            cancelRecording()
            errorMessage = "Gravação interrompida e descartada: \(error.localizedDescription)"
        }
    }

    private func record(_ sighting: BeaconSighting) {
        guard let activeRecording, let writer else { return }
        writer.append(FingerprintRecord(
            monotonicMs: sighting.monotonicMs,
            seenAt: sighting.seenAt,
            node: node,
            model: model,
            systemVersion: systemVersion,
            beacon: sighting.beaconID,
            rssi: sighting.rssi,
            orientation: deviceMotion.latest,
            altitude: altimeter.latest,
            motionActivity: motionActivity.latest,
            label: activeRecording.label
        ))
        recordsPerBeacon[sighting.beaconID, default: 0] += 1
    }
}

/// What a finished recording captured, like the ESP32 collector's `S` lines.
struct FingerprintRecordingSummary: Equatable {
    let file: URL
    let label: FingerprintLabel
    /// Seconds actually recorded.
    let duration: TimeInterval
    let recordsPerBeacon: [BeaconID: Int]

    var recordCount: Int { recordsPerBeacon.values.reduce(0, +) }

    /// Rows logged per second for `beacon`. Compared with how often the beacon advertises (10 times
    /// a second at the ESP32's default 100 ms interval), it shows how many of its advertisements
    /// iOS actually delivered.
    func ratePerSecond(of beacon: BeaconID) -> Double {
        duration > 0 ? Double(recordsPerBeacon[beacon] ?? 0) / duration : 0
    }
}
