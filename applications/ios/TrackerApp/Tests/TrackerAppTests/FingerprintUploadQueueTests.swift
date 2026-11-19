import XCTest
@testable import TrackerApp

/// Answers each upload with the next outcome in line.
private final class ScriptedUpload: RecordingUploading, @unchecked Sendable {
    private let lock = NSLock()
    private var outcomes: [RecordingUpload.Outcome]
    private(set) var uploaded: [URL] = []
    private(set) var forgotten: [URL] = []

    init(_ outcomes: [RecordingUpload.Outcome]) {
        self.outcomes = outcomes
    }

    func upload(_ csv: URL) async -> RecordingUpload.Outcome {
        lock.withLock {
            uploaded.append(csv)
            return outcomes.isEmpty ? .uploaded(rows: 0) : outcomes.removeFirst()
        }
    }

    func forget(_ csv: URL) {
        lock.withLock { forgotten.append(csv) }
    }

    var attempts: Int { lock.withLock { uploaded.count } }
}

/// Online or not, as each test says.
private final class FakeNetwork: NetworkAvailability, @unchecked Sendable {
    private let lock = NSLock()
    private var online: Bool
    private var waiting: [CheckedContinuation<Void, Never>] = []

    init(online: Bool) {
        self.online = online
    }

    func waitUntilOnline() async {
        await withCheckedContinuation { continuation in
            lock.withLock {
                if online { continuation.resume() } else { waiting.append(continuation) }
            }
        }
    }

    func goOnline() {
        let resumed = lock.withLock {
            online = true
            defer { waiting = [] }
            return waiting
        }
        resumed.forEach { $0.resume() }
    }
}

/// Keeps how long the queue asked to wait, without waiting.
private final class FakeSleeper: @unchecked Sendable {
    private let lock = NSLock()
    private(set) var waits: [Duration] = []

    func sleep(_ duration: Duration) async {
        lock.withLock { waits.append(duration) }
    }
}

/// Finished recordings go up from their files in the background, wait for a network and try again —
/// the Android app's WorkManager scheduler, as far as iOS allows with the app open.
@MainActor
final class FingerprintUploadQueueTests: XCTestCase {
    private var directory: URL!

    override func setUp() {
        directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    }

    override func tearDown() {
        try? FileManager.default.removeItem(at: directory)
    }

    private func recording(_ name: String = "20261030-100000_S1_P3") -> StoredRecording {
        StoredRecording(csv: directory.appending(path: name + ".csv"), isComplete: true)
    }

    private func queue(_ upload: ScriptedUpload, network: FakeNetwork = FakeNetwork(online: true), sleeper: FakeSleeper = FakeSleeper()) -> FingerprintUploadQueue {
        FingerprintUploadQueue(
            upload: upload,
            network: network,
            sleep: { await sleeper.sleep($0) },
            pendingFile: directory.appending(path: "pending.json")
        )
    }

    func test_aScheduledRecording_goesUp_andSaysHowManyRows() async {
        let upload = ScriptedUpload([.uploaded(rows: 412)])
        let queue = queue(upload)

        queue.schedule(recording())
        XCTAssertEqual(queue.statuses[recording().name], .pending(attempt: 1))
        await queue.waitUntilIdle()

        XCTAssertEqual(queue.statuses[recording().name], .uploaded(rows: 412))
    }

    /// Exponential from 30 s, as WorkManager's backoff, and the attempt number shows.
    func test_aFailureWorthRetrying_isTriedAgain_waitingLongerEachTime() async {
        let upload = ScriptedUpload([.tryAgain(sent: 0, reason: "offline"), .tryAgain(sent: 0, reason: "offline"), .uploaded(rows: 3)])
        let sleeper = FakeSleeper()
        let queue = queue(upload, sleeper: sleeper)

        queue.schedule(recording())
        await queue.waitUntilIdle()

        XCTAssertEqual(upload.attempts, 3)
        XCTAssertEqual(sleeper.waits, [.seconds(30), .seconds(60)])
        XCTAssertEqual(queue.statuses[recording().name], .uploaded(rows: 3))
    }

    func test_afterTenAttempts_itGivesUp_withTheLastReason() async {
        let upload = ScriptedUpload(Array(repeating: .tryAgain(sent: 0, reason: "the API answered 503"), count: 10))
        let queue = queue(upload)

        queue.schedule(recording())
        await queue.waitUntilIdle()

        XCTAssertEqual(upload.attempts, 10)
        XCTAssertEqual(queue.statuses[recording().name], .failed(reason: "the API answered 503"))
    }

    func test_aRefusal_failsAtOnce_andRetrySendsItAgain() async {
        let upload = ScriptedUpload([.failed(reason: "the API refused the rows (401)"), .uploaded(rows: 5)])
        let queue = queue(upload)
        queue.schedule(recording())
        await queue.waitUntilIdle()
        XCTAssertEqual(queue.statuses[recording().name], .failed(reason: "the API refused the rows (401)"))

        queue.retry(recording())
        await queue.waitUntilIdle()

        XCTAssertEqual(queue.statuses[recording().name], .uploaded(rows: 5))
    }

    /// Time without a network doesn't count as an attempt.
    func test_withoutANetwork_itWaits_withoutUsingUpAttempts() async {
        let upload = ScriptedUpload([.uploaded(rows: 7)])
        let network = FakeNetwork(online: false)
        let queue = queue(upload, network: network)

        queue.schedule(recording())
        await Task.yield()
        XCTAssertEqual(upload.attempts, 0)
        XCTAssertEqual(queue.statuses[recording().name], .pending(attempt: 1))

        network.goOnline()
        await queue.waitUntilIdle()

        XCTAssertEqual(upload.attempts, 1)
        XCTAssertEqual(queue.statuses[recording().name], .uploaded(rows: 7))
    }

    func test_cancelling_forgetsTheRecordingsUpload() async {
        let upload = ScriptedUpload([.uploaded(rows: 1)])
        let network = FakeNetwork(online: false)
        let queue = queue(upload, network: network)
        queue.schedule(recording())

        queue.cancel(recording())
        network.goOnline()
        await queue.waitUntilIdle()

        XCTAssertNil(queue.statuses[recording().name])
        XCTAssertEqual(upload.attempts, 0)
        XCTAssertEqual(upload.forgotten, [recording().csv])
    }

    func test_schedulingOneAlreadyOnItsWay_leavesItBe() async {
        let upload = ScriptedUpload([.uploaded(rows: 1), .uploaded(rows: 1)])
        let queue = queue(upload)

        queue.schedule(recording())
        queue.schedule(recording())
        await queue.waitUntilIdle()

        XCTAssertEqual(upload.attempts, 1)
    }

    /// The app was closed with an upload pending: the next launch sends it.
    func test_anUploadPendingWhenTheAppClosed_goesOnTheNextLaunch() async {
        let network = FakeNetwork(online: false)
        let first = queue(ScriptedUpload([]), network: network)
        first.schedule(recording())

        let upload = ScriptedUpload([.uploaded(rows: 9)])
        let relaunched = queue(upload)
        relaunched.resume(among: [recording(), recording("20261030-110000_S1_P4")])
        await relaunched.waitUntilIdle()

        XCTAssertEqual(upload.uploaded, [recording().csv])
        XCTAssertEqual(relaunched.statuses[recording().name], .uploaded(rows: 9))
    }
}
