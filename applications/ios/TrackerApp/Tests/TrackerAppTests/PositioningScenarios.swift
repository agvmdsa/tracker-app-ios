import XCTest
@testable import TrackerApp

/// What any `PositioningEngine` has to do, whatever is inside it: the acceptance criteria of a
/// rewrite, the same scenarios as the Android app's `PositioningScenarios`. A new engine gets a
/// subclass that only says how to build it, like `PathLossPositioningScenariosTests`. Everything here
/// goes through the contract, on the 2.5 m bench square with the app's default calibration (-70 dBm in
/// the middle, -30 dBm touching); how close is close enough is part of each scenario.
///
/// How one engine gets there is tested next to it (`PathLossPositioningEngineTests` and the tests of
/// each step), and goes with it when it is replaced.
class PositioningScenarios: XCTestCase {
    /// A new engine, positioning with `setup`. Subclasses override this.
    func engine(setup: PositioningSetup) -> any PositioningEngine {
        fatalError("a subclass says which engine the scenarios run on")
    }

    /// The base class has no engine, so only its subclasses run.
    override class var defaultTestSuite: XCTestSuite {
        self == PositioningScenarios.self ? XCTestSuite(name: "PositioningScenarios (abstract)") : super.defaultTestSuite
    }

    private let corners = [Point2D(x: 0, y: 0), Point2D(x: 2.5, y: 0), Point2D(x: 2.5, y: 2.5), Point2D(x: 0, y: 2.5)]
    private let middle = Point2D(x: 1.25, y: 1.25)
    private let ids = ["9F3C1A02", "3F8A1C04", "1A2B3C4D", "B7E2F910"].map { BeaconID(hex: $0)! }
    private var anchors: [Anchor] {
        corners.enumerated().map { index, corner in Anchor(id: ids[index], label: ["A", "B", "C", "D"][index], position: corner) }
    }

    /// Readings that place the phone somewhere with no symmetry to lean on.
    private let uneven = [-55, -68, -74, -66]

    private static let now: Int64 = 100_000
    private static let millimetre = 0.001
    private static let centimetre = 0.01
    /// The 10 cm between the antennas with the phone touching a beacon.
    private static let touching = 0.1

    private func bench(maxSpeedKmh: Double? = nil, anchors: [Anchor]? = nil) -> any PositioningEngine {
        engine(setup: PositioningSetup(anchors: anchors ?? self.anchors, maxSpeedKmh: maxSpeedKmh))
    }

    /// Five advertisements from each anchor, A first, at `rssis`.
    private func hear(_ rssis: [Int], on engine: any PositioningEngine, atMs: Int64) {
        for (index, rssi) in rssis.enumerated() {
            for _ in 0..<5 { engine.record(beacon: ids[index], rssi: rssi, atMs: atMs) }
        }
    }

    private func position(afterHearing rssis: [Int], on engine: any PositioningEngine) throws -> Point2D {
        hear(rssis, on: engine, atMs: Self.now)
        return try XCTUnwrap(engine.refresh(nowMs: Self.now).fix, "no position for \(rssis)").position
    }

    private func assertNear(_ expected: Point2D, _ actual: Point2D, within: Double, _ message: String, line: UInt = #line) {
        XCTAssertLessThanOrEqual(
            actual.distance(to: expected), within,
            "\(message): \(actual) is \(actual.distance(to: expected)) m from \(expected)", line: line
        )
    }

    func test_fewerThanThreeAnchorsHeard_isNoPosition() {
        let engine = bench()
        hear([-60, -60], on: engine, atMs: Self.now)

        let update = engine.refresh(nowMs: Self.now)

        XCTAssertNil(update.fix)
        XCTAssertEqual(Set(update.ranges.map(\.anchor.id)), Set(ids.prefix(2)))
    }

    func test_theSameRSSIFromEveryAnchor_isTheMiddle() throws {
        for rssi in [-45, -60, -70, -80] {
            assertNear(middle, try position(afterHearing: Array(repeating: rssi, count: 4), on: bench()), within: Self.centimetre, "\(rssi) dBm")
        }
    }

    /// "RSSI encostado" is what the phone reads touching a beacon.
    func test_readingTheTouchingRSSIFromABeacon_isBeingOnIt() throws {
        for others in [[-70, -70, -70], [-72, -76, -72]] {
            assertNear(corners[0], try position(afterHearing: [-30] + others, on: bench()), within: Self.touching, "others \(others)")
        }
    }

    func test_aStrongerBeacon_pullsThePhoneTowardsIt() throws {
        let position = try position(afterHearing: [-62, -70, -70, -70], on: bench())

        XCTAssertLessThan(position.distance(to: corners[0]), middle.distance(to: corners[0]) - 0.1, "\(position)")
        XCTAssertEqual(position.x, position.y, accuracy: Self.centimetre, "on the diagonal, by symmetry")
    }

    /// Up to a centimetre: an iterative solver stops a little apart from different starts (the app's
    /// ends about 1 mm away, its linear start depending on which anchor comes first).
    func test_theOrderTheAnchorsAreListedIn_doesNotMatter() throws {
        let listed = try position(afterHearing: uneven, on: bench())
        let reversed = try position(afterHearing: uneven, on: bench(anchors: anchors.reversed()))

        assertNear(listed, reversed, within: Self.centimetre, "reversed")
    }

