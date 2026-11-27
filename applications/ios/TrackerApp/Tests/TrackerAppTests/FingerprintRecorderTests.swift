import CoreMotion
import XCTest
@testable import TrackerApp

@MainActor
private final class FakeScanner: BeaconScanning {
    private let radio = FakeBeaconScanning()
    var sightings: [BeaconID: BeaconSighting] { radio.sightings }
    var isBluetoothUnavailable = false
    var isScanning: Bool { radio.isScanning }

    func listen(_ onSighting: @escaping @MainActor (BeaconSighting) -> Void) -> ScanListener {
        radio.listen(onSighting)
    }

    func deliver(_ beacon: BeaconID, rssi: Int, at date: Date = Date(), monotonicMs: Int64 = MonotonicClock.nowMs()) {
        radio.emit(BeaconSighting(beaconID: beacon, rssi: rssi, seenAt: date, monotonicMs: monotonicMs))
    }
}

@MainActor
private final class FakeDeviceMotion: DeviceMotionReading {
    var latest: DeviceMotionSample?
    private(set) var isRunning = false

    func start() { isRunning = true }
    func stop() { isRunning = false }
}

@MainActor
private final class FakeAltimeter: AltitudeReading {
    var latest: AltitudeSample?
    private(set) var isRunning = false

    func start() { isRunning = true }
    func stop() { isRunning = false }
}

@MainActor
private final class FakeMotionActivity: MotionActivityReading {
    var latest: MotionActivitySample?
    private(set) var isRunning = false

    func start() { isRunning = true }
    func stop() { isRunning = false }
}

/// Keeps what the recorder handed over to be sent.
@MainActor
private final class FakeUploads: FingerprintUploadScheduling {
    private(set) var scheduled: [StoredRecording] = []
    private(set) var cancelled: [StoredRecording] = []

    func schedule(_ recording: StoredRecording) { scheduled.append(recording) }
    func cancel(_ recording: StoredRecording) { cancelled.append(recording) }
}

@MainActor
final class FingerprintRecorderTests: XCTestCase {
    private let node = BeaconID(hex: "9F3C1A02")!
    private let beaconA = BeaconID(hex: "1A2B3C4D")!
    private let beaconB = BeaconID(hex: "B7E2F910")!

    private var directory: URL!
    private var scanner: FakeScanner!
    private var deviceMotion: FakeDeviceMotion!
    private var altimeter: FakeAltimeter!
    private var motionActivity: FakeMotionActivity!
    private var uploads: FakeUploads!
    /// What the recorder sees as the positioned beacons (the app's `AnchorStore.anchors`).
    private var anchors: [Anchor] = []
    /// The calibration the recorder sees (the app's `CalibrationStore`).
    private var calibration = PositioningSetup()
    private var sut: FingerprintRecorder!

    override func setUp() {
        super.setUp()
        directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        scanner = FakeScanner()
        deviceMotion = FakeDeviceMotion()
        altimeter = FakeAltimeter()
        motionActivity = FakeMotionActivity()
        uploads = FakeUploads()
        anchors = []
        calibration = PositioningSetup()
        sut = makeRecorder()
    }

    override func tearDown() {
        sut.stop()
        sut = nil
        try? FileManager.default.removeItem(at: directory)
        super.tearDown()
    }

    private func makeRecorder() -> FingerprintRecorder {
        FingerprintRecorder(
            scanner: scanner,
            deviceMotion: deviceMotion,
            altimeter: altimeter,
            motionActivity: motionActivity,
            store: CSVFingerprintRecordingStore(directory: directory),
            uploads: uploads,
            setup: { [weak self] in
                var setup = self?.calibration ?? PositioningSetup()
                setup.anchors = self?.anchors ?? []
                return setup
            },
            node: node,
            model: "iPhone15,2",
            systemVersion: "iOS 26.0.1"
        )
    }

    private func lines(of url: URL) throws -> [String] {
        try String(contentsOf: url, encoding: .utf8).split(separator: "\n").map(String.init)
    }

    private let label = FingerprintLabel(session: "S1", point: "P3", x: 2, y: 4.5)!
    /// Short enough to keep the tests fast; `waitForTheRecordingToEnd()` gives it plenty of slack.
    private let shortDuration: TimeInterval = 0.05

    private func waitForTheRecordingToEnd() async throws {
        let deadline = Date().addingTimeInterval(2)
        while sut.isRecording && Date() < deadline {
            try await Task.sleep(for: .milliseconds(10))
        }
        XCTAssertFalse(sut.isRecording, "the recording should have stopped on its own")
    }

    private func recordedFiles() throws -> [String] {
        try FileManager.default.contentsOfDirectory(atPath: directory.path())
    }

    // MARK: - FingerprintLabel

