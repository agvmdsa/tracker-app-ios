import Foundation

/// One recording on disk: its CSV and, when it ran to the end, the metadata JSON next to it.
struct StoredRecording: Equatable, Identifiable {
    let csv: URL
    /// False when the app was killed before the time was up: there is no JSON, and the recording is
    /// left out of the dataset.
    let isComplete: Bool
    /// True when a route was recorded with it (a walk past waypoints): its `.route.json` is next to it.
    var hasRoute = false

    /// The file name without its extension, e.g. `20261022-143005_S1_P3`.
    var name: String { csv.deletingPathExtension().lastPathComponent }
    var id: String { name }
    var metadata: URL { csv.deletingPathExtension().appendingPathExtension("json") }
    var route: URL { csv.deletingPathExtension().appendingPathExtension("route.json") }
    /// What sharing or exporting it sends: the CSV and, when it finished, its JSON.
    var files: [URL] { isComplete ? [csv, metadata] + (hasRoute ? [route] : []) : [csv] }
}

/// Where the recordings live: listing, creating and deleting them. `FingerprintRecorder` only says
/// what to record and when; the files and their format are here, as in the Android app's
/// `FingerprintRecordingStore`/`CsvFingerprintRecordingStore`.
protocol FingerprintRecordingStore: AnyObject {
    /// The recordings, newest first. No folder yet is an empty list; one that can't be read throws.
    func list() throws -> [StoredRecording]
    /// A new recording named after `startedAt` and `label`, with its header written.
    func create(label: FingerprintLabel, startedAt: Date) throws -> any FingerprintRecordingWriter
    /// Deletes the CSV and its metadata.
    func delete(_ recording: StoredRecording) throws
}

/// The recording being written.
protocol FingerprintRecordingWriter: AnyObject {
    /// The recording as it stands: not complete until `finish`.
    var recording: StoredRecording { get }
    /// Keeps a row in memory until the next `flush`.
    func append(_ record: FingerprintRecord)
    /// Writes the rows kept since the last flush. The recorder calls it at most once a second, rather
    /// than writing on every advertisement.
    func flush() throws
    /// Writes the last rows and the metadata, which makes the recording complete. The CSV is kept even
    /// when the metadata can't be written; then this throws.
    func finish(metadata: FingerprintRecordingMetadata) throws -> StoredRecording
    /// Same as `finish(metadata:)`, plus the route of a walk next to it, when there is one. The CSV and the
    /// metadata are kept even when the route can't be written; then this throws.
    func finish(metadata: FingerprintRecordingMetadata, route: FingerprintRoute?) throws -> StoredRecording
    /// Stops and deletes the file.
    func discard()
}

/// The recordings as files in one folder (`Documents/Fingerprints` in the app, so they also show in
/// the Files app and in Finder).
final class CSVFingerprintRecordingStore: FingerprintRecordingStore {
    static var defaultDirectory: URL {
        URL.documentsDirectory.appending(path: "Fingerprints", directoryHint: .isDirectory)
    }

    let directory: URL

    init(directory: URL = CSVFingerprintRecordingStore.defaultDirectory) {
        self.directory = directory
    }

    func list() throws -> [StoredRecording] {
        guard FileManager.default.fileExists(atPath: directory.path()) else { return [] }
        let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
        return files
            .filter { $0.pathExtension == "csv" }
            .sorted { $0.lastPathComponent > $1.lastPathComponent }
            .map { csv in
                let metadata = csv.deletingPathExtension().appendingPathExtension("json")
                let route = csv.deletingPathExtension().appendingPathExtension("route.json")
                return StoredRecording(csv: csv, isComplete: FileManager.default.fileExists(atPath: metadata.path()),
                                       hasRoute: FileManager.default.fileExists(atPath: route.path()))
            }
    }

    func create(label: FingerprintLabel, startedAt: Date) throws -> any FingerprintRecordingWriter {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let csv = directory.appending(path: Self.fileName(for: label, startedAt: startedAt))
        try Data((FingerprintRecord.csvHeader + "\n").utf8).write(to: csv)
        return try CSVRecordingWriter(csv: csv)
    }

    func delete(_ recording: StoredRecording) throws {
        try FileManager.default.removeItem(at: recording.csv)
        try? FileManager.default.removeItem(at: recording.metadata)
        try? FileManager.default.removeItem(at: recording.route)
    }

    /// Starts with the date so the files sort chronologically, e.g. `20261022-143005_S1_P3.csv`.
    private static func fileName(for label: FingerprintLabel, startedAt date: Date) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyyMMdd-HHmmss"
        return "\(formatter.string(from: date))_\(label.session)_\(label.point).csv"
    }
}

private final class CSVRecordingWriter: FingerprintRecordingWriter {
    private(set) var recording: StoredRecording
    private var file: FileHandle?
    private var pending: [String] = []

    init(csv: URL) throws {
        recording = StoredRecording(csv: csv, isComplete: false)
        let handle = try FileHandle(forWritingTo: csv)
        try handle.seekToEnd()
        file = handle
    }

    func append(_ record: FingerprintRecord) {
        pending.append(record.csvLine)
    }

    func flush() throws {
        guard !pending.isEmpty, let file else { return }
        let text = pending.map { $0 + "\n" }.joined()
        pending = []
        try file.write(contentsOf: Data(text.utf8))
    }

    func finish(metadata: FingerprintRecordingMetadata) throws -> StoredRecording {
        try flush()
        try close()
        try metadata.jsonData().write(to: recording.metadata)
        recording = StoredRecording(csv: recording.csv, isComplete: true)
        return recording
    }

    func finish(metadata: FingerprintRecordingMetadata, route: FingerprintRoute?) throws -> StoredRecording {
        let finished = try finish(metadata: metadata)
        guard let route else { return finished }
        try route.jsonData().write(to: finished.route)
        recording = StoredRecording(csv: finished.csv, isComplete: true, hasRoute: true)
        return recording
    }

    func discard() {
        pending = []
        try? close()
        try? FileManager.default.removeItem(at: recording.csv)
    }

    private func close() throws {
        defer { file = nil }
        try file?.close()
    }
}
