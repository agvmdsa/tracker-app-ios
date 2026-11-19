import CoreMotion
import Observation

@Observable
@MainActor
final class DeviceMotionReader {
    /// Well above the beacons' 10 advertisements per second, so the reading attached to each one is
    /// never more than 20 ms old. Recorded in each recording's metadata.
    static let updateInterval: TimeInterval = 1.0 / 50.0

    private(set) var latest: DeviceMotionSample?

    private let motionManager = CMMotionManager()

    nonisolated init() {}

    func start() {
        guard motionManager.isDeviceMotionAvailable, !motionManager.isDeviceMotionActive,
              CMMotionManager.availableAttitudeReferenceFrames().contains(.xMagneticNorthZVertical)
        else { return }
        motionManager.deviceMotionUpdateInterval = Self.updateInterval
        // The Android app's yaw is tied to magnetic north (`TYPE_ROTATION_VECTOR` uses the magnetometer),
        // so this one is too: it needs the magnetic-north frame for CoreMotion to report the field at all.
        // iOS may ask for the figure-8 movement that calibrates the compass.
        motionManager.showsDeviceMovementDisplay = true
        motionManager.startDeviceMotionUpdates(using: .xMagneticNorthZVertical, to: .main) { [weak self] motion, _ in
            guard let motion else { return }
            // Delivered on the main queue, as requested above. No sample when the field gives no yaw.
            MainActor.assumeIsolated {
                self?.latest = DeviceMotionSample(gravity: motion.gravity, magneticField: motion.magneticField.field)
            }
        }
    }

    func stop() {
        motionManager.stopDeviceMotionUpdates()
        latest = nil
    }
}

extension DeviceMotionReader: DeviceMotionReading {}

extension DeviceMotionSample {
    /// The angles `SensorManager.getOrientation()` gives on Android, from what CoreMotion reports in the
    /// phone's own axes (x right, y toward the top, z out of the screen: the same on both platforms):
    /// the gravity vector and Earth's magnetic field. It is `getRotationMatrix(gravity, geomagnetic)`
    /// followed by `getOrientation()`: east is the field crossed with "up" (against gravity), north is up
    /// crossed with east, and the three angles are read off where those point in the phone's axes.
    ///
    /// Nil when the field has no horizontal part to take the yaw from (it is absent, or within about 6
    /// degrees of the vertical): `getRotationMatrix` gives up there too.
    init?(gravity: CMAcceleration, magneticField field: CMMagneticField) {
        let gravityLength = (gravity.x * gravity.x + gravity.y * gravity.y + gravity.z * gravity.z).squareRoot()
        let fieldLength = (field.x * field.x + field.y * field.y + field.z * field.z).squareRoot()
        guard gravityLength > 0, fieldLength > 0 else { return nil }
        let up = (x: -gravity.x / gravityLength, y: -gravity.y / gravityLength, z: -gravity.z / gravityLength)

        let east = (
            x: field.y * up.z - field.z * up.y,
            y: field.z * up.x - field.x * up.z,
            z: field.x * up.y - field.y * up.x
        )
        let eastLength = (east.x * east.x + east.y * east.y + east.z * east.z).squareRoot()
        guard eastLength / fieldLength >= 0.1 else { return nil }
        let eastY = east.y / eastLength
        let eastX = east.x / eastLength
        let eastZ = east.z / eastLength
        // North's y: the y of `up` crossed with east.
        let northY = up.z * eastX - up.x * eastZ

        self.init(
            roll: atan2(-up.x, up.z),
            pitch: asin(min(1, max(-1, -up.y))),
            yaw: atan2(eastY, northY)
        )
    }
}
