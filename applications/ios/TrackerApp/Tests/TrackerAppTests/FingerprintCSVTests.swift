import XCTest
@testable import TrackerApp

/// Reading recordings back, row by row, for uploading them from their files: the same rules as the
/// Android app's `FingerprintCsv.records`.
final class FingerprintCSVTests: XCTestCase {
    private let header = FingerprintRecord.csvHeader
    private let row = #"123456789,1767323045678,AABBCCDD,"Pixel 8,Pro ""X""","Android 15",9F3C1A02,-67,0.1235,-1.5000,3.1416,1.235,101.325,walking,87,S1,P3,2.00,4.50"#
    private let bareRow = #"123456789,1767323045678,AABBCCDD,"Pixel 8","Android 15",9F3C1A02,-67,,,,,,,,S1,P3,2.00,4.50"#

    func test_aRowReadsBackToTheRecordItWasWrittenFrom_atTheCSVsPrecision() throws {
        let records = try FingerprintCSV.records(in: [header, row, bareRow].joined(separator: "\n"))

        XCTAssertEqual(records.count, 2)
        let first = records[0]
        XCTAssertEqual(first.monotonicMs, 123_456_789)
        XCTAssertEqual(first.seenAt, Date(timeIntervalSince1970: 1_767_323_045.678))
        XCTAssertEqual(first.model, #"Pixel 8,Pro "X""#, "a quoted field keeps its commas and doubled quotes")
        XCTAssertEqual(first.beacon.value, "9F3C1A02")
        XCTAssertEqual(first.rssi, -67)
        XCTAssertEqual(first.orientation, DeviceMotionSample(roll: 0.1235, pitch: -1.5, yaw: 3.1416))
        XCTAssertEqual(first.altitude, AltitudeSample(relativeAltitudeM: 1.235, pressureKPa: 101.325))
        XCTAssertEqual(first.motionActivity, MotionActivitySample(state: .walking, confidence: 87))
        XCTAssertEqual(first.label, FingerprintLabel(session: "S1", point: "P3", x: 2, y: 4.5))
        XCTAssertEqual(first.csvLine, row, "and writes the same line again")
        XCTAssertNil(records[1].orientation)
        XCTAssertNil(records[1].altitude)
        XCTAssertNil(records[1].motionActivity)
    }

    /// Spreadsheet apps add both when they save a CSV.
    func test_aHeaderSavedWithAByteOrderMark_andATrailingEmptyLine_stillRead() throws {
        XCTAssertEqual(try FingerprintCSV.records(in: "\u{FEFF}" + header + "\n" + row + "\n").count, 1)
    }

    func test_aFileThatIsNotARecording_isRefusedAtItsHeader() {
        XCTAssertThrowsError(try FingerprintCSV.records(in: "a,b,c\n1,2,3")) { error in
            XCTAssertEqual((error as? FingerprintCSV.ReadError)?.line, 1)
        }
    }

    func test_aBadRow_namesItsLine() {
        let bad = row.replacingOccurrences(of: ",-67,", with: ",loud,")
        XCTAssertThrowsError(try FingerprintCSV.records(in: [header, row, bad].joined(separator: "\n"))) { error in
            XCTAssertEqual((error as? FingerprintCSV.ReadError)?.line, 3)
        }
    }

    func test_aRowCutShort_isRefused() {
        XCTAssertThrowsError(try FingerprintCSV.records(in: header + "\n" + row.prefix(40)))
    }

    func test_anUnclosedQuote_isRefused() {
        XCTAssertThrowsError(try FingerprintCSV.records(in: header + "\n" + row.replacingOccurrences(of: #""Android 15""#, with: #""Android 15"#)))
    }

    func test_anEmptyFile_isNotARecording() {
        XCTAssertThrowsError(try FingerprintCSV.records(in: ""))
    }

    func test_metadataThatIsNotARecordings_isRefused() {
        XCTAssertThrowsError(try FingerprintRecordingMetadata.decode(Data(#"{"hello": "world"}"#.utf8)))
    }
}
