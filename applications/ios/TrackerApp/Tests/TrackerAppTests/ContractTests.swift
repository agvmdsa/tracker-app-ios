import XCTest
@testable import TrackerApp

/// What the iOS app writes and sends is a format shared with the Android app, the ESP32 collector and
/// the training pipeline: the same expected files as the Android contract tests
/// (`ContractFixtures`). When one of these fails, the change broke the format, not the fixture.
@MainActor
final class ContractTests: XCTestCase {
    private let csvLines = ContractFixtures.fingerprintCSV.components(separatedBy: "\n")

    /// The values the Android expected files were written from (its `ContractSamples`).
    private static let quotedModel = #"Pixel 8,Pro "X""#
    private static let seenAt = Date(timeIntervalSince1970: 1_767_323_045.678)

    private func record(model: String, withSensors: Bool) -> FingerprintRecord {
        FingerprintRecord(
            monotonicMs: 123_456_789,
            seenAt: Self.seenAt,
            node: BeaconID(hex: "AABBCCDD")!,
            model: model,
            systemVersion: "Android 15",
            beacon: BeaconID(hex: "9F3C1A02")!,
            rssi: -67,
            orientation: withSensors ? DeviceMotionSample(roll: 0.1234567, pitch: -1.5, yaw: 3.14159265) : nil,
            altitude: withSensors ? AltitudeSample(relativeAltitudeM: 1.23456, pressureKPa: 101.3254) : nil,
            motionActivity: withSensors ? MotionActivitySample(state: .walking, confidence: 87) : nil,
            label: FingerprintLabel(session: "S1", point: "P3", x: 2, y: 4.5)!
        )
    }

    private var metadataV2: FingerprintRecordingMetadata {
        FingerprintRecordingMetadata(
            schemaVersion: 2,
            platform: "Android",
            node: "AABBCCDD",
            model: "Pixel 8",
            systemVersion: "Android 15",
            session: "S1",
            point: "P3",
            x: 2,
            y: 4.5,
            csvFile: "20260102-030405_S1_P3.csv",
            startedTMs: 1_000,
            endedTMs: 61_000,
            startedTimestampMs: 1_767_323_045_678,
            endedTimestampMs: 1_767_323_105_678,
            plannedDurationS: 60,
            recordsPerBeacon: ["9F3C1A02": 412, "BEAC0001": 398],
            scanAPI: "scan settings",
            orientationConvention: "orientation convention",
            orientationRateHz: 50,
            altitudeConvention: "altitude convention",
            motionActivityConvention: "motion activity convention",
            beacons: [
                FingerprintRecordingMetadata.Beacon(id: "9F3C1A02", label: "A", x: 0, y: 0, heightM: 1.2),
                FingerprintRecordingMetadata.Beacon(id: "BEAC0001", label: "B", x: 2.5, y: 0, heightM: nil),
            ],
            positioning: FingerprintRecordingMetadata.Positioning(
                centerRSSI: -72,
                touchRSSI: -38,
                maxSpeedKmh: 2,
                referenceRSSI: -66.5,
                pathLossExponent: 1.5,
                usesTouchRSSI: true,
                rssiWindowMs: 3_000,
                refreshIntervalMs: 1_000
            )
        )
    }

    /// Key order and number formatting aside, the same JSON.
    private func assertSameJSON(_ data: Data, _ expected: String, file: StaticString = #filePath, line: UInt = #line) throws {
        let actual = try JSONSerialization.jsonObject(with: data) as AnyObject
        let wanted = try JSONSerialization.jsonObject(with: Data(expected.utf8)) as AnyObject
        XCTAssertTrue(actual.isEqual(wanted), "\(String(decoding: data, as: UTF8.self))\nis not\n\(expected)", file: file, line: line)
    }

    // MARK: Recording files

    func test_theCSVHeader_isTheSharedColumnList() {
        XCTAssertEqual(FingerprintRecord.csvHeader, csvLines[0])
    }

    func test_aRowWithEverySensor_withFreeTextQuoted() {
        XCTAssertEqual(record(model: Self.quotedModel, withSensors: true).csvLine, csvLines[1])
    }

    func test_aRowWithoutSensors_leavesTheirColumnsEmpty() {
        XCTAssertEqual(record(model: "Pixel 8", withSensors: false).csvLine, csvLines[2])
    }

    func test_theMetadata_isTheSharedVersion2JSON() throws {
        try assertSameJSON(try metadataV2.jsonData(), ContractFixtures.metadataV2)
    }

