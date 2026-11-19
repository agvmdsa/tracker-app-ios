import Foundation

/// Places the phone from the ranges of one refresh. `MultilaterationEstimator` is the one the app
/// uses; a trained model plugs in here instead — one that corrects the multilateration's error,
/// say, or one that matches the RSSIs against fingerprints recorded at known points (each
/// `AnchorRange` carries the median RSSI as well as the distance it was read as).
///
/// Each call stands on its own: following the phone over time is `MotionLimit`'s job, which the
/// engine applies to whatever this returns.
protocol PositionEstimator {
    /// Nil when `ranges` can't place the phone (fewer than three, or all in a line).
    func estimate(_ ranges: [AnchorRange]) -> ObserverFix?
}

/// The app's estimator: weighted least squares over the ranges (`Multilateration`).
struct MultilaterationEstimator: PositionEstimator {
    func estimate(_ ranges: [AnchorRange]) -> ObserverFix? {
        Multilateration.solve(readings: ranges)
    }
}

/// How far one `Anchor` currently looks, by `PathLossModel`.
struct AnchorRange {
    let anchor: Anchor
    let distanceMeters: Double
    /// The median RSSI (dBm) the distance was computed from, when it came from the radio. Shown on the
    /// map, because calibrating the path loss model needs the dBm and not only the distance.
    var rssi: Double? = nil
}

/// Where the observer came out, plus how much to distrust it.
///
/// `uncertaintyMeters` is the RMS amount by which the range circles fail to meet at `position`. It
/// measures disagreement between the anchors, not a bias shared by all of them (a mis-calibrated
/// reference RSSI, say): that moves the fix without widening this.
struct ObserverFix {
    let readings: [AnchorRange]
    let position: Point2D
    let uncertaintyMeters: Double
}
