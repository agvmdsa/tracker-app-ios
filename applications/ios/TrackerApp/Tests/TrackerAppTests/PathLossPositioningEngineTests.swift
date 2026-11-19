import XCTest
@testable import TrackerApp

/// How the app's engine does what the scenarios ask, exactly: the parts the session tests don't reach
/// (the estimator plugged in, ranging again, which readings are kept). Same cases as the Android app's
/// `PathLossPositioningEngineTest`.
final class PathLossPositioningEngineTests: XCTestCase {
    private let square = [Point2D(x: 0, y: 0), Point2D(x: 2.5, y: 0), Point2D(x: 2.5, y: 2.5), Point2D(x: 0, y: 2.5)]
    private let ids = ["9F3C1A02", "3F8A1C04", "1A2B3C4D", "B7E2F910"].map { BeaconID(hex: $0)! }
    private static let now: Int64 = 100_000

    private func anchors(at positions: [Point2D]) -> [Anchor] {
        positions.enumerated().map { index, position in Anchor(id: ids[index], label: "\(index)", position: position) }
    }

    private func hear(_ engine: PathLossPositioningEngine, _ index: Int, _ rssi: Int, atMs: Int64, times: Int = 1) {
        for _ in 0..<times { engine.record(beacon: ids[index], rssi: rssi, atMs: atMs) }
    }

    func test_aNewCalibration_rangesAgainAtOnce_fromTheSameReadings() throws {
        let engine = PathLossPositioningEngine(setup: PositioningSetup(anchors: anchors(at: square)))
        for index in square.indices { hear(engine, index, -76, atMs: Self.now) }
        _ = engine.refresh(nowMs: Self.now)

        engine.setup.centerRSSI = -76
        let update = try XCTUnwrap(engine.rangeAgain())

        XCTAssertEqual(update.atMs, Self.now)
        for range in update.ranges {
            XCTAssertEqual(range.distanceMeters, 2.5 / 2.0.squareRoot(), accuracy: 1e-9)
        }
    }

    /// A new calibration ranges again at the same moment: it starts from where the phone was shown
    /// before that refresh, not from the refresh's own result, so it can still move.
    func test_rangingAgainAfterACalibrationChange_isLimitedFromBeforeTheRefresh() throws {
        let engine = PathLossPositioningEngine(setup: PositioningSetup(anchors: anchors(at: square), maxSpeedKmh: 1))
        for index in square.indices { hear(engine, index, -70, atMs: Self.now, times: 5) }
        _ = engine.refresh(nowMs: Self.now)
        for (index, rssi) in [-30, -70, -70, -70].enumerated() { hear(engine, index, rssi, atMs: Self.now + 3_050, times: 5) }
        let before = try XCTUnwrap(engine.refresh(nowMs: Self.now + 3_100).fix).position

        engine.setup.centerRSSI = -71
        let again = try XCTUnwrap(engine.rangeAgain()?.fix).position

        let middle = Point2D(x: 1.25, y: 1.25)
        XCTAssertEqual(again.distance(to: middle), before.distance(to: middle), accuracy: 1e-6)
    }

    func test_eachRange_reportsHowManyAdvertisementsArrivedSinceTheLastRefresh_andTheirSpread() throws {
        let engine = PathLossPositioningEngine(setup: PositioningSetup(anchors: anchors(at: Array(square.prefix(1)))))
        hear(engine, 0, -60, atMs: Self.now - 1_500)
        for rssi in [-60, -62, -64] { hear(engine, 0, rssi, atMs: Self.now - 200) }

        let stats = try XCTUnwrap(engine.refresh(nowMs: Self.now).sampleStats[ids[0]])

        XCTAssertEqual(stats.count, 3)
        XCTAssertEqual(stats.stdDev, 2, accuracy: 1e-9)
    }

    /// Where a trained model plugs in: the engine ranges, the estimator places, and the speed limit
    /// still applies to what it says.
    func test_theEstimatorPlacesThePhoneFromTheRanges() throws {
        final class Fixed: PositionEstimator {
            var seen: [[AnchorRange]] = []
            func estimate(_ ranges: [AnchorRange]) -> ObserverFix? {
                seen.append(ranges)
                return ObserverFix(readings: ranges, position: Point2D(x: 2, y: 0), uncertaintyMeters: 0.3)
            }
        }
        let estimator = Fixed()
        let engine = PathLossPositioningEngine(estimator: estimator, setup: PositioningSetup(anchors: anchors(at: square), maxSpeedKmh: nil))
        for index in square.indices { hear(engine, index, -70, atMs: Self.now) }

        let fix = try XCTUnwrap(engine.refresh(nowMs: Self.now).fix)

        XCTAssertEqual(fix.position, Point2D(x: 2, y: 0))
        XCTAssertEqual(fix.uncertaintyMeters, 0.3)
        XCTAssertEqual(estimator.seen.count, 1)
        XCTAssertEqual(estimator.seen.first?.map(\.anchor.id), ids)
    }

