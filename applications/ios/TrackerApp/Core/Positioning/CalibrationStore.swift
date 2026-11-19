import Foundation
import Observation

/// The positioning calibration — "RSSI no centro", "RSSI encostado" and the speed limit — kept in
/// one place: the Observer screen shows and edits it, and every fingerprint recording copies it into
/// its metadata, so the recording can be replayed with what the app used. The Android app's
/// `CalibrationStore`. Persisted in `UserDefaults` under the keys the screen's `@AppStorage` used, so
/// what phones already saved still loads.
@Observable
@MainActor
final class CalibrationStore {
    private enum Key {
        static let centerRSSI = "trackerapp.positioning.centerRSSI"
        static let touchRSSI = "trackerapp.positioning.touchRSSI"
        static let isSpeedLimited = "trackerapp.positioning.isSpeedLimited"
        static let maxSpeedKmh = "trackerapp.positioning.maxSpeedKmh"
    }

    /// Read as the anchors' mean distance to their middle.
    var centerRSSI: Double {
        didSet { defaults.set(centerRSSI, forKey: Key.centerRSSI) }
    }

    /// Read as `PathLossModel.touchDistanceMeters`.
    var touchRSSI: Double {
        didSet { defaults.set(touchRSSI, forKey: Key.touchRSSI) }
    }

    /// "Limitar pela velocidade".
    var isSpeedLimited: Bool {
        didSet { defaults.set(isSpeedLimited, forKey: Key.isSpeedLimited) }
    }

    /// Kept while the limit is off, for when it is turned on again.
    var maxSpeedKmh: Double {
        didSet { defaults.set(maxSpeedKmh, forKey: Key.maxSpeedKmh) }
    }

    /// The speed limit in force; nil when off.
    var speedLimitKmh: Double? { isSpeedLimited ? maxSpeedKmh : nil }

    /// `UserDefaults` is thread-safe (Apple documents it so), but this SDK doesn't mark it `Sendable`.
    @ObservationIgnored nonisolated(unsafe) private let defaults: UserDefaults

    nonisolated init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        _centerRSSI = defaults.object(forKey: Key.centerRSSI) as? Double ?? PathLossModel.defaultCenterRSSI
        _touchRSSI = defaults.object(forKey: Key.touchRSSI) as? Double ?? PathLossModel.defaultTouchRSSI
        _isSpeedLimited = defaults.object(forKey: Key.isSpeedLimited) as? Bool ?? true
        _maxSpeedKmh = defaults.object(forKey: Key.maxSpeedKmh) as? Double ?? MotionLimit.defaultMaxSpeedKmh
    }

    /// What the engine positions with for `anchors`: the one conversion the screen and the
    /// recordings both use.
    func positioningSetup(anchors: [Anchor]) -> PositioningSetup {
        PositioningSetup(anchors: anchors, centerRSSI: centerRSSI, touchRSSI: touchRSSI, maxSpeedKmh: speedLimitKmh)
    }
}