    func test_theVersion2Metadata_readsBack_withThePositioningSetup() throws {
        let read = try FingerprintRecordingMetadata.decode(Data(ContractFixtures.metadataV2.utf8))

        XCTAssertEqual(read, metadataV2)
        let setup = try XCTUnwrap(read.positioningSetup)
        XCTAssertEqual(setup.centerRSSI, -72)
        XCTAssertEqual(setup.touchRSSI, -38)
        XCTAssertEqual(setup.maxSpeedKmh, 2)
        XCTAssertEqual(setup.anchors.map(\.id.value), ["9F3C1A02", "BEAC0001"])
        XCTAssertEqual(setup.anchors.first?.height, 1.2)
    }

    /// What phones wrote before version 2, and what Android wrote without `schema_version`.
    func test_version1Metadata_readsWithoutAPositioningSetup() throws {
        let read = try FingerprintRecordingMetadata.decode(Data(ContractFixtures.metadataV1.utf8))

        XCTAssertEqual(read.schemaVersion, 1)
        XCTAssertNil(read.positioning)
        XCTAssertNil(read.positioningSetup)
    }

    // MARK: The API's JSON

    func test_sightings_areTheSharedJSON() async throws {
        let body = try await capturedBody(path: "sightings") { client in
            try await client.send([
                PositioningReport(
                    observerID: "AABBCCDD", anchorID: "11223344", rssi: -65, distanceMeters: 1.5,
                    seenAt: Date(timeIntervalSince1970: 1_767_225_600), sampleCount: 5, rssiStdDev: 1.2, deviceModel: "Pixel 6"
                ),
            ])
        }
        try assertSameJSON(body, ContractFixtures.apiSightings)
    }

    func test_aFix_isTheSharedJSON() async throws {
        let body = try await capturedBody(path: "fixes") { client in
            try await client.send(ObserverFixReport(
                observerID: "AABBCCDD", x: 1, y: 2, uncertaintyMeters: 0.3,
                recordedAt: Date(timeIntervalSince1970: 1_767_225_600), anchorCount: 3
            ))
        }
        try assertSameJSON(body, ContractFixtures.apiFix)
    }

    /// The same rows as Android's, but from iOS. The time keeps its milliseconds, as Android's does.
    func test_fingerprintRows_areTheSharedJSON_withAndWithoutSensors() async throws {
        let body = try await capturedBody(path: "fingerprints") { client in
            try await client.upload([record(model: Self.quotedModel, withSensors: true), record(model: "Pixel 8", withSensors: false)])
        }
        try assertSameJSON(body, ContractFixtures.apiFingerprints.replacingOccurrences(of: #""platform": "Android""#, with: #""platform": "iOS""#))
    }

    // MARK: The BLE protocol

    func test_theServiceUUID_isTheOneAndroidAndTheESP32Advertise() {
        XCTAssertEqual(BeaconProtocol.serviceUUID.uuidString.uppercased(), "FC979812-36DD-4722-9316-D2A7908888DD")
    }

    func test_theIDTravelsAs4BytesOfManufacturerData_underCompany0xFFFF_orAsTheLocalName() {
        XCTAssertEqual(BeaconProtocol.manufacturerID, 0xFFFF)
        XCTAssertEqual(BeaconID.byteCount, 4)
        let data = Data([0xFF, 0xFF, 0x9F, 0x3C, 0x1A, 0x02])
        XCTAssertEqual(BeaconProtocol.beaconID(inManufacturerData: data)?.value, "9F3C1A02")
        XCTAssertEqual(BeaconID(hex: "9f3c1a02")?.value, "9F3C1A02", "an ID is upper-case hex")
    }

    // MARK: Capturing what the client sends

    private func capturedBody(path: String, _ send: (PositioningAPIClient) async throws -> Void) async throws -> Data {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [CapturingURLProtocol.self]
        let client = PositioningAPIClient(baseURL: URL(string: "https://api.test")!, apiKey: "secret", session: URLSession(configuration: configuration))
        CapturingURLProtocol.reset()

        try await send(client)

        let request = try XCTUnwrap(CapturingURLProtocol.request)
        XCTAssertEqual(request.url?.path, "/\(path)")
        XCTAssertEqual(request.value(forHTTPHeaderField: "X-API-Key"), "secret")
        return try XCTUnwrap(CapturingURLProtocol.body)
    }
}

/// Keeps the last request and its body, and answers 201.
final class CapturingURLProtocol: URLProtocol {
    nonisolated(unsafe) static var request: URLRequest?
    nonisolated(unsafe) static var body: Data?

    static func reset() {
        request = nil
        body = nil
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.request = request
        Self.body = request.httpBody ?? request.httpBodyStream.map(Self.read)
        let response = HTTPURLResponse(url: request.url!, statusCode: 201, httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data("{}".utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}

    private static func read(_ stream: InputStream) -> Data {
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4_096)
        while stream.hasBytesAvailable {
            let count = stream.read(&buffer, maxLength: buffer.count)
            guard count > 0 else { break }
            data.append(buffer, count: count)
        }
        return data
    }
}