    func test_label_acceptsTheSameTokensAsTheESP32Collector() {
        XCTAssertNotNil(FingerprintLabel(session: "S1", point: "P3", x: 2.0, y: 4.5))
        XCTAssertNotNil(FingerprintLabel(session: "sala_2-b", point: String(repeating: "9", count: 16), x: -1, y: 0))
    }

    func test_label_rejectsTokensThatCouldBreakARowOrAFileName() {
        XCTAssertNil(FingerprintLabel(session: "", point: "P3", x: 0, y: 0))
        XCTAssertNil(FingerprintLabel(session: "S1", point: String(repeating: "9", count: 17), x: 0, y: 0))
        XCTAssertNil(FingerprintLabel(session: "S,1", point: "P3", x: 0, y: 0))
        XCTAssertNil(FingerprintLabel(session: "S1", point: "P 3", x: 0, y: 0))
        XCTAssertNil(FingerprintLabel(session: "S1", point: "P3/x", x: 0, y: 0))
        XCTAssertNil(FingerprintLabel(session: "sessão", point: "P3", x: 0, y: 0))
    }

    func test_label_rejectsNonFiniteCoordinates() {
        XCTAssertNil(FingerprintLabel(session: "S1", point: "P3", x: .nan, y: 0))
        XCTAssertNil(FingerprintLabel(session: "S1", point: "P3", x: 0, y: .infinity))
    }

    // MARK: - FingerprintRecord

    func test_csvLine_quotesTheModelIdentifier_whichContainsAComma() {
        let record = FingerprintRecord(
            monotonicMs: 86_400_123,
            seenAt: Date(timeIntervalSince1970: 1_700_000_000.123),
            node: node,
            model: "iPhone15,2",
            systemVersion: "iOS 26.0.1",
            beacon: beaconA,
            rssi: -61,
            orientation: DeviceMotionSample(roll: 0.01, pitch: -0.02, yaw: -0.999),
            altitude: nil,
            motionActivity: nil,
            label: FingerprintLabel(session: "S1", point: "P3", x: 2, y: 4.5)!
        )

        XCTAssertEqual(
            record.csvLine,
            "86400123,1700000000123,9F3C1A02,\"iPhone15,2\",\"iOS 26.0.1\",1A2B3C4D,-61,0.0100,-0.0200,-0.9990,,,,,S1,P3,2.00,4.50"
        )
    }

    func test_csvLine_leavesTheSensorFieldsEmpty_whenThereIsNoReading() {
        let record = FingerprintRecord(
            monotonicMs: 5,
            seenAt: Date(timeIntervalSince1970: 0),
            node: node,
            model: "iPhone15,2",
            systemVersion: "iOS 26.0.1",
            beacon: beaconA,
            rssi: -61,
            orientation: nil,
            altitude: nil,
            motionActivity: nil,
            label: FingerprintLabel(session: "S1", point: "P3", x: 0, y: 0)!
        )

        XCTAssertEqual(record.csvLine, "5,0,9F3C1A02,\"iPhone15,2\",\"iOS 26.0.1\",1A2B3C4D,-61,,,,,,,,S1,P3,0.00,0.00")
    }

    func test_csvLine_hasAsManyFieldsAsTheHeader() {
        let record = FingerprintRecord(
            monotonicMs: 0,
            seenAt: Date(),
            node: node,
            model: "iPhone",
            systemVersion: "iOS 26.0.1",
            beacon: beaconA,
            rssi: -61,
            orientation: nil,
            altitude: nil,
            motionActivity: nil,
            label: FingerprintLabel(session: "S1", point: "P3", x: 0, y: 0)!
        )

        XCTAssertEqual(
            record.csvLine.split(separator: ",", omittingEmptySubsequences: false).count,
            FingerprintRecord.csvHeader.split(separator: ",").count
        )
    }

    // MARK: - FingerprintRecorder

    func test_start_listensToTheBeaconsAndTheSensors() {
        sut.start()

        XCTAssertTrue(scanner.isScanning)
        XCTAssertTrue(deviceMotion.isRunning)
        XCTAssertTrue(altimeter.isRunning)
        XCTAssertTrue(motionActivity.isRunning)
        XCTAssertFalse(sut.isRecording)
    }

    func test_stop_detachesFromTheScanner_andStopsTheSensors() {
        sut.start()

        sut.stop()

        XCTAssertFalse(scanner.isScanning, "the recorder stopped listening")
        XCTAssertFalse(deviceMotion.isRunning)
        XCTAssertFalse(altimeter.isRunning)
        XCTAssertFalse(motionActivity.isRunning)
    }

    func test_recording_lastsTheRequestedTime() throws {
        sut.startRecording(label: label, duration: 120)

        let recording = try XCTUnwrap(sut.activeRecording)
        XCTAssertEqual(recording.label, label)
        XCTAssertEqual(recording.endsAt.timeIntervalSince(recording.startedAt), 120, accuracy: 1e-6)
    }

