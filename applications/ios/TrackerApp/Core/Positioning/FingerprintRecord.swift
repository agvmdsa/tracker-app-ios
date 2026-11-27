import Foundation

/// Where the phone is while recording: the ground truth a fingerprinting model learns from.
/// Same fields and rules as the ESP32 collector's `label <session> <point> <x> <y>` command, so
/// datasets from both can be merged.
struct FingerprintLabel: Equatable {
    static let maxTokenLength = 16

    let session: String
    let point: String
    /// Metres in the session's local frame.
    let x: Double
    let y: Double

    init?(session: String, point: String, x: Double, y: Double) {
        guard Self.isToken(session), Self.isToken(point), x.isFinite, y.isFinite else { return nil }
        self.session = session
        self.point = point
        self.x = x
        self.y = y
    }

    /// 1 to 16 characters of [A-Za-z0-9_-], so a token can never break a CSV row or a file name.
    static func isToken(_ text: String) -> Bool {
        (1...maxTokenLength).contains(text.count)
            && text.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "_" || $0 == "-") }
    }
}

/// One row of a fingerprinting dataset: a single advertisement as this phone received it, how the
/// phone was being held at the time, where it was, and what it was doing.
struct FingerprintRecord {
    /// Column names follow the ESP32 collector's `R` records (`t_ms`, `node`, `beacon`, `rssi`,
    /// `session`, `point`, `x`, `y`) wherever the two overlap.
    static let csvHeader = """
    t_ms,timestamp_ms,node,model,system_version,beacon,rssi,roll,pitch,yaw,relative_altitude_m,\
    pressure_kpa,motion_state,motion_confidence,session,point,x,y
    """

    /// `t_ms`: monotonic milliseconds (`MonotonicClock`), for ordering and windowing the rows.
    let monotonicMs: Int64
    /// `timestamp_ms`: Unix time, for lining recordings up across devices.
    let seenAt: Date
    /// The recording phone's own install ID (`DeviceIdentity.beaconID`).
    let node: BeaconID
    let model: String
    let systemVersion: String
    let beacon: BeaconID
    let rssi: Int
    let orientation: DeviceMotionSample?
    let altitude: AltitudeSample?
    let motionActivity: MotionActivitySample?
    let label: FingerprintLabel

    var csvLine: String {
        let timestampMs = Int64((seenAt.timeIntervalSince1970 * 1000).rounded())
        let orientationFields = orientation.map {
            [String(format: "%.4f", $0.roll), String(format: "%.4f", $0.pitch), String(format: "%.4f", $0.yaw)]
        } ?? ["", "", ""]
        let altitudeFields = altitude.map {
            [String(format: "%.3f", $0.relativeAltitudeM), String(format: "%.3f", $0.pressureKPa)]
        } ?? ["", ""]
        let motionActivityFields = motionActivity.map { [$0.state.rawValue, String($0.confidence)] } ?? ["", ""]
        let fields = [String(monotonicMs), String(timestampMs), node.value, Self.quoted(model), Self.quoted(systemVersion), beacon.value, String(rssi)]
            + orientationFields
            + altitudeFields
            + motionActivityFields
            + [label.session, label.point, String(format: "%.2f", label.x), String(format: "%.2f", label.y)]
        return fields.joined(separator: ",")
    }

    /// Model identifiers contain a comma ("iPhone15,2"), so free-text fields are always quoted.
    private static func quoted(_ field: String) -> String {
        "\"" + field.replacingOccurrences(of: "\"", with: "\"\"") + "\""
    }
}

/// Written next to each finished recording's CSV, as `<same name>.json`, with what the rows can't
/// say. A beacon that was never heard leaves no row at all, so only the recording's window tells "not
/// heard for the whole recording" apart from "not part of it". And since this file is written only
/// when a recording ends normally, a CSV without it was cut short (the app was killed) and should be
/// discarded.
///
/// The Android app writes the same file (`:core:dataset`'s `FingerprintRecordingMetadata`), and either
/// app's tooling reads either's: `ContractTests` pins the format to the shared expected files.
struct FingerprintRecordingMetadata: Codable, Equatable {
    /// 2 added `positioning`.
    static let currentSchemaVersion = 2