    func test_beaconsThatAreNotAnchors_doNotMoveThePhone() throws {
        let alone = try position(afterHearing: uneven, on: bench())
        let engine = bench()
        for _ in 0..<5 { engine.record(beacon: BeaconID(hex: "CAFE0001")!, rssi: -40, atMs: Self.now) }

        assertNear(alone, try position(afterHearing: uneven, on: engine), within: Self.millimetre, "with a stranger nearby")
    }

    func test_aBeaconNotHeardForTenSeconds_isNotUsed() {
        let engine = bench()
        hear(Array(repeating: -70, count: 4), on: engine, atMs: Self.now)
        hear(Array(repeating: -70, count: 3), on: engine, atMs: Self.now + 10_000)

        XCTAssertEqual(Set(engine.refresh(nowMs: Self.now + 10_000).ranges.map(\.anchor.id)), Set(ids.prefix(3)))
    }

    func test_anAnchorTakenOutOfTheSetup_isNotUsed() {
        let engine = bench()
        hear(Array(repeating: -70, count: 4), on: engine, atMs: Self.now)

        engine.setup.anchors = Array(anchors.prefix(3))

        XCTAssertEqual(Set(engine.refresh(nowMs: Self.now).ranges.map(\.anchor.id)), Set(ids.prefix(3)))
    }

    /// From the middle to touching the beacon at (0, 0), 1.77 m away, 10 s later: at 0.5 km/h that is
    /// out of reach (1.39 m), so the phone shows on its way; without a limit, there.
    func test_theSpeedLimitHoldsThePhoneBack_andWithoutItThePhoneFollows() throws {
        for limit in [0.5, nil] {
            let engine = bench(maxSpeedKmh: limit)
            let before = try position(afterHearing: Array(repeating: -70, count: 4), on: engine)

            hear([-30, -70, -70, -70], on: engine, atMs: Self.now + 10_000)
            let after = try XCTUnwrap(engine.refresh(nowMs: Self.now + 10_000).fix).position

            if let limit {
                XCTAssertLessThanOrEqual(after.distance(to: before), limit / 3.6 * 10 + Self.millimetre, "moved \(after.distance(to: before)) m")
                XCTAssertLessThan(after.distance(to: corners[0]), before.distance(to: corners[0]) - 0.1, "towards (0, 0)")
            } else {
                assertNear(corners[0], after, within: Self.touching, "no limit")
            }
        }
    }

    func test_aNewSetup_rangesAgainAtOnce_atTheMomentOfTheLastRefresh() throws {
        let engine = bench()
        XCTAssertNil(engine.rangeAgain(), "nothing to range again before the first refresh")
        hear(Array(repeating: -76, count: 4), on: engine, atMs: Self.now)
        let before = engine.refresh(nowMs: Self.now)

        engine.setup.centerRSSI = -76
        let again = try XCTUnwrap(engine.rangeAgain())

        XCTAssertEqual(again.atMs, Self.now)
        XCTAssertNotEqual(before.ranges.map(\.distanceMeters), again.ranges.map(\.distanceMeters), "a new center RSSI changes the ranges")
    }

    func test_reset_forgetsWhatWasHeard() throws {
        let engine = bench()
        _ = try position(afterHearing: Array(repeating: -70, count: 4), on: engine)

        engine.reset()

        XCTAssertNil(engine.rangeAgain())
        let update = engine.refresh(nowMs: Self.now)
        XCTAssertTrue(update.ranges.isEmpty)
        XCTAssertNil(update.fix)
    }

    /// The API gets each range, and "Usar a leitura de agora" takes the RSSI from them.
    func test_eachAnchorHeard_isRangedOnce_withTheRSSIItWasHeardAt() {
        let engine = bench()
        hear(uneven, on: engine, atMs: Self.now)

        let ranges = engine.refresh(nowMs: Self.now).ranges

        XCTAssertEqual(ranges.map(\.anchor.id).sorted { ids.firstIndex(of: $0)! < ids.firstIndex(of: $1)! }, ids)
        XCTAssertEqual(ids.map { id in ranges.first { $0.anchor.id == id }?.rssi }, uneven.map(Double.init))
        XCTAssertTrue(ranges.allSatisfy { $0.distanceMeters > 0 })
    }

    /// What the API's `sampleCount` reports.
    func test_theStatsCountTheAdvertisementsSinceTheLastRefresh() {
        let engine = bench()
        hear(Array(repeating: -70, count: 4), on: engine, atMs: Self.now - 500)
        let first = engine.refresh(nowMs: Self.now)
        hear(Array(repeating: -70, count: 4), on: engine, atMs: Self.now + 500)
        let second = engine.refresh(nowMs: Self.now + 1_000)

        for id in ids {
            XCTAssertEqual(first.sampleStats[id]?.count, 5)
            XCTAssertEqual(second.sampleStats[id]?.count, 5)
        }
    }
}

/// The app's engine against the scenarios.
final class PathLossPositioningScenariosTests: PositioningScenarios {
    override func engine(setup: PositioningSetup) -> any PositioningEngine {
        PathLossPositioningEngine(setup: setup)
    }
}
