import XCTest
@testable import TrackerApp

/// The API that answers what each test says, and keeps what it accepted.
private actor FakeAPI: FingerprintUploading {
    private(set) var batches: [[FingerprintRecord]] = []
    /// Errors to throw, one per call, before accepting again.
    private var failures: [Error]

    init(failing failures: [Error] = []) {
        self.failures = failures
    }

    func upload(_ records: [FingerprintRecord]) async throws {
        if !failures.isEmpty { throw failures.removeFirst() }
        batches.append(records)
    }

    var rows: Int { batches.reduce(0) { $0 + $1.count } }
}

/// Sends one recording's rows from its CSV, in batches, and never sends a row twice: the Android
/// app's `RecordingUpload`.
final class RecordingUploadTests: XCTestCase {
    private var directory: URL!
    private var progress: URL!

    override func setUp() {
        directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        progress = directory.appending(path: "progress")
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    }

    override func tearDown() {
        try? FileManager.default.removeItem(at: directory)
    }

    private func csv(rows: Int) throws -> URL {
        let url = directory.appending(path: "20261030-100000_S1_P3.csv")
        let label = FingerprintLabel(session: "S1", point: "P3", x: 1, y: 2)!
        let lines = (0..<rows).map { index in
            FingerprintRecord(
                monotonicMs: Int64(index), seenAt: Date(timeIntervalSince1970: 1_767_323_045), node: BeaconID(hex: "AABBCCDD")!,
                model: "iPhone17,2", systemVersion: "iOS 26.0", beacon: BeaconID(hex: "9F3C1A02")!, rssi: -60 - index % 10,
                orientation: nil, altitude: nil, motionActivity: nil, label: label
            ).csvLine
        }
        try Data(([FingerprintRecord.csvHeader] + lines).joined(separator: "\n").utf8).write(to: url)
        return url
    }

    func test_everyRowGoesUp_inBatches() async throws {
        let api = FakeAPI()
        let upload = RecordingUpload(api: api, progressDirectory: progress, batchSize: 4)

        let outcome = await upload.upload(try csv(rows: 10))

        XCTAssertEqual(outcome, .uploaded(rows: 10))
        let sizes = await api.batches.map(\.count)
        XCTAssertEqual(sizes, [4, 4, 2])
    }

    /// The API keeps every row it is sent, so a new attempt carries on from what it already has.
    func test_aNewAttempt_carriesOnFromWhereTheLastStopped_withoutSendingARowTwice() async throws {
        let file = try csv(rows: 10)
        // First attempt: one batch goes, then the API is down.
        let first = await RecordingUpload(
            api: FakeAPIAfter(batches: 1, then: PositioningReportingError.serverError(statusCode: 503)),
            progressDirectory: progress,
            batchSize: 4
        ).upload(file)
        XCTAssertEqual(first, .tryAgain(sent: 4, reason: "the API answered 503"))
        let api = FakeAPI()

        let second = await RecordingUpload(api: api, progressDirectory: progress, batchSize: 4).upload(file)

        XCTAssertEqual(second, .uploaded(rows: 10))
        let sentAgain = await api.rows
        XCTAssertEqual(sentAgain, 6, "only the rows the API didn't have")
    }

    func test_noNetwork_andABusyOrDownAPI_areWorthTryingAgain() async throws {
        let file = try csv(rows: 3)
        for error: Error in [URLError(.notConnectedToInternet), URLError(.timedOut)]
            + [408, 429, 500, 503].map({ PositioningReportingError.serverError(statusCode: $0) }) {
            try? FileManager.default.removeItem(at: progress)
            let outcome = await RecordingUpload(api: FakeAPI(failing: [error]), progressDirectory: progress).upload(file)
            guard case .tryAgain(sent: 0, _) = outcome else { return XCTFail("\(error): \(outcome)") }
        }
    }

    /// A refused key or a malformed row won't go through however often it is tried.
    func test_otherRefusals_andAnUnreadableOrDeletedRecording_giveUp() async throws {
        let file = try csv(rows: 3)
        let refused = await RecordingUpload(api: FakeAPI(failing: [PositioningReportingError.serverError(statusCode: 401)]), progressDirectory: progress).upload(file)
        XCTAssertEqual(refused, .failed(reason: "the API refused the rows (401)"))

        try Data("not a recording".utf8).write(to: file)
        let unreadable = await RecordingUpload(api: FakeAPI(), progressDirectory: progress).upload(file)
        guard case .failed = unreadable else { return XCTFail("unreadable: \(unreadable)") }

        try FileManager.default.removeItem(at: file)
        let deleted = await RecordingUpload(api: FakeAPI(), progressDirectory: progress).upload(file)
        XCTAssertEqual(deleted, .failed(reason: "the recording was deleted"))
    }

    func test_forgetting_startsTheNextUploadFromTheTop() async throws {
        let file = try csv(rows: 5)
        _ = await RecordingUpload(api: FakeAPIAfter(batches: 1, then: URLError(.timedOut)), progressDirectory: progress, batchSize: 2).upload(file)
        let upload = RecordingUpload(api: FakeAPI(), progressDirectory: progress, batchSize: 2)

        upload.forget(file)

        let outcome = await upload.upload(file)
        XCTAssertEqual(outcome, .uploaded(rows: 5))
    }
}

/// Accepts `batches` batches, then throws `error` for good.
private actor FakeAPIAfter: FingerprintUploading {
    private var remaining: Int
    private let error: Error

    init(batches: Int, then error: Error) {
        remaining = batches
        self.error = error
    }

    func upload(_ records: [FingerprintRecord]) async throws {
        guard remaining > 0 else { throw error }
        remaining -= 1
    }
}