    let schemaVersion: Int
    let platform: String
    let node: String
    let model: String
    let systemVersion: String
    let session: String
    let point: String
    let x: Double
    let y: Double
    let csvFile: String
    /// Same clock as the rows' `t_ms`.
    let startedTMs: Int64
    let endedTMs: Int64
    /// Same clock as the rows' `timestamp_ms`.
    let startedTimestampMs: Int64
    let endedTimestampMs: Int64
    let plannedDurationS: Double
    let recordsPerBeacon: [String: Int]
    /// How advertisements were received, since it changes how many arrive.
    let scanAPI: String
    /// Units, axes and reference frame of `roll/pitch/yaw`, which other platforms have to convert to.
    let orientationConvention: String
    let orientationRateHz: Double
    /// What `relative_altitude_m` is relative to, and that it isn't a floor number.
    let altitudeConvention: String
    /// What the `motion_state`/`motion_confidence` values mean, and that an empty row value means
    /// no update had arrived yet (or authorization wasn't granted), not literally "unknown".
    let motionActivityConvention: String
    /// Where each beacon was when the recording started, in the same frame as `x`/`y`. A copy, not a
    /// reference: moving a beacon later doesn't rewrite the recordings made before.
    let beacons: [Beacon]
    /// How the app would have placed the phone during the recording, so it can be replayed exactly
    /// (`PositioningReplay`, or `make android-replay` on a computer). Since version 2; nil in older
    /// files.
    var positioning: Positioning? = nil

    /// The beacons as the anchors the positioning engine ranges.
    var anchors: [Anchor] {
        beacons.compactMap { beacon in
            BeaconID(hex: beacon.id).map { Anchor(id: $0, label: beacon.label, position: Point2D(x: beacon.x, y: beacon.y), height: beacon.heightM) }
        }
    }

    /// What the app would have positioned with during the recording; nil before version 2.
    var positioningSetup: PositioningSetup? {
        positioning.map { PositioningSetup(anchors: anchors, centerRSSI: $0.centerRSSI, touchRSSI: $0.touchRSSI, maxSpeedKmh: $0.maxSpeedKmh) }
    }

    /// The calibration at the start of the recording ("RSSI no centro", "RSSI encostado", the speed
    /// limit) and what the engine made of it.
    struct Positioning: Codable, Equatable {
        let centerRSSI: Double
        let touchRSSI: Double
        /// Nil when the speed limit was off.
        let maxSpeedKmh: Double?
        /// The path loss model those give for the beacons: the RSSI at 1 m and the exponent, for
        /// tooling that doesn't recompute them.
        let referenceRSSI: Double
        let pathLossExponent: Double
        /// False when the touching RSSI was ignored and the center alone calibrated.
        let usesTouchRSSI: Bool
        /// The app engine's RSSI window and refresh interval, in case they change later.
        let rssiWindowMs: Int64
        let refreshIntervalMs: Int64

        init(centerRSSI: Double, touchRSSI: Double, maxSpeedKmh: Double?, referenceRSSI: Double, pathLossExponent: Double,
             usesTouchRSSI: Bool, rssiWindowMs: Int64, refreshIntervalMs: Int64) {
            self.centerRSSI = centerRSSI
            self.touchRSSI = touchRSSI
            self.maxSpeedKmh = maxSpeedKmh
            self.referenceRSSI = referenceRSSI
            self.pathLossExponent = pathLossExponent
            self.usesTouchRSSI = usesTouchRSSI
            self.rssiWindowMs = rssiWindowMs
            self.refreshIntervalMs = refreshIntervalMs
        }

        /// What `setup` gives with the app's engine.
        init(_ setup: PositioningSetup) {
            let calibration = setup.calibration
            self.init(
                centerRSSI: setup.centerRSSI,
                touchRSSI: setup.touchRSSI,
                maxSpeedKmh: setup.maxSpeedKmh,
                referenceRSSI: calibration.referenceRSSI,
                pathLossExponent: calibration.exponent,
                usesTouchRSSI: calibration.usesTouchRSSI,
                rssiWindowMs: PathLossPositioningEngine.rssiWindowMs,
                refreshIntervalMs: PositioningRefresh.intervalMs
            )
        }

