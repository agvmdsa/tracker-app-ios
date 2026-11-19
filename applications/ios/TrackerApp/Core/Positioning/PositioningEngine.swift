import Foundation

/// Where the phone is, from every advertisement it hears: what `PositioningSession` (live) and
/// `PositioningReplay` (over a recording) depend on, so one engine can be swapped for another.
/// `PathLossPositioningEngine` is the app's. The Android app has the same contract
/// (`:core:positioning`'s `PositioningEngine`), kept equal by the same scenarios
/// (`PositioningScenarios` in the tests).
///
/// Whoever owns an engine `record`s every sighting and `refresh`es it every `refreshIntervalMs`.
/// An engine holds the readings of one observing session. Not thread-safe: use it from one actor.
protocol PositioningEngine: AnyObject {
    /// The anchors and the calibration to position with. A new one applies from the next
    /// `refresh`, or at once with `rangeAgain`.
    var setup: PositioningSetup { get set }

    /// One advertisement of `beacon`, heard at `atMs` on the clock `refresh` is asked on.
    func record(beacon: BeaconID, rssi: Int, atMs: Int64)

    /// Where the phone is at `nowMs`, from what was recorded.
    func refresh(nowMs: Int64) -> PositioningUpdate

    /// The last refresh again, at the same moment and from the same readings, with the current
    /// `setup`: a new calibration shows at once instead of on the next refresh. Nil before the
    /// first refresh.
    func rangeAgain() -> PositioningUpdate?

    /// Forgets every reading and the position shown, as when observing starts over.
    func reset()
}

enum PositioningRefresh {
    /// How often the owner refreshes, and so the span `SampleStats` count. Same as Android.
    static let intervalMs: Int64 = 1_000
}

/// What a `PositioningEngine` ranges and places with: the anchors and the calibration on screen.
struct PositioningSetup: Equatable {
    var anchors: [Anchor] = []
    /// "RSSI no centro": read as the anchors' mean distance to their middle.
    var centerRSSI: Double = PathLossModel.defaultCenterRSSI
    /// "RSSI encostado": read as `PathLossModel.touchDistanceMeters`. With the center's it fixes the
    /// exponent too.
    var touchRSSI: Double = PathLossModel.defaultTouchRSSI
    /// How fast the phone can move between fixes; nil shows every fix as computed.
    var maxSpeedKmh: Double? = MotionLimit.defaultMaxSpeedKmh

    /// The model the ranges come from, for these anchors. Fewer than two anchors have no middle,
    /// so the bench square's is used.
    var calibration: PathLossCalibration {
        PathLossModel.calibration(
            centerRSSI: centerRSSI,
            centerDistanceMeters: PathLossModel.centerDistanceMeters(of: anchors.map(\.position))
                ?? PathLossModel.benchCenterDistanceMeters,
            touchRSSI: touchRSSI
        )
    }
}

/// How many advertisements one range was built from since the last refresh, and their spread in
/// dB: what the API gets as `sampleCount`/`rssiStdDev`.
struct SampleStats: Equatable {
    let count: Int
    let stdDev: Double
}

/// What one `PositioningEngine.refresh` worked out. The API gets each range's distance and the map
/// draws it, so an engine has to give one per anchor heard.
struct PositioningUpdate {
    /// When, on the sightings' clock.
    let atMs: Int64
    /// One per anchor heard within the window.
    let ranges: [AnchorRange]
    /// Where the phone is shown: the estimator's position, moved from the last one no further than
    /// the speed limit allows. Nil while the ranges can't place it.
    let fix: ObserverFix?
    /// For each anchor in `ranges`.
    let sampleStats: [BeaconID: SampleStats]
}
