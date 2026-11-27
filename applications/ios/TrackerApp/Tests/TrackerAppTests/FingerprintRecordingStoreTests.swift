import XCTest
@testable import TrackerApp

/// The recordings behind a storage interface, kept as before: a CSV per recording and its metadata
/// JSON once it finished (the Android app's `CsvFingerprintRecordingStore`).
@MainActor
final class FingerprintRecordingStoreTests: XCTestCase {
    private var directory: URL!
    private var store: CSVFingerprintRecordingStore!
    private let label = FingerprintLabel(session: "S1", point: "P3", x: 1, y: 2)!

    override func setUp() {
        directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        store = CSVFingerprintRecordingStore(directory: directory)
    }

    override func tearDown() {
        try? FileManager.default.removeItem(at: directory)
    }

    private func row(_ rssi: Int) -> FingerprintRecord {
        FingerprintRecord(
            monotonicMs: 1_000, seenAt: Date(timeIntervalSince1970: 1_767_323_045), node: BeaconID(hex: "AABBCCDD")!,
            model: "iPhone17,2", systemVersion: "iOS 26.0", beacon: BeaconID(hex: "9F3C1A02")!, rssi: rssi,
            orientation: nil, altitude: nil, motionActivity: nil, label: label
        )
    }

    private func metadata(for recording: StoredRecording) -> FingerprintRecordingMetadata {
        FingerprintRecordingMetadata(
            schemaVersion: 2, platform: "iOS", node: "AABBCCDD", model: "iPhone17,2", systemVersion: "iOS 26.0",
            session: "S1", point: "P3", x: 1, y: 2, csvFile: recording.csv.lastPathComponent,
            startedTMs: 0, endedTMs: 60_000, startedTimestampMs: 0, endedTimestampMs: 60_000, plannedDurationS: 60,
            recordsPerBeacon: ["9F3C1A02": 2], scanAPI: "scan", orientationConvention: "o", orientationRateHz: 50,
            altitudeConvention: "a", motionActivityConvention: "m", beacons: []
        )
    }

    func test_aRecordingIsNamedAfterItsStart_andItsLabel() throws {
        let writer = try store.create(label: label, startedAt: Date(timeIntervalSince1970: 1_767_323_045))

        XCTAssertTrue(writer.recording.name.hasSuffix("_S1_P3"))
        XCTAssertEqual(writer.recording.csv.pathExtension, "csv")
        writer.discard()
    }

    /// Rows wait in memory until a flush, at most once a second (the recorder's), not one write per
    /// advertisement.
    func test_rowsReachTheFileOnFlush_afterTheHeader() throws {
        let writer = try store.create(label: label, startedAt: Date())
        writer.append(row(-60))
        writer.append(row(-61))
        XCTAssertEqual(try String(contentsOf: writer.recording.csv, encoding: .utf8), FingerprintRecord.csvHeader + "\n", "not flushed yet")

        try writer.flush()

        let lines = try String(contentsOf: writer.recording.csv, encoding: .utf8).split(separator: "\n")
        XCTAssertEqual(lines.count, 3)
        XCTAssertEqual(String(lines[1]), row(-60).csvLine)
        writer.discard()
    }

    func test_finishing_writesTheRemainingRows_andTheMetadata_whichMakesItComplete() throws {
        let writer = try store.create(label: label, startedAt: Date())
        writer.append(row(-60))

        let finished = try writer.finish(metadata: metadata(for: writer.recording))

        XCTAssertTrue(finished.isComplete)
        XCTAssertEqual(finished.files.map(\.pathExtension), ["csv", "json"])
        XCTAssertEqual(try FingerprintCSV.records(in: String(contentsOf: finished.csv, encoding: .utf8)).count, 1)
        XCTAssertEqual(try store.list(), [finished])
    }

    func test_discarding_deletesTheFile() throws {
        let writer = try store.create(label: label, startedAt: Date())
        writer.append(row(-60))

        writer.discard()

        XCTAssertTrue(try store.list().isEmpty)
        XCTAssertFalse(FileManager.default.fileExists(atPath: writer.recording.csv.path()))
    }

    /// The app was killed before the time was up: a CSV without its JSON is listed as incomplete, to
    /// leave out of the dataset, and exported alone.
    func test_aCSVWithoutItsMetadata_isAnIncompleteRecording() throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let orphan = directory.appending(path: "20261022-143005_S1_P3.csv")
        try Data((FingerprintRecord.csvHeader + "\n").utf8).write(to: orphan)

        let listed = try XCTUnwrap(store.list().first)

        XCTAssertFalse(listed.isComplete)
        XCTAssertEqual(listed.files.map(\.lastPathComponent), ["20261022-143005_S1_P3.csv"])
    }

    func test_recordingsAreListedNewestFirst_andDeletingTakesTheMetadataToo() throws {
        let older = try store.create(label: label, startedAt: Date(timeIntervalSince1970: 1_767_323_045))
        let olderDone = try older.finish(metadata: metadata(for: older.recording))
        let newer = try store.create(label: label, startedAt: Date(timeIntervalSince1970: 1_767_323_145))
        let newerDone = try newer.finish(metadata: metadata(for: newer.recording))
        XCTAssertEqual(try store.list(), [newerDone, olderDone])

        try store.delete(newerDone)

        XCTAssertEqual(try store.list(), [olderDone])
        XCTAssertFalse(FileManager.default.fileExists(atPath: newerDone.files[1].path()))
    }

    /// A walk recorded along a route: the route goes in its own file, next to the CSV and the JSON, which
    /// other tools read by name and so don't see it.
    func test_finishingWithARoute_writesItNextToTheRecording_andDeletingRemovesIt() throws {
        let writer = try store.create(label: label, startedAt: Date())
        writer.append(row(-60))
        let route = FingerprintRoute(
            csvFile: writer.recording.csv.lastPathComponent,
            session: "S1",
            planned: [RouteWaypoint(point: "L01", x: -2, y: -4.5)!],
            marks: [RouteMark(point: "L01", x: -2, y: -4.5, tMs: 1_000, timestampMs: 1_767_323_045_000)]
        )

        let finished = try writer.finish(metadata: metadata(for: writer.recording), route: route)

        XCTAssertTrue(finished.hasRoute)
        XCTAssertEqual(finished.files.map(\.lastPathComponent).map { $0.components(separatedBy: ".").dropFirst().joined(separator: ".") }, ["csv", "json", "route.json"])
        XCTAssertEqual(try store.list(), [finished])
        XCTAssertEqual(try FingerprintRoute.decode(Data(contentsOf: finished.route)), route)

        try store.delete(finished)

        XCTAssertFalse(FileManager.default.fileExists(atPath: finished.route.path()))
    }

    /// Nothing recorded yet is no folder at all, which is not an error.
    func test_aFolderThatDoesntExistYet_hasNoRecordings() throws {
        XCTAssertEqual(try store.list(), [])
    }

    /// A folder that can't be read is told apart from an empty one, so the app can say so.
    func test_aFolderThatCantBeRead_isAnError() throws {
        try Data().write(to: directory)  // a file where the folder should be

        XCTAssertThrowsError(try store.list())
    }
}