        enum CodingKeys: String, CodingKey {
            case centerRSSI = "center_rssi"
            case touchRSSI = "touch_rssi"
            case maxSpeedKmh = "max_speed_kmh"
            case referenceRSSI = "reference_rssi"
            case pathLossExponent = "path_loss_exponent"
            case usesTouchRSSI = "uses_touch_rssi"
            case rssiWindowMs = "rssi_window_ms"
            case refreshIntervalMs = "refresh_interval_ms"
        }

        /// `max_speed_kmh` is written as `null` when off, as Android does, rather than left out.
        func encode(to encoder: Encoder) throws {
            var container = encoder.container(keyedBy: CodingKeys.self)
            try container.encode(centerRSSI, forKey: .centerRSSI)
            try container.encode(touchRSSI, forKey: .touchRSSI)
            try container.encode(maxSpeedKmh, forKey: .maxSpeedKmh)
            try container.encode(referenceRSSI, forKey: .referenceRSSI)
            try container.encode(pathLossExponent, forKey: .pathLossExponent)
            try container.encode(usesTouchRSSI, forKey: .usesTouchRSSI)
            try container.encode(rssiWindowMs, forKey: .rssiWindowMs)
            try container.encode(refreshIntervalMs, forKey: .refreshIntervalMs)
        }
    }

    struct Beacon: Codable, Equatable {
        let id: String
        let label: String
        let x: Double
        let y: Double
        /// Metres above the floor; `null` when it wasn't entered.
        let heightM: Double?

        init(id: String, label: String, x: Double, y: Double, heightM: Double?) {
            self.id = id
            self.label = label
            self.x = x
            self.y = y
            self.heightM = heightM
        }

        init(_ anchor: Anchor) {
            self.init(id: anchor.id.value, label: anchor.label, x: anchor.position.x, y: anchor.position.y, heightM: anchor.height)
        }

        enum CodingKeys: String, CodingKey {
            case id, label, x, y
            case heightM = "height_m"
        }

        /// Written as `null` rather than left out, so every beacon has the same keys.
        func encode(to encoder: Encoder) throws {
            var container = encoder.container(keyedBy: CodingKeys.self)
            try container.encode(id, forKey: .id)
            try container.encode(label, forKey: .label)
            try container.encode(x, forKey: .x)
            try container.encode(y, forKey: .y)
            try container.encode(heightM, forKey: .heightM)
        }
    }

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case platform, node, model
        case systemVersion = "system_version"
        case session, point, x, y
        case csvFile = "csv_file"
        case startedTMs = "started_t_ms"
        case endedTMs = "ended_t_ms"
        case startedTimestampMs = "started_timestamp_ms"
        case endedTimestampMs = "ended_timestamp_ms"
        case plannedDurationS = "planned_duration_s"
        case recordsPerBeacon = "records_per_beacon"
        case scanAPI = "scan_api"
        case orientationConvention = "orientation_convention"
        case orientationRateHz = "orientation_rate_hz"
        case altitudeConvention = "altitude_convention"
        case motionActivityConvention = "motion_activity_convention"
        case beacons, positioning
    }

    func jsonData() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        return try encoder.encode(self)
    }

    /// Reads a recording's JSON, from either app. Keys this version doesn't know are skipped, and a
    /// file without `schema_version` is version 1 (Android wrote none until it was fixed). Anything that
    /// isn't a recording's metadata throws.
    static func decode(_ data: Data) throws -> FingerprintRecordingMetadata {
        try JSONDecoder().decode(FingerprintRecordingMetadata.self, from: data)
    }
}