    func test_recording_stopsOnItsOwn_whenTheTimeIsUp() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        XCTAssertTrue(sut.isRecording)

        try await waitForTheRecordingToEnd()

        XCTAssertEqual(sut.recordings.count, 1)
        XCTAssertTrue(try XCTUnwrap(sut.recordings.first).csv.lastPathComponent.hasSuffix("_S1_P3.csv"))
    }

    func test_recording_writesTheHeader_thenOneRowPerAdvertisement() async throws {
        sut.start()
        scanner.deliver(beaconA, rssi: -50)  // before recording: not written
        deviceMotion.latest = DeviceMotionSample(roll: 0, pitch: 0, yaw: -1)

        sut.startRecording(label: label, duration: shortDuration)
        scanner.deliver(beaconA, rssi: -61, at: Date(timeIntervalSince1970: 1), monotonicMs: 501)
        scanner.deliver(beaconB, rssi: -72, at: Date(timeIntervalSince1970: 2), monotonicMs: 1502)
        scanner.deliver(beaconA, rssi: -63, at: Date(timeIntervalSince1970: 3), monotonicMs: 2503)
        try await waitForTheRecordingToEnd()
        scanner.deliver(beaconA, rssi: -50)  // after recording: not written

        let url = try XCTUnwrap(sut.recordings.first).csv
        XCTAssertEqual(try lines(of: url), [
            FingerprintRecord.csvHeader,
            "501,1000,9F3C1A02,\"iPhone15,2\",\"iOS 26.0.1\",1A2B3C4D,-61,0.0000,0.0000,-1.0000,,,,,S1,P3,2.00,4.50",
            "1502,2000,9F3C1A02,\"iPhone15,2\",\"iOS 26.0.1\",B7E2F910,-72,0.0000,0.0000,-1.0000,,,,,S1,P3,2.00,4.50",
            "2503,3000,9F3C1A02,\"iPhone15,2\",\"iOS 26.0.1\",1A2B3C4D,-63,0.0000,0.0000,-1.0000,,,,,S1,P3,2.00,4.50",
        ])
    }

    func test_finishedRecording_writesItsMetadataNextToTheCSV() async throws {
        sut.start()
        let before = MonotonicClock.nowMs()
        sut.startRecording(label: label, duration: shortDuration)
        scanner.deliver(beaconA, rssi: -61)
        scanner.deliver(beaconA, rssi: -62)
        scanner.deliver(beaconB, rssi: -70)
        try await waitForTheRecordingToEnd()

        let recording = try XCTUnwrap(sut.recordings.first)
        let csv = recording.csv
        let json = recording.metadata
        XCTAssertEqual(json.lastPathComponent, csv.deletingPathExtension().lastPathComponent + ".json")
        XCTAssertTrue(recording.isComplete)
        XCTAssertEqual(recording.files, [csv, json])

        let metadata = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(contentsOf: json)) as? [String: Any])
        XCTAssertEqual(metadata["schema_version"] as? Int, FingerprintRecordingMetadata.currentSchemaVersion)
        XCTAssertEqual(metadata["platform"] as? String, "iOS")
        XCTAssertEqual(metadata["node"] as? String, "9F3C1A02")
        XCTAssertEqual(metadata["model"] as? String, "iPhone15,2")
        XCTAssertEqual(metadata["session"] as? String, "S1")
        XCTAssertEqual(metadata["point"] as? String, "P3")
        XCTAssertEqual(metadata["x"] as? Double, 2)
        XCTAssertEqual(metadata["y"] as? Double, 4.5)
        XCTAssertEqual(metadata["csv_file"] as? String, csv.lastPathComponent)
        XCTAssertEqual(metadata["records_per_beacon"] as? [String: Int], ["1A2B3C4D": 2, "B7E2F910": 1])
        XCTAssertEqual(try XCTUnwrap(metadata["planned_duration_s"] as? Double), shortDuration, accuracy: 1e-6)

        let startedTMs = try XCTUnwrap(metadata["started_t_ms"] as? Int64)
        let endedTMs = try XCTUnwrap(metadata["ended_t_ms"] as? Int64)
        XCTAssertGreaterThanOrEqual(startedTMs, before)
        XCTAssertGreaterThanOrEqual(endedTMs - startedTMs, Int64(shortDuration * 1000))
        let startedTimestampMs = try XCTUnwrap(metadata["started_timestamp_ms"] as? Int64)
        let endedTimestampMs = try XCTUnwrap(metadata["ended_timestamp_ms"] as? Int64)
        XCTAssertGreaterThanOrEqual(endedTimestampMs, startedTimestampMs)
        XCTAssertNotNil(metadata["orientation_convention"] as? String)
        XCTAssertEqual(metadata["orientation_rate_hz"] as? Double, 50)
        XCTAssertNotNil(metadata["altitude_convention"] as? String)
        XCTAssertNotNil(metadata["motion_activity_convention"] as? String)
    }

    func test_metadata_copiesTheBeaconPositionsAsTheyWereWhenTheRecordingStarted() async throws {
        anchors = [
            Anchor(id: beaconB, label: "direita", position: Point2D(x: 4.25, y: 2.5)),
            Anchor(id: beaconA, label: "baixo", position: Point2D(x: 2.5, y: 0.75), height: 2.1),
        ]
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        // Moved once the recording is under way: the recording keeps the position it started with.
        anchors[1] = Anchor(id: beaconA, label: "baixo", position: Point2D(x: 9, y: 9))
        try await waitForTheRecordingToEnd()

        let metadata = try metadataObject(of: XCTUnwrap(sut.recordings.first))
        let beacons = try XCTUnwrap(metadata["beacons"] as? [[String: Any]])
        XCTAssertEqual(beacons.map { $0["id"] as? String }, ["1A2B3C4D", "B7E2F910"], "sorted by ID")
        XCTAssertEqual(beacons[0]["label"] as? String, "baixo")
        XCTAssertEqual(beacons[0]["x"] as? Double, 2.5)
        XCTAssertEqual(beacons[0]["y"] as? Double, 0.75)
        XCTAssertEqual(beacons[0]["height_m"] as? Double, 2.1)
        XCTAssertEqual(beacons[1]["label"] as? String, "direita")
        XCTAssertEqual(beacons[1]["x"] as? Double, 4.25)
        XCTAssertTrue(beacons[1]["height_m"] is NSNull, "an unknown height is written as null, not left out")
    }

    func test_metadata_hasAnEmptyBeaconList_whenNoPositionWasEntered() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        try await waitForTheRecordingToEnd()

        let metadata = try metadataObject(of: XCTUnwrap(sut.recordings.first))
        XCTAssertEqual((metadata["beacons"] as? [Any])?.count, 0)
    }

    private func metadataObject(of recording: StoredRecording) throws -> [String: Any] {
        let data = try Data(contentsOf: recording.metadata)
        return try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
    }

    /// Version 2: the calibration at the start goes with the recording, so it can be replayed exactly.
    func test_metadata_keepsTheCalibrationTheRecordingStartedWith() async throws {
        anchors = [
            Anchor(id: beaconA, label: "A", position: Point2D(x: 0, y: 0)),
            Anchor(id: beaconB, label: "B", position: Point2D(x: 2.5, y: 0)),
        ]
        calibration = PositioningSetup(centerRSSI: -72, touchRSSI: -38, maxSpeedKmh: nil)
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        calibration.centerRSSI = -90  // recalibrated during the recording: not what it started with
        try await waitForTheRecordingToEnd()

        let read = try FingerprintRecordingMetadata.decode(Data(contentsOf: XCTUnwrap(sut.recordings.first).metadata))
        let setup = try XCTUnwrap(read.positioningSetup)
        XCTAssertEqual(read.schemaVersion, 2)
        XCTAssertEqual(setup.centerRSSI, -72)
        XCTAssertEqual(setup.touchRSSI, -38)
        XCTAssertNil(setup.maxSpeedKmh, "the speed limit was off")
        XCTAssertEqual(setup.anchors.map(\.id), [beaconA, beaconB])
        XCTAssertEqual(read.positioning?.rssiWindowMs, PathLossPositioningEngine.rssiWindowMs)
    }

    /// Rows wait in memory and reach the file once a second, not one write per advertisement.
    func test_rowsReachTheFileOnceASecond_whileRecording() async throws {
        sut.start()
        sut.startRecording(label: label, duration: 120)
        scanner.deliver(beaconA, rssi: -61)
        let csv = try XCTUnwrap(try recordedFiles().first.map { directory.appending(path: $0) })
        XCTAssertEqual(try lines(of: csv), [FingerprintRecord.csvHeader], "not on every advertisement")

        try await Task.sleep(for: .seconds(FingerprintRecorder.flushInterval + 0.3))

        XCTAssertEqual(try lines(of: csv).count, 2)
    }

    // MARK: - Fingerprint upload

    func test_aFinishedRecording_isHandedOverToBeSent() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        scanner.deliver(beaconA, rssi: -61)
        try await waitForTheRecordingToEnd()

        XCTAssertEqual(uploads.scheduled, [try XCTUnwrap(sut.recordings.first)])
    }

    func test_aCancelledRecording_isNotSent() throws {
        sut.start()
        sut.startRecording(label: label, duration: 120)
        scanner.deliver(beaconA, rssi: -61)

        sut.cancelRecording()

        XCTAssertTrue(uploads.scheduled.isEmpty)
    }

    func test_withoutUploads_aRecordingIsStillWritten() async throws {
        let recorderWithoutUpload = FingerprintRecorder(
            scanner: scanner,
            deviceMotion: deviceMotion,
            altimeter: altimeter,
            motionActivity: motionActivity,
            store: CSVFingerprintRecordingStore(directory: directory),
            uploads: nil,
            node: node,
            model: "iPhone15,2",
            systemVersion: "iOS 26.0.1"
        )
        recorderWithoutUpload.start()
        recorderWithoutUpload.startRecording(label: label, duration: shortDuration)
        scanner.deliver(beaconA, rssi: -61)
        let deadline = Date().addingTimeInterval(2)
        while recorderWithoutUpload.isRecording && Date() < deadline {
            try await Task.sleep(for: .milliseconds(10))
        }

        XCTAssertFalse(recorderWithoutUpload.isRecording)
        XCTAssertEqual(recorderWithoutUpload.recordings.count, 1)
    }

    func test_deletingARecording_stopsSendingIt() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        try await waitForTheRecordingToEnd()
        let recording = try XCTUnwrap(sut.recordings.first)

        sut.deleteRecording(recording)

        XCTAssertEqual(uploads.cancelled, [recording])
    }

    // MARK: - Beacon layout

    func test_layoutCheck_reportsHeardBeaconsWithoutAPosition_andPositionedOnesNotHeard() {
        let beaconC = BeaconID(hex: "BEAC0003")!
        anchors = [
            Anchor(id: beaconA, label: "A", position: Point2D(x: 0, y: 0)),
            Anchor(id: beaconC, label: "C", position: Point2D(x: 1, y: 1)),
        ]
        scanner.deliver(beaconA, rssi: -60)
        scanner.deliver(beaconB, rssi: -70)

        let check = sut.layoutCheck

        XCTAssertEqual(check.withoutPosition, [beaconB])
        XCTAssertEqual(check.notHeard, [beaconC])
        XCTAssertFalse(check.isComplete)
    }

    func test_layoutCheck_isComplete_whenTheHeardAndPositionedBeaconsMatch() {
        anchors = [Anchor(id: beaconA, label: "A", position: Point2D(x: 0, y: 0))]
        scanner.deliver(beaconA, rssi: -60)

        XCTAssertTrue(sut.layoutCheck.isComplete)
    }

    /// The shape anchors were saved in before `height` existed.
    private struct AnchorWithoutHeight: Encodable {
        let id: BeaconID
        let label: String
        let position: Point2D
    }

    func test_anchorsSavedBeforeTheHeightExisted_stillLoad() throws {
        let saved = try JSONEncoder().encode([AnchorWithoutHeight(id: beaconA, label: "A", position: Point2D(x: 2.5, y: 0.75))])

        let loaded = try JSONDecoder().decode([Anchor].self, from: saved)

        XCTAssertEqual(loaded, [Anchor(id: beaconA, label: "A", position: Point2D(x: 2.5, y: 0.75), height: nil)])
    }

    func test_recordingWithoutMetadata_isTheOnlyFileOfItself() throws {
        // A CSV left behind by an app that was killed mid-recording.
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let orphan = directory.appending(path: "20261022-143005_S1_P3.csv")
        try Data((FingerprintRecord.csvHeader + "\n").utf8).write(to: orphan)

        let relaunched = makeRecorder()

        XCTAssertEqual(relaunched.recordings.map(\.csv.lastPathComponent), [orphan.lastPathComponent])
        XCTAssertEqual(relaunched.recordings.first?.files.map(\.lastPathComponent), [orphan.lastPathComponent])
        XCTAssertEqual(relaunched.recordings.first?.isComplete, false)
    }

    func test_finishedRecording_summarisesWhatEachBeaconDelivered() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        scanner.deliver(beaconA, rssi: -61)
        scanner.deliver(beaconA, rssi: -62)
        scanner.deliver(beaconB, rssi: -70)
        XCTAssertEqual(sut.recordCount, 3)

        try await waitForTheRecordingToEnd()

        let summary = try XCTUnwrap(sut.lastRecording)
        XCTAssertEqual(summary.label, label)
        XCTAssertEqual(summary.file, sut.recordings.first?.csv)
        XCTAssertEqual(summary.recordsPerBeacon, [beaconA: 2, beaconB: 1])
        XCTAssertGreaterThanOrEqual(summary.duration, shortDuration)
        XCTAssertEqual(summary.ratePerSecond(of: beaconA), 2 / summary.duration, accuracy: 1e-9)
        XCTAssertEqual(sut.recordCount, 0, "the live counts belong to the next recording")
    }

    func test_summary_ratePerSecond() {
        let summary = FingerprintRecordingSummary(
            file: directory,
            label: label,
            duration: 60,
            recordsPerBeacon: [beaconA: 540]
        )

        XCTAssertEqual(summary.ratePerSecond(of: beaconA), 9.0)
        XCTAssertEqual(summary.ratePerSecond(of: beaconB), 0.0)
    }

    func test_cancelRecording_discardsTheFile() throws {
        sut.start()
        sut.startRecording(label: label, duration: 120)
        scanner.deliver(beaconA, rssi: -61)

        sut.cancelRecording()

        XCTAssertFalse(sut.isRecording)
        XCTAssertEqual(sut.recordCount, 0)
        XCTAssertNil(sut.lastRecording)
        XCTAssertTrue(sut.recordings.isEmpty)
        XCTAssertEqual(try recordedFiles(), [])
    }

    func test_cancelledRecording_doesNotFinishLater() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        sut.cancelRecording()

        try await Task.sleep(for: .seconds(shortDuration * 4))

        XCTAssertNil(sut.lastRecording)
        XCTAssertTrue(sut.recordings.isEmpty)
    }

    func test_stop_whileRecording_discardsIt() throws {
        sut.start()
        sut.startRecording(label: label, duration: 120)
        scanner.deliver(beaconA, rssi: -61)

        sut.stop()

        XCTAssertFalse(sut.isRecording)
        XCTAssertEqual(try recordedFiles(), [])
    }

    func test_previousRecordings_areListedOnTheNextLaunch() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        try await waitForTheRecordingToEnd()
        let recorded = try XCTUnwrap(sut.recordings.first)

        let relaunched = makeRecorder()

        XCTAssertEqual(relaunched.recordings, [recorded])
    }

    func test_deleteRecording_removesTheFile_andItsMetadata() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        try await waitForTheRecordingToEnd()
        let recording = try XCTUnwrap(sut.recordings.first)

        sut.deleteRecording(recording)

        XCTAssertTrue(sut.recordings.isEmpty)
        XCTAssertFalse(FileManager.default.fileExists(atPath: recording.csv.path()))
        XCTAssertEqual(try recordedFiles(), [])
    }

    // MARK: - Route: walking past planned points

    private func waypoint(_ point: String, _ x: Double, _ y: Double) -> RouteWaypoint {
        RouteWaypoint(point: point, x: x, y: y)!
    }

    private func routeJSON(of recording: StoredRecording) throws -> [String: Any] {
        try XCTUnwrap(JSONSerialization.jsonObject(with: Data(contentsOf: recording.route)) as? [String: Any])
    }

    func test_waypoint_acceptsTheSameTokensAsAPoint_andFiniteCoordinates() {
        XCTAssertNotNil(RouteWaypoint(point: "L41", x: -2, y: 3.5))
        XCTAssertNil(RouteWaypoint(point: "L 41", x: 0, y: 0))
        XCTAssertNil(RouteWaypoint(point: "", x: 0, y: 0))
        XCTAssertNil(RouteWaypoint(point: "L41", x: .nan, y: 0))
    }

    func test_route_isPlannedInOrder_andCanBeEdited() {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.addWaypoint(waypoint("L41", -2, 4.5))
        sut.addWaypoint(waypoint("L50", 2, 4.5))

        sut.moveWaypoints(from: IndexSet(integer: 2), to: 1)
        sut.removeWaypoints(at: IndexSet(integer: 0))

        XCTAssertEqual(sut.route.map(\.point), ["L50", "L41"])
    }

    func test_marking_recordsTheNextWaypoint_onTheRowsClock() throws {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.addWaypoint(waypoint("L41", -2, 4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        let before = MonotonicClock.nowMs()

        XCTAssertEqual(sut.nextWaypoint?.point, "L01")
        sut.markNextWaypoint()
        XCTAssertEqual(sut.nextWaypoint?.point, "L41")
        sut.markNextWaypoint()

        XCTAssertNil(sut.nextWaypoint)
        XCTAssertEqual(sut.marks.map(\.point), ["L01", "L41"])
        XCTAssertEqual(sut.marks.map(\.x), [-2, -2])
        XCTAssertGreaterThanOrEqual(try XCTUnwrap(sut.marks.first).tMs, before)
        XCTAssertLessThanOrEqual(sut.marks[0].tMs, sut.marks[1].tMs)
    }

    func test_marking_doesNothing_whenNotRecording_orPastTheLastWaypoint() {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.markNextWaypoint()
        XCTAssertTrue(sut.marks.isEmpty)

        sut.start()
        sut.startRecording(label: label, duration: 120)
        sut.markNextWaypoint()
        sut.markNextWaypoint()
        XCTAssertEqual(sut.marks.count, 1)
    }

    func test_undo_forgetsTheLastMark_andThatWaypointIsNextAgain() {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.addWaypoint(waypoint("L41", -2, 4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        sut.markNextWaypoint()
        sut.markNextWaypoint()

        sut.undoLastMark()

        XCTAssertEqual(sut.marks.map(\.point), ["L01"])
        XCTAssertEqual(sut.nextWaypoint?.point, "L41")
    }

    func test_waypointsAddedDuringTheRecording_joinTheRoute() {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        sut.markNextWaypoint()

        sut.addWaypoint(waypoint("L41", -2, 4.5))

        XCTAssertEqual(sut.nextWaypoint?.point, "L41")
    }

    func test_finishNow_endsEarly_andKeepsTheRecording() throws {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        scanner.deliver(beaconA, rssi: -61)
        sut.markNextWaypoint()

        sut.finishNow()

        XCTAssertFalse(sut.isRecording)
        let recording = try XCTUnwrap(sut.recordings.first)
        XCTAssertTrue(recording.isComplete)
        XCTAssertEqual(try lines(of: recording.csv).count, 2)
        XCTAssertNotNil(sut.lastRecording)
    }

    func test_aRecordingWithARoute_writesTheRouteNextToIt() throws {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.addWaypoint(waypoint("L41", -2, 4.5))
        sut.addWaypoint(waypoint("L50", 2, 4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        sut.markNextWaypoint()
        sut.markNextWaypoint()
        sut.finishNow()

        let recording = try XCTUnwrap(sut.recordings.first)
        XCTAssertTrue(recording.hasRoute)
        XCTAssertEqual(recording.route.lastPathComponent, recording.csv.deletingPathExtension().lastPathComponent + ".route.json")
        XCTAssertEqual(recording.files, [recording.csv, recording.metadata, recording.route])

        let json = try routeJSON(of: recording)
        XCTAssertEqual(json["schema_version"] as? Int, 1)
        XCTAssertEqual(json["csv_file"] as? String, recording.csv.lastPathComponent)
        XCTAssertEqual(json["session"] as? String, "S1")
        let planned = try XCTUnwrap(json["planned"] as? [[String: Any]])
        XCTAssertEqual(planned.map { $0["point"] as? String }, ["L01", "L41", "L50"])
        let marks = try XCTUnwrap(json["marks"] as? [[String: Any]])
        XCTAssertEqual(marks.map { $0["point"] as? String }, ["L01", "L41"])
        XCTAssertEqual(marks.first?["y"] as? Double, -4.5)
        XCTAssertNotNil(marks.first?["t_ms"] as? Int64)
        XCTAssertNotNil(marks.first?["timestamp_ms"] as? Int64)
    }

    /// Its rows carry the starting point's x, y, not where the phone was at each moment: sending them to the
    /// API would put wrong labels into the training data there.
    func test_aRecordingWithARoute_isNotSent() throws {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        sut.markNextWaypoint()
        sut.finishNow()

        XCTAssertTrue(uploads.scheduled.isEmpty)
    }

    func test_aRecordingWithoutARoute_hasNoRouteFile() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        try await waitForTheRecordingToEnd()

        let recording = try XCTUnwrap(sut.recordings.first)
        XCTAssertFalse(recording.hasRoute)
        XCTAssertFalse(FileManager.default.fileExists(atPath: recording.route.path()))
        XCTAssertEqual(recording.files, [recording.csv, recording.metadata])
    }

    func test_aNewRecording_startsWithNoMarks() {
        sut.addWaypoint(waypoint("L01", -2, -4.5))
        sut.start()
        sut.startRecording(label: label, duration: 120)
        sut.markNextWaypoint()
        sut.cancelRecording()

        sut.startRecording(label: label, duration: 120)

        XCTAssertTrue(sut.marks.isEmpty)
        XCTAssertEqual(sut.nextWaypoint?.point, "L01")
    }

    // MARK: - Listing the recordings

    /// A first launch has no folder yet: that is an empty list, not a problem.
    func test_noRecordingsFolderYet_isNotAnError() {
        XCTAssertTrue(sut.recordings.isEmpty)
        XCTAssertNil(sut.errorMessage)
    }

    /// The same tolerance as the Android recorder: a folder that can't be read must not look like "no
    /// recordings" without saying so.
    func test_aFolderThatCantBeListed_isReported() throws {
        try Data().write(to: directory)  // a file where the folder should be

        let relaunched = makeRecorder()

        XCTAssertTrue(relaunched.recordings.isEmpty)
        XCTAssertNotNil(relaunched.errorMessage)
    }

    // MARK: - The metadata describes the Android-compatible sensor values

    func test_metadata_saysTheSensorValuesFollowTheAndroidApp() async throws {
        sut.start()
        sut.startRecording(label: label, duration: shortDuration)
        try await waitForTheRecordingToEnd()

        let json = try XCTUnwrap(sut.recordings.first).metadata
        let metadata = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(contentsOf: json)) as? [String: Any])
        let orientation = try XCTUnwrap(metadata["orientation_convention"] as? String)
        let motion = try XCTUnwrap(metadata["motion_activity_convention"] as? String)
        XCTAssertTrue(orientation.contains("SensorManager.getOrientation"), orientation)
        XCTAssertTrue(orientation.contains("magnetic north"), orientation)
        XCTAssertTrue(motion.contains("0-100"), motion)
    }
}

// MARK: - Sensor values the same as Android's

final class MotionActivityConfidenceTests: XCTestCase {
    /// CoreMotion only says low, medium or high; Android's `DetectedActivity` says 0 to 100. The three
    /// levels are the thirds of that scale, so a row's `motion_confidence` reads the same on both.
    func test_theThreeLevels_areThirdsOfAndroidsZeroToHundredScale() {
        XCTAssertEqual(MotionActivityReader.percent(for: .low), 33)
        XCTAssertEqual(MotionActivityReader.percent(for: .medium), 67)
        XCTAssertEqual(MotionActivityReader.percent(for: .high), 100)
    }
}

/// `SensorManager.getOrientation()`'s roll, pitch and yaw (azimuth) from what CoreMotion reports in the
/// phone's own axes: gravity and Earth's magnetic field. The expected angles are what the Android
/// formulas give for each pose, worked out by hand from where the phone's axes point in the world.
final class DeviceMotionOrientationTests: XCTestCase {
    /// East, north, up.
    private typealias Direction = (e: Double, n: Double, u: Double)

    /// Earth's field in the northern hemisphere: mostly north, pointing down (µT).
    private let earthField: Direction = (0, 20, -25)
    private let c45 = cos(Double.pi / 4)
    private let c30 = cos(Double.pi / 6)
    private let s30 = sin(Double.pi / 6)

    private func dot(_ a: Direction, _ b: Direction) -> Double { a.e * b.e + a.n * b.n + a.u * b.u }

    /// What CoreMotion reports for a phone whose x (right), y (top) and z (out of the screen) axes
    /// point along the given world directions.
    private func reading(x: Direction, y: Direction, z: Direction, field: Direction? = nil) -> DeviceMotionSample? {
        let up: Direction = (0, 0, 1)
        let field = field ?? earthField
        return DeviceMotionSample(
            gravity: CMAcceleration(x: -dot(up, x), y: -dot(up, y), z: -dot(up, z)),
            magneticField: CMMagneticField(x: dot(field, x), y: dot(field, y), z: dot(field, z))
        )
    }

    private func assertAngles(_ sample: DeviceMotionSample?, roll: Double, pitch: Double, yaw: Double, file: StaticString = #filePath, line: UInt = #line) throws {
        let sample = try XCTUnwrap(sample, file: file, line: line)
        XCTAssertEqual(sample.roll, roll, accuracy: 1e-9, "roll", file: file, line: line)
        XCTAssertEqual(sample.pitch, pitch, accuracy: 1e-9, "pitch", file: file, line: line)
        XCTAssertEqual(sample.yaw, yaw, accuracy: 1e-9, "yaw", file: file, line: line)
    }

    func test_lyingFaceUp_withTheTopToTheNorth_isAllZero() throws {
        try assertAngles(reading(x: (1, 0, 0), y: (0, 1, 0), z: (0, 0, 1)), roll: 0, pitch: 0, yaw: 0)
    }

    func test_turningTheTopToTheEast_isAQuarterTurnClockwise() throws {
        try assertAngles(reading(x: (0, -1, 0), y: (1, 0, 0), z: (0, 0, 1)), roll: 0, pitch: 0, yaw: .pi / 2)
    }

    func test_turningTheTopToTheWest_isAQuarterTurnTheOtherWay() throws {
        try assertAngles(reading(x: (0, 1, 0), y: (-1, 0, 0), z: (0, 0, 1)), roll: 0, pitch: 0, yaw: -.pi / 2)
    }

    func test_raisingTheTop45Degrees_isANegativePitch() throws {
        try assertAngles(reading(x: (1, 0, 0), y: (0, c45, c45), z: (0, -c45, c45)), roll: 0, pitch: -.pi / 4, yaw: 0)
    }

    func test_lowering_theRightEdge30Degrees_isAPositiveRoll() throws {
        try assertAngles(reading(x: (c30, 0, -s30), y: (0, 1, 0), z: (s30, 0, c30)), roll: .pi / 6, pitch: 0, yaw: 0)
    }

    func test_heldUpright_isAPitchOfMinusNinetyDegrees() throws {
        let sample = try XCTUnwrap(reading(x: (1, 0, 0), y: (0, 0, 1), z: (0, -1, 0)))
        XCTAssertEqual(sample.pitch, -.pi / 2, accuracy: 1e-9)
        XCTAssertEqual(sample.roll, 0, accuracy: 1e-9)
    }

    /// Android's `getRotationMatrix` gives up when the field is (almost) parallel to gravity or absent:
    /// there is no horizontal direction to take the yaw from.
    func test_withoutAHorizontalFieldToTakeTheYawFrom_thereIsNoSample() {
        XCTAssertNil(reading(x: (1, 0, 0), y: (0, 1, 0), z: (0, 0, 1), field: (0, 0, -30)))
        XCTAssertNil(reading(x: (1, 0, 0), y: (0, 1, 0), z: (0, 0, 1), field: (0, 0, 0)))
    }
}
