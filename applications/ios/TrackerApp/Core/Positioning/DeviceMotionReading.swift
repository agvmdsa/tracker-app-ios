import Foundation

/// The phone's attitude (orientation), in radians, the way the Android app's
/// `SensorManager.getOrientation()` reports it, so both apps' recordings agree: `yaw` is the azimuth
/// (0 when the top of the phone points to magnetic north, positive clockwise seen from above), `pitch`
/// is -pi/2 when the phone is held upright, and `roll` is positive when its right edge goes down.
/// `DeviceMotionSample.init(gravity:magneticField:)` computes it from gravity and Earth's magnetic
/// field, which is what makes the reading tell how the phone is being held (and so how the body might
/// be blocking the antenna). `yaw` depends on the compass, so it is only as good as its calibration.
struct DeviceMotionSample: Equatable {
    let roll: Double
    let pitch: Double
    let yaw: Double
}

@MainActor
protocol DeviceMotionReading: AnyObject {
    /// The most recent reading; nil before the first one arrives or on hardware without the
    /// sensors device motion needs (the Simulator).
    var latest: DeviceMotionSample? { get }

    func start()
    func stop()
}
