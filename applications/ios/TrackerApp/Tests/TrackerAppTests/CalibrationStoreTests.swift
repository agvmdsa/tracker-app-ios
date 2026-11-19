import XCTest
@testable import TrackerApp

/// The calibration lives in one store, read by the Observer screen and copied into every fingerprint
/// recording, like the Android app's `CalibrationStore`. Same `UserDefaults` keys as the
/// `@AppStorage` the screen used, so what phones already saved still loads.
@MainActor
final class CalibrationStoreTests: XCTestCase {
    private var defaults: UserDefaults!
    private let suite = "CalibrationStoreTests"

    override func setUp() {
        defaults = UserDefaults(suiteName: suite)
        defaults.removePersistentDomain(forName: suite)
    }

    override func tearDown() {
        defaults.removePersistentDomain(forName: suite)
    }

    func test_withNothingSaved_theDefaultsAreTheBenchCalibration() {
        let store = CalibrationStore(defaults: defaults)

        XCTAssertEqual(store.centerRSSI, PathLossModel.defaultCenterRSSI)
        XCTAssertEqual(store.touchRSSI, PathLossModel.defaultTouchRSSI)
        XCTAssertTrue(store.isSpeedLimited)
        XCTAssertEqual(store.maxSpeedKmh, MotionLimit.defaultMaxSpeedKmh)
    }

    func test_whatIsSetIsKeptForTheNextLaunch() {
        let store = CalibrationStore(defaults: defaults)
        store.centerRSSI = -72
        store.touchRSSI = -38
        store.isSpeedLimited = false
        store.maxSpeedKmh = 3.5

        let reloaded = CalibrationStore(defaults: defaults)

        XCTAssertEqual(reloaded.centerRSSI, -72)
        XCTAssertEqual(reloaded.touchRSSI, -38)
        XCTAssertFalse(reloaded.isSpeedLimited)
        XCTAssertEqual(reloaded.maxSpeedKmh, 3.5)
    }

    /// The keys of the `@AppStorage` the Observer screen had.
    func test_readsWhatTheObserverScreenSavedBefore() {
        defaults.set(-74.0, forKey: "trackerapp.positioning.centerRSSI")
        defaults.set(-40.0, forKey: "trackerapp.positioning.touchRSSI")
        defaults.set(false, forKey: "trackerapp.positioning.isSpeedLimited")
        defaults.set(4.0, forKey: "trackerapp.positioning.maxSpeedKmh")

        let store = CalibrationStore(defaults: defaults)

        XCTAssertEqual(store.centerRSSI, -74)
        XCTAssertEqual(store.touchRSSI, -40)
        XCTAssertFalse(store.isSpeedLimited)
        XCTAssertEqual(store.maxSpeedKmh, 4)
    }

    func test_theSetupCarriesTheAnchorsAndTheCalibration_andNoSpeedLimitWhenOff() {
        let store = CalibrationStore(defaults: defaults)
        store.centerRSSI = -72
        store.touchRSSI = -38
        let anchors = [Anchor(id: BeaconID(hex: "9F3C1A02")!, label: "A", position: Point2D(x: 0, y: 0))]

        XCTAssertEqual(store.positioningSetup(anchors: anchors), PositioningSetup(anchors: anchors, centerRSSI: -72, touchRSSI: -38, maxSpeedKmh: 2))
        store.isSpeedLimited = false
        XCTAssertNil(store.positioningSetup(anchors: anchors).maxSpeedKmh)
    }
}
