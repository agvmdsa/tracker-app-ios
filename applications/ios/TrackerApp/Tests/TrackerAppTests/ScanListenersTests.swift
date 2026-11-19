import XCTest
@testable import TrackerApp

/// One radio scan serves every listener, like the Android app's `SharedBleScanner`: the Positioning
/// screen and a fingerprint recording each get every advertisement, and neither takes the scan from
/// the other.
@MainActor
final class ScanListenersTests: XCTestCase {
    private func sighting(_ rssi: Int) -> BeaconSighting {
        BeaconSighting(beaconID: BeaconID(hex: "9F3C1A02")!, rssi: rssi, seenAt: Date(), monotonicMs: 1_000)
    }

    func test_everyListenerGetsEveryAdvertisement() {
        var starts = 0
        let listeners = ScanListeners(onFirst: { starts += 1 }, onLast: {})
        var first: [Int] = [], second: [Int] = []
        let a = listeners.add { first.append($0.rssi) }
        let b = listeners.add { second.append($0.rssi) }

        listeners.notify(sighting(-60))
        listeners.notify(sighting(-61))

        XCTAssertEqual(first, [-60, -61])
        XCTAssertEqual(second, [-60, -61])
        XCTAssertEqual(starts, 1, "the radio starts once, for the first listener")
        a.cancel()
        b.cancel()
    }

    func test_theRadioStopsWhenTheLastListenerLeaves_notBefore() {
        var stops = 0
        let listeners = ScanListeners(onFirst: {}, onLast: { stops += 1 })
        let a = listeners.add { _ in }
        let b = listeners.add { _ in }

        a.cancel()
        XCTAssertEqual(stops, 0, "another listener is still there")
        b.cancel()
        XCTAssertEqual(stops, 1)
        XCTAssertTrue(listeners.isEmpty)
    }

    func test_aCancelledListenerGetsNothingMore_andCancellingTwiceIsHarmless() {
        var stops = 0
        let listeners = ScanListeners(onFirst: {}, onLast: { stops += 1 })
        var heard: [Int] = []
        let listener = listeners.add { heard.append($0.rssi) }
        listeners.notify(sighting(-60))

        listener.cancel()
        listener.cancel()
        listeners.notify(sighting(-61))

        XCTAssertEqual(heard, [-60])
        XCTAssertEqual(stops, 1)
    }

    func test_listeningAgainAfterTheLastLeftStartsTheRadioAgain() {
        var starts = 0
        let listeners = ScanListeners(onFirst: { starts += 1 }, onLast: {})
        listeners.add { _ in }.cancel()

        let again = listeners.add { _ in }

        XCTAssertEqual(starts, 2)
        again.cancel()
    }
}
