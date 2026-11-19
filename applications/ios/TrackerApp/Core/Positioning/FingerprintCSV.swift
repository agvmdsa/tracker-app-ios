import Foundation

/// Reads a recording's CSV back into its rows, for uploading it from the file: the same rules as the
/// Android app's `FingerprintCsv.records`. Values come back at the CSV's precision (what the dataset
/// keeps), and a row read back writes the same line again.
enum FingerprintCSV {
    struct ReadError: Error, Equatable, CustomStringConvertible {
        /// 1 is the header.
        let line: Int
        let reason: String

        var description: String { "line \(line): \(reason)" }
    }

    private static let columns = FingerprintRecord.csvHeader.components(separatedBy: ",")
    /// Spreadsheet apps add one when they save a CSV; it is not part of the header.
    private static let byteOrderMark = "\u{FEFF}"

    /// Every row of `text`, a whole recording. Throws at the first line that isn't one: the header,
    /// a row with the wrong number of fields, or a value that doesn't parse. Empty lines (the one a
    /// spreadsheet adds at the end) are skipped.
    static func records(in text: String) throws -> [FingerprintRecord] {
        var lines = text.components(separatedBy: "\n")
        guard let first = lines.first, !(lines.count == 1 && first.isEmpty) else {
            throw ReadError(line: 1, reason: "empty file")
        }
        var header = first.hasSuffix("\r") ? String(first.dropLast()) : first
        if header.hasPrefix(byteOrderMark) { header.removeFirst() }
        guard header == FingerprintRecord.csvHeader else { throw ReadError(line: 1, reason: "not the fingerprint header") }
        lines.removeFirst()
        var records: [FingerprintRecord] = []
        for (offset, rawLine) in lines.enumerated() {
            let line = rawLine.hasSuffix("\r") ? String(rawLine.dropLast()) : rawLine
            guard !line.isEmpty else { continue }
            records.append(try record(line, lineNumber: offset + 2))
        }
        return records
    }

    private static func record(_ line: String, lineNumber: Int) throws -> FingerprintRecord {
        let fields = try split(line, lineNumber: lineNumber)
        guard fields.count == columns.count else {
            throw ReadError(line: lineNumber, reason: "\(fields.count) fields, not \(columns.count)")
        }
        let column = Dictionary(uniqueKeysWithValues: zip(columns, fields))

        func text(_ name: String) -> String { column[name] ?? "" }
        func optional(_ name: String) -> String? { text(name).isEmpty ? nil : text(name) }
        func integer(_ name: String) throws -> Int64 {
            guard let value = Int64(text(name)) else { throw ReadError(line: lineNumber, reason: "\(name) is not a whole number") }
            return value
        }
        func id(_ name: String) throws -> BeaconID {
            guard let value = BeaconID(hex: text(name)) else { throw ReadError(line: lineNumber, reason: "\(name) is not an 8-hex ID") }
            return value
        }
        func number(_ name: String) throws -> Double {
            guard let value = Double(text(name)), value.isFinite else { throw ReadError(line: lineNumber, reason: "\(name) is not a number") }
            return value
        }
        func optionalNumber(_ name: String) throws -> Double? {
            try optional(name).map { _ in try number(name) }
        }

        let roll = try optionalNumber("roll"), pitch = try optionalNumber("pitch"), yaw = try optionalNumber("yaw")
        let relativeAltitude = try optionalNumber("relative_altitude_m"), pressure = try optionalNumber("pressure_kpa")
        var motionActivity: MotionActivitySample?
        if let state = optional("motion_state"), optional("motion_confidence") != nil {
            guard let known = MotionActivityState(rawValue: state) else { throw ReadError(line: lineNumber, reason: "unknown motion_state \(state)") }
            motionActivity = MotionActivitySample(state: known, confidence: Int(try integer("motion_confidence")))
        }
        guard let label = FingerprintLabel(session: text("session"), point: text("point"), x: try number("x"), y: try number("y")) else {
            throw ReadError(line: lineNumber, reason: "not a valid session/point")
        }
        return FingerprintRecord(
            monotonicMs: try integer("t_ms"),
            seenAt: Date(timeIntervalSince1970: Double(try integer("timestamp_ms")) / 1_000),
            node: try id("node"),
            model: text("model"),
            systemVersion: text("system_version"),
            beacon: try id("beacon"),
            rssi: Int(try integer("rssi")),
            orientation: roll.flatMap { roll in pitch.flatMap { pitch in yaw.map { DeviceMotionSample(roll: roll, pitch: pitch, yaw: $0) } } },
            altitude: relativeAltitude.flatMap { altitude in pressure.map { AltitudeSample(relativeAltitudeM: altitude, pressureKPa: $0) } },
            motionActivity: motionActivity,
            label: label
        )
    }

    /// Splits a row at the commas outside quotes; a quoted field's `""` is one quote.
    private static func split(_ line: String, lineNumber: Int) throws -> [String] {
        var fields: [String] = []
        var field = ""
        var quoted = false
        var characters = Array(line)[...]
        while let character = characters.popFirst() {
            if quoted, character == "\"", characters.first == "\"" {
                field.append("\"")
                characters.removeFirst()
            } else if character == "\"" {
                quoted.toggle()
            } else if !quoted, character == "," {
                fields.append(field)
                field = ""
            } else {
                field.append(character)
            }
        }
        guard !quoted else { throw ReadError(line: lineNumber, reason: "a quote is not closed") }
        fields.append(field)
        return fields
    }
}
