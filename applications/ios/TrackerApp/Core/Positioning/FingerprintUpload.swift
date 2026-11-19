import Foundation
import Network
import Observation
import os

/// How a recording's upload to the API is going.
enum UploadStatus: Equatable {
    /// Waiting for a network or for its next try, or sending. `attempt` counts from 1.
    case pending(attempt: Int)
    /// Every row is in the API.
    case uploaded(rows: Int)
    /// It won't go through on its own; `reason` says why.
    case failed(reason: String)
}

/// Where a finished recording is handed to be sent: `FingerprintUploadQueue` in the app.
@MainActor
protocol FingerprintUploadScheduling: AnyObject {
    func schedule(_ recording: StoredRecording)
    /// The recording is being deleted.
    func cancel(_ recording: StoredRecording)
}

/// Sends one recording's rows to the API from its file.
protocol RecordingUploading: Sendable {
    func upload(_ csv: URL) async -> RecordingUpload.Outcome
    /// Forgets how far `csv`'s upload got: the recording is being deleted.
    func forget(_ csv: URL)
}

/// Sends one recording's rows to the API from its CSV, in batches: the Android app's
/// `RecordingUpload`. The API keeps every row it is sent, so a batch sent twice would be in the dataset
/// twice: how many rows it has accepted is written after each batch, and a new attempt carries on from
/// there. The rows go at the CSV's precision, the same as the dataset.
struct RecordingUpload: RecordingUploading {
    enum Outcome: Equatable {
        /// Every row is in the API: `rows` in all.
        case uploaded(rows: Int)
        /// Worth trying again later — no network, or the API down or busy. `sent` rows are in.
        case tryAgain(sent: Int, reason: String)
        /// Won't go through however often it is tried.
        case failed(reason: String)
    }

    /// A long recording is tens of thousands of rows, too many for one request.
    static let defaultBatchSize = 1_000

    /// Next to the app's other support files, out of the backups (it only means something on this phone).
    static var defaultProgressDirectory: URL {
        URL.applicationSupportDirectory.appending(path: "FingerprintUploads/progress", directoryHint: .isDirectory)
    }

    let api: any FingerprintUploading
    let progressDirectory: URL
    let batchSize: Int

    init(api: any FingerprintUploading, progressDirectory: URL = RecordingUpload.defaultProgressDirectory, batchSize: Int = RecordingUpload.defaultBatchSize) {
        self.api = api
        self.progressDirectory = progressDirectory
        self.batchSize = batchSize
    }

    func upload(_ csv: URL) async -> Outcome {
        guard FileManager.default.fileExists(atPath: csv.path()) else { return .failed(reason: "the recording was deleted") }
        let progress = progressFile(for: csv)
        var sent = sentRows(progress)
        do {
            let records = try FingerprintCSV.records(in: String(contentsOf: csv, encoding: .utf8))
            var start = min(sent, records.count)
            while start < records.count {
                let end = min(start + batchSize, records.count)
                try await api.upload(Array(records[start..<end]))
                sent = end
                try writeSentRows(sent, to: progress)
                start = end
            }
            return .uploaded(rows: sent)
        } catch let error as FingerprintCSV.ReadError {
            return .failed(reason: "the recording can't be read (\(error))")
        } catch PositioningReportingError.serverError(let statusCode) {
            if statusCode == 408 || statusCode == 429 || statusCode >= 500 {
                return .tryAgain(sent: sent, reason: "the API answered \(statusCode)")
            }
            return .failed(reason: "the API refused the rows (\(statusCode))")
        } catch {
            // The network, mostly: no connection, a timeout, a dropped connection.
            return .tryAgain(sent: sent, reason: error.localizedDescription)
        }
    }

    func forget(_ csv: URL) {
        try? FileManager.default.removeItem(at: progressFile(for: csv))
    }

    private func progressFile(for csv: URL) -> URL {
        progressDirectory.appending(path: csv.deletingPathExtension().lastPathComponent + ".sent")
    }

    private func sentRows(_ progress: URL) -> Int {
        (try? String(contentsOf: progress, encoding: .utf8)).flatMap { Int($0.trimmingCharacters(in: .whitespacesAndNewlines)) } ?? 0
    }

    /// Written whole or not at all, so a crash in the middle never leaves a wrong count.
    private func writeSentRows(_ rows: Int, to progress: URL) throws {
        try FileManager.default.createDirectory(at: progressDirectory, withIntermediateDirectories: true)
        try Data(String(rows).utf8).write(to: progress, options: .atomic)
    }
}

/// Whether the phone can reach the internet now.
protocol NetworkAvailability: Sendable {
    /// Returns at once when online, otherwise as soon as a network comes up.
    func waitUntilOnline() async
}

/// `NWPathMonitor`'s view of the network.
final class SystemNetworkAvailability: NetworkAvailability, @unchecked Sendable {
    private let monitor = NWPathMonitor()
    private let lock = NSLock()
    private var online = false
    private var waiting: [CheckedContinuation<Void, Never>] = []

    init() {
        monitor.pathUpdateHandler = { [weak self] path in self?.update(online: path.status == .satisfied) }
        monitor.start(queue: DispatchQueue(label: "SystemNetworkAvailability"))
    }

    deinit {
        monitor.cancel()
    }

    func waitUntilOnline() async {
        await withCheckedContinuation { continuation in
            lock.withLock {
                if online { continuation.resume() } else { waiting.append(continuation) }
            }
        }
    }