    func test_onlyTheReadingsOfTheSetupsAnchorsAreKept() {
        let engine = PathLossPositioningEngine(setup: PositioningSetup(anchors: anchors(at: Array(square.prefix(3)))))
        for index in square.indices { hear(engine, index, -60, atMs: Self.now) }
        engine.setup.anchors = anchors(at: square)
        XCTAssertEqual(engine.refresh(nowMs: Self.now).ranges.map(\.anchor.id), Array(ids.prefix(3)), "heard before it was an anchor")

        hear(engine, 3, -60, atMs: Self.now)
        engine.setup.anchors = anchors(at: Array(square.prefix(3)))
        engine.setup.anchors = anchors(at: square)

        XCTAssertEqual(engine.refresh(nowMs: Self.now).ranges.map(\.anchor.id), Array(ids.prefix(3)), "dropped when it stopped being one")
    }
}

/// The replay's timing, the same cases as the Android app's `PositioningReplayTest`.
final class PositioningReplayTests: XCTestCase {
    private let ids = ["9F3C1A02", "3F8A1C04", "1A2B3C4D"].map { BeaconID(hex: $0)! }
    private static let start: Int64 = 20_000

    private var setup: PositioningSetup {
        PositioningSetup(anchors: [Point2D(x: 0, y: 0), Point2D(x: 2.5, y: 0), Point2D(x: 0, y: 2.5)].enumerated().map { index, position in
            Anchor(id: ids[index], label: ["A", "B", "C"][index], position: position)
        })
    }

    private func heard(atMs: Int64, rssi: Int = -60) -> [RecordedSighting] {
        ids.map { RecordedSighting(beacon: $0, rssi: rssi, atMs: atMs) }
    }

    func test_aRefreshEverySecondFromTheStart_eachWithWhatWasHeardUpToIt() throws {
        let start = Self.start
        let sightings = heard(atMs: start + 500) + heard(atMs: start + 1_000) + heard(atMs: start + 1_500, rssi: -70)

        let updates = PositioningReplay.replay(sightings, setup: setup, startMs: start, endMs: start + 2_000)

        XCTAssertEqual(updates.map(\.atMs), [start + 1_000, start + 2_000])
        XCTAssertEqual(updates[0].sampleStats[ids[0]]?.count, 2, "a sighting at the refresh's moment is in it")
        for range in updates[0].ranges { XCTAssertEqual(range.rssi, -60) }
        XCTAssertEqual(updates[1].sampleStats[ids[0]]?.count, 2, "one second of samples")
        for range in updates[1].ranges { XCTAssertEqual(range.rssi, -60, "the median of -60, -60, -70") }
    }

    func test_byDefault_itRunsFromTheFirstSightingToTheLast() {
        let start = Self.start
        let updates = PositioningReplay.replay(heard(atMs: start) + heard(atMs: start + 3_200), setup: setup)

        XCTAssertEqual(updates.map(\.atMs), [start + 1_000, start + 2_000, start + 3_000])
    }

    func test_aSightingDatedBeforeARefreshButHeardAfterOnePastIt_countsFromTheNextRefresh() {
        let start = Self.start
        let sightings = heard(atMs: start + 900)
            + [RecordedSighting(beacon: ids[0], rssi: -40, atMs: start + 1_100), RecordedSighting(beacon: ids[0], rssi: -40, atMs: start + 950)]

        let updates = PositioningReplay.replay(sightings, setup: setup, startMs: start, endMs: start + 2_000)

        func medianOfFirst(_ update: PositioningUpdate) -> Double? { update.ranges.first { $0.anchor.id == ids[0] }?.rssi }
        XCTAssertEqual(medianOfFirst(updates[0]), -60, "only the -60 at 900 ms")
        XCTAssertEqual(medianOfFirst(updates[1]), -40, "-60, -40 and the late -40")
    }

    /// Past the last sighting the refreshes go on, and the anchors drop out as their readings leave the
    /// window — what the screen shows when the beacons go quiet.
    func test_refreshesGoOnToTheEnd_withNothingHeardTheRangesRunOut() {
        let start = Self.start
        let updates = PositioningReplay.replay(heard(atMs: start), setup: setup, startMs: start, endMs: start + 4_000)

        XCTAssertEqual(updates.count, 4)
        XCTAssertEqual(updates[2].ranges.count, 3)
        XCTAssertTrue(updates[3].ranges.isEmpty)
    }

    func test_nothingHeard_isNothingToReplay() {
        XCTAssertTrue(PositioningReplay.replay([], setup: setup).isEmpty)
    }
}