extension FingerprintRecordingMetadata {
    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        schemaVersion = try container.decodeIfPresent(Int.self, forKey: .schemaVersion) ?? 1
        platform = try container.decode(String.self, forKey: .platform)
        node = try container.decode(String.self, forKey: .node)
        model = try container.decode(String.self, forKey: .model)
        systemVersion = try container.decode(String.self, forKey: .systemVersion)
        session = try container.decode(String.self, forKey: .session)
        point = try container.decode(String.self, forKey: .point)
        x = try container.decode(Double.self, forKey: .x)
        y = try container.decode(Double.self, forKey: .y)
        csvFile = try container.decode(String.self, forKey: .csvFile)
        startedTMs = try container.decode(Int64.self, forKey: .startedTMs)
        endedTMs = try container.decode(Int64.self, forKey: .endedTMs)
        startedTimestampMs = try container.decode(Int64.self, forKey: .startedTimestampMs)
        endedTimestampMs = try container.decode(Int64.self, forKey: .endedTimestampMs)
        plannedDurationS = try container.decode(Double.self, forKey: .plannedDurationS)
        recordsPerBeacon = try container.decode([String: Int].self, forKey: .recordsPerBeacon)
        scanAPI = try container.decode(String.self, forKey: .scanAPI)
        orientationConvention = try container.decode(String.self, forKey: .orientationConvention)
        orientationRateHz = try container.decode(Double.self, forKey: .orientationRateHz)
        altitudeConvention = try container.decode(String.self, forKey: .altitudeConvention)
        motionActivityConvention = try container.decode(String.self, forKey: .motionActivityConvention)
        beacons = try container.decode([Beacon].self, forKey: .beacons)
        positioning = try container.decodeIfPresent(Positioning.self, forKey: .positioning)
    }
}

/// Compares the beacons with a position against the ones being heard. Either list being non-empty
/// means a recording would go out with an incomplete layout: a beacon without a position can't be
/// used by models that need distances, and a positioned beacon that isn't heard is probably off.
struct BeaconLayoutCheck: Equatable {
    let withoutPosition: [BeaconID]
    let notHeard: [BeaconID]

    var isComplete: Bool { withoutPosition.isEmpty && notHeard.isEmpty }

    init(anchors: [Anchor], heard: some Sequence<BeaconID>) {
        let positioned = Set(anchors.map(\.id))
        let heard = Set(heard)
        withoutPosition = heard.subtracting(positioned).sorted { $0.value < $1.value }
        notHeard = positioned.subtracting(heard).sorted { $0.value < $1.value }
    }
}

/// A point of a walking route: where the phone is meant to pass. Same rules as a recording's point and
/// position, so a waypoint can always be written as one.
struct RouteWaypoint: Codable, Equatable {
    let point: String
    /// Metres, in the same frame as the recordings' x, y and the beacons.
    let x: Double
    let y: Double

    init?(point: String, x: Double, y: Double) {
        guard FingerprintLabel.isToken(point), x.isFinite, y.isFinite else { return nil }
        self.point = point
        self.x = x
        self.y = y
    }
}

/// The moment the phone passed a waypoint, on both of the rows' clocks.
struct RouteMark: Codable, Equatable {
    let point: String
    let x: Double
    let y: Double
    /// Same clock as the rows' `t_ms`.
    let tMs: Int64
    /// Same clock as the rows' `timestamp_ms`.
    let timestampMs: Int64

    enum CodingKeys: String, CodingKey {
        case point, x, y
        case tMs = "t_ms"
        case timestampMs = "timestamp_ms"
    }
}

/// A walking recording's route, written as `<same name>.route.json` next to its CSV and JSON. The rows keep
/// the recording's own label (the starting point); where the phone was at each row is worked out offline
/// from these marks, between the two it passed before and after. Tools that read a recording by name
/// (`<name>.json`) don't see this file.
struct FingerprintRoute: Codable, Equatable {
    static let currentSchemaVersion = 1

    var schemaVersion = FingerprintRoute.currentSchemaVersion
    let csvFile: String
    let session: String
    /// The waypoints in the order planned, including any not reached.
    let planned: [RouteWaypoint]
    /// The waypoints passed, in order.
    let marks: [RouteMark]

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case csvFile = "csv_file"
        case session, planned, marks
    }

    func jsonData() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        return try encoder.encode(self)
    }

    static func decode(_ data: Data) throws -> FingerprintRoute {
        try JSONDecoder().decode(FingerprintRoute.self, from: data)
    }
}
