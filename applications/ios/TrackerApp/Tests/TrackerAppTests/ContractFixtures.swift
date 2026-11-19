import Foundation

/// The expected files of the Android app's contract tests, copied here verbatim
/// (`applications/android/core/dataset/src/test/resources/contracts/` and
/// `applications/android/app/src/test/resources/contracts/`): the two apps write the same recordings
/// and send the API the same JSON, and when one of these tests fails the change broke the shared
/// format, not the fixture. Update both apps' copies together.
enum ContractFixtures {
    static let fingerprintCSV = #"""
t_ms,timestamp_ms,node,model,system_version,beacon,rssi,roll,pitch,yaw,relative_altitude_m,pressure_kpa,motion_state,motion_confidence,session,point,x,y
123456789,1767323045678,AABBCCDD,"Pixel 8,Pro ""X""","Android 15",9F3C1A02,-67,0.1235,-1.5000,3.1416,1.235,101.325,walking,87,S1,P3,2.00,4.50
123456789,1767323045678,AABBCCDD,"Pixel 8","Android 15",9F3C1A02,-67,,,,,,,,S1,P3,2.00,4.50
"""#
    static let metadataV2 = #"""
{
    "schema_version": 2,
    "platform": "Android",
    "node": "AABBCCDD",
    "model": "Pixel 8",
    "system_version": "Android 15",
    "session": "S1",
    "point": "P3",
    "x": 2.0,
    "y": 4.5,
    "csv_file": "20260102-030405_S1_P3.csv",
    "started_t_ms": 1000,
    "ended_t_ms": 61000,
    "started_timestamp_ms": 1767323045678,
    "ended_timestamp_ms": 1767323105678,
    "planned_duration_s": 60.0,
    "records_per_beacon": {
        "9F3C1A02": 412,
        "BEAC0001": 398
    },
    "scan_api": "scan settings",
    "orientation_convention": "orientation convention",
    "orientation_rate_hz": 50.0,
    "altitude_convention": "altitude convention",
    "motion_activity_convention": "motion activity convention",
    "beacons": [
        {
            "id": "9F3C1A02",
            "label": "A",
            "x": 0.0,
            "y": 0.0,
            "height_m": 1.2
        },
        {
            "id": "BEAC0001",
            "label": "B",
            "x": 2.5,
            "y": 0.0,
            "height_m": null
        }
    ],
    "positioning": {
        "center_rssi": -72.0,
        "touch_rssi": -38.0,
        "max_speed_kmh": 2.0,
        "reference_rssi": -66.5,
        "path_loss_exponent": 1.5,
        "uses_touch_rssi": true,
        "rssi_window_ms": 3000,
        "refresh_interval_ms": 1000
    }
}
"""#
    static let metadataV1 = #"""
{
    "schema_version": 1,
    "platform": "Android",
    "node": "AABBCCDD",
    "model": "Pixel 8",
    "system_version": "Android 15",
    "session": "S1",
    "point": "P3",
    "x": 2.0,
    "y": 4.5,
    "csv_file": "20260102-030405_S1_P3.csv",
    "started_t_ms": 1000,
    "ended_t_ms": 61000,
    "started_timestamp_ms": 1767323045678,
    "ended_timestamp_ms": 1767323105678,
    "planned_duration_s": 60.0,
    "records_per_beacon": {
        "9F3C1A02": 412,
        "BEAC0001": 398
    },
    "scan_api": "scan settings",
    "orientation_convention": "orientation convention",
    "orientation_rate_hz": 50.0,
    "altitude_convention": "altitude convention",
    "motion_activity_convention": "motion activity convention",
    "beacons": [
        {
            "id": "9F3C1A02",
            "label": "A",
            "x": 0.0,
            "y": 0.0,
            "height_m": 1.2
        },
        {
            "id": "BEAC0001",
            "label": "B",
            "x": 2.5,
            "y": 0.0,
            "height_m": null
        }
    ]
}
"""#
    static let apiFingerprints = #"""
[
    {
        "nodeID": "AABBCCDD",
        "platform": "Android",
        "model": "Pixel 8,Pro \"X\"",
        "systemVersion": "Android 15",
        "beaconID": "9F3C1A02",
        "rssi": -67,
        "roll": 0.1234567,
        "pitch": -1.5,
        "yaw": 3.14159265,
        "relativeAltitudeM": 1.23456,
        "pressureKPa": 101.3254,
        "motionState": "walking",
        "motionConfidence": 87,
        "session": "S1",
        "point": "P3",
        "x": 2.0,
        "y": 4.5,
        "seenAt": "2026-01-02T03:04:05.678Z"
    },
    {
        "nodeID": "AABBCCDD",
        "platform": "Android",
        "model": "Pixel 8",
        "systemVersion": "Android 15",
        "beaconID": "9F3C1A02",
        "rssi": -67,
        "session": "S1",
        "point": "P3",
        "x": 2.0,
        "y": 4.5,
        "seenAt": "2026-01-02T03:04:05.678Z"
    }
]
"""#
    static let apiFix = #"""
{
    "observerID": "AABBCCDD",
    "x": 1.0,
    "y": 2.0,
    "uncertaintyMeters": 0.3,
    "recordedAt": "2026-01-01T00:00:00Z",
    "anchorCount": 3
}
"""#
    static let apiSightings = #"""
[
    {
        "observerID": "AABBCCDD",
        "anchorID": "11223344",
        "rssi": -65,
        "distanceMeters": 1.5,
        "seenAt": "2026-01-01T00:00:00Z",
        "sampleCount": 5,
        "rssiStdDev": 1.2,
        "deviceModel": "Pixel 6"
    }
]
"""#
}
