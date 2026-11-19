import Foundation

/// The app's `PositioningEngine`: each anchor's range comes from the median RSSI of its last
/// `rssiWindowMs` by the path loss model, the position from the `PositionEstimator`, and the
/// position shown moves towards that one no faster than `PositioningSetup.maxSpeedKmh`. The same
/// steps as the Android app's `PathLossPositioningEngine`:
///
/// 1. Record: each anchor's advertisements are kept for the last 3 s (at most 120); other beacons
///    are ignored.
/// 2. Median: once a second, each anchor heard within the window gets the median of its RSSIs.
/// 3. Distance: the median becomes a distance by the calibrated log-distance model.
/// 4. Position: the estimator places the phone from the distances.
/// 5. Speed limit: the position shown moves towards the new one by at most the speed times the time
///    since the last.
final class PathLossPositioningEngine: PositioningEngine {
    /// How long an advertisement counts toward a beacon's range. A longer window is steadier but
    /// trails a walking phone (about half the window: 1.5 m at 1 m/s). Same as Android.
    static let rssiWindowMs: Int64 = 3_000
    /// Room for 3 s of advertisements at up to 40 per second.
    static let rssiWindowCapacity = 120

    /// The readings of beacons that are no longer anchors are dropped.
    var setup: PositioningSetup {
        didSet {
            let ids = Set(setup.anchors.map(\.id))
            windows = windows.filter { ids.contains($0.key) }
        }
    }

    private let estimator: any PositionEstimator
    private var windows: [BeaconID: RSSIWindow] = [:]
    /// The last position shown and when, where the next refresh is limited from.
    private var lastShown: TimedPosition?
    /// Where the last refresh was limited from, so ranging again at the same moment (a new
    /// calibration) starts from there and not from that refresh's own result.
    private var limitedFrom: TimedPosition?
    private var lastRefreshMs: Int64?

    init(estimator: any PositionEstimator = MultilaterationEstimator(), setup: PositioningSetup = PositioningSetup()) {
        self.estimator = estimator
        self.setup = setup
    }

    /// Every advertisement counts, not just the latest: the range comes from their median. Only the
    /// anchors' are kept, which bounds the memory by the number of anchors however many devices pass
    /// by.
    func record(beacon: BeaconID, rssi: Int, atMs: Int64) {
        guard setup.anchors.contains(where: { $0.id == beacon }) else { return }
        windows[beacon, default: RSSIWindow(durationMs: Self.rssiWindowMs, capacity: Self.rssiWindowCapacity)]
            .add(rssi: rssi, atMs: atMs)
    }

    func refresh(nowMs: Int64) -> PositioningUpdate {
        let calibration = setup.calibration
        var stats: [BeaconID: SampleStats] = [:]
        let ranges: [AnchorRange] = setup.anchors.compactMap { anchor in
            // An anchor not heard within the window has no range this time.
            guard let window = windows[anchor.id], let median = window.median(atMs: nowMs) else { return nil }
            let samples = window.samples(sinceMs: nowMs - PositioningRefresh.intervalMs)
            stats[anchor.id] = SampleStats(count: samples.count, stdDev: Self.standardDeviation(of: samples))
            return AnchorRange(anchor: anchor, distanceMeters: calibration.distanceMeters(rssi: median), rssi: median)
        }
        // Ranging again at the same moment starts from where the last refresh started.
        let from = nowMs == lastRefreshMs ? limitedFrom : lastShown
        let fix = estimator.estimate(ranges).map { computed in
            ObserverFix(
                readings: computed.readings,
                position: MotionLimit.limited(
                    from: from?.position,
                    to: computed.position,
                    maxSpeedKmh: setup.maxSpeedKmh,
                    elapsedSeconds: from.map { Double(nowMs - $0.atMs) / 1_000 } ?? 0
                ),
                uncertaintyMeters: computed.uncertaintyMeters
            )
        }
        lastRefreshMs = nowMs
        limitedFrom = from
        lastShown = fix.map { TimedPosition(position: $0.position, atMs: nowMs) } ?? from
        return PositioningUpdate(atMs: nowMs, ranges: ranges, fix: fix, sampleStats: stats)
    }

    func rangeAgain() -> PositioningUpdate? {
        lastRefreshMs.map { refresh(nowMs: $0) }
    }

    func reset() {
        windows = [:]
        lastShown = nil
        limitedFrom = nil
        lastRefreshMs = nil
    }

    private struct TimedPosition {
        let position: Point2D
        let atMs: Int64
    }

    /// Sample standard deviation (n-1 denominator). 0 when there are fewer than 2 samples to compare,
    /// same as Android.
    private static func standardDeviation(of samples: [Int]) -> Double {
        guard samples.count > 1 else { return 0 }
        let mean = Double(samples.reduce(0, +)) / Double(samples.count)
        let variance = samples.reduce(0.0) { $0 + pow(Double($1) - mean, 2) } / Double(samples.count - 1)
        return variance.squareRoot()
    }
}