    private func update(online: Bool) {
        let resumed: [CheckedContinuation<Void, Never>] = lock.withLock {
            self.online = online
            guard online else { return [] }
            defer { waiting = [] }
            return waiting
        }
        resumed.forEach { $0.resume() }
    }
}

/// Sends finished recordings to the API's `POST /fingerprints` from their files, one at a time: waits
/// for a network, tries again with a backoff from 30 s (doubling, up to 10 attempts) and carries on
/// where a batch left off. The Android app does this with WorkManager, which also runs with the app
/// closed; here it runs while the app is open, and what was pending when it closed goes on the next
/// launch (`resume(among:)`). The CSV stays on the phone either way.
@Observable
@MainActor
final class FingerprintUploadQueue: FingerprintUploadScheduling {
    private static let logger = Logger(subsystem: "com.airtagclone.TrackerApp", category: "FingerprintUploadQueue")
    static let maxAttempts = 10
    static let firstBackoffSeconds: Int64 = 30

    nonisolated static var defaultPendingFile: URL {
        URL.applicationSupportDirectory.appending(path: "FingerprintUploads/pending.json")
    }

    /// Each recording's upload by `StoredRecording.name`. One never scheduled in this run (and not
    /// pending from the last) isn't there.
    private(set) var statuses: [String: UploadStatus] = [:]

    @ObservationIgnored private let upload: any RecordingUploading
    @ObservationIgnored private let network: any NetworkAvailability
    @ObservationIgnored private let sleep: @Sendable (Duration) async -> Void
    @ObservationIgnored private let pendingFile: URL
    @ObservationIgnored private var queued: [StoredRecording] = []
    @ObservationIgnored private var worker: Task<Void, Never>?

    nonisolated init(
        upload: any RecordingUploading,
        network: any NetworkAvailability = SystemNetworkAvailability(),
        sleep: @escaping @Sendable (Duration) async -> Void = { try? await Task.sleep(for: $0) },
        pendingFile: URL = FingerprintUploadQueue.defaultPendingFile
    ) {
        self.upload = upload
        self.network = network
        self.sleep = sleep
        self.pendingFile = pendingFile
    }

    /// Sends `recording` as soon as there is a network, trying again if it fails. One already on its
    /// way is left be.
    func schedule(_ recording: StoredRecording) {
        if case .pending = statuses[recording.name] { return }
        statuses[recording.name] = .pending(attempt: 1)
        queued.append(recording)
        persist()
        if worker == nil {
            worker = Task { await self.drain() }
        }
    }

    /// Sends a recording whose upload failed again, from where it stopped.
    func retry(_ recording: StoredRecording) {
        guard case .failed = statuses[recording.name] else { return }
        statuses[recording.name] = nil
        schedule(recording)
    }

    /// Stops sending `recording`: it is being deleted.
    func cancel(_ recording: StoredRecording) {
        queued.removeAll { $0.name == recording.name }
        statuses[recording.name] = nil
        upload.forget(recording.csv)
        persist()
    }

    /// At launch: schedules again those of `recordings` that were pending when the app closed.
    func resume(among recordings: [StoredRecording]) {
        let pending = Set((try? JSONDecoder().decode([String].self, from: Data(contentsOf: pendingFile))) ?? [])
        for recording in recordings where pending.contains(recording.name) {
            schedule(recording)
        }
    }

    /// Returns once nothing is queued or being sent. For tests.
    func waitUntilIdle() async {
        while let worker {
            await worker.value
        }
    }

    private func drain() async {
        while !queued.isEmpty {
            await send(queued.removeFirst())
        }
        worker = nil
    }

    private func send(_ recording: StoredRecording) async {
        var attempt = 1
        while true {
            // Time without a network doesn't count as an attempt.
            await network.waitUntilOnline()
            guard statuses[recording.name] != nil else { return }  // cancelled meanwhile
            let outcome = await upload.upload(recording.csv)
            guard statuses[recording.name] != nil else { return }
            switch outcome {
            case .uploaded(let rows):
                finish(recording, as: .uploaded(rows: rows))
                return
            case .failed(let reason):
                Self.logger.error("upload of \(recording.name, privacy: .public) gave up: \(reason, privacy: .public)")
                finish(recording, as: .failed(reason: reason))
                return
            case .tryAgain(_, let reason):
                guard attempt < Self.maxAttempts else {
                    finish(recording, as: .failed(reason: reason))
                    return
                }
                await sleep(.seconds(Self.firstBackoffSeconds << (attempt - 1)))
                guard statuses[recording.name] != nil else { return }
                attempt += 1
                statuses[recording.name] = .pending(attempt: attempt)
            }
        }
    }

    private func finish(_ recording: StoredRecording, as status: UploadStatus) {
        statuses[recording.name] = status
        persist()
    }

    /// The names of the recordings still pending, for the next launch.
    private func persist() {
        let pending = statuses.compactMap { name, status -> String? in
            if case .pending = status { return name }
            return nil
        }.sorted()
        do {
            try FileManager.default.createDirectory(at: pendingFile.deletingLastPathComponent(), withIntermediateDirectories: true)
            try JSONEncoder().encode(pending).write(to: pendingFile, options: .atomic)
        } catch {
            Self.logger.error("could not save the pending uploads: \(error.localizedDescription, privacy: .public)")
        }
    }
}
