import Foundation

/// One advertisement as a recording keeps it: a fingerprint row's `beacon`, `rssi` and `t_ms`.
struct RecordedSighting: Equatable {
    let beacon: BeaconID
    let rssi: Int
    let atMs: Int64
}

/// Runs a recording through a `PositioningEngine` the way the app runs it live, so what the app
/// would have shown each second — and how far that was from where the phone really stood — can be
/// worked out offline with the code the app ships. The same as the Android app's
/// `PositioningReplay`, which `make android-replay` runs on a computer over either app's recordings.
enum PositioningReplay {
    /// A refresh at every `PositioningRefresh.intervalMs` after `startMs`, up to `endMs`, with each
    /// of `sightings` recorded before the first refresh after it — as the app's once-a-second loop
    /// does with what the scan has delivered by then.
    ///
    /// `sightings` go in as heard, which is a recording's row order. A refresh happens before the
    /// first sighting heard after it; one heard later that is dated earlier counts from the next
    /// refresh on, as it would have live.
    ///
    /// `engine` is reset and given `setup` first, so the same one can replay one recording after
    /// another.
    static func replay(
        _ sightings: [RecordedSighting],
        setup: PositioningSetup,
        engine: any PositioningEngine = PathLossPositioningEngine(),
        startMs: Int64? = nil,
        endMs: Int64? = nil
    ) -> [PositioningUpdate] {
        let start = startMs ?? sightings.first?.atMs ?? 0
        let end = endMs ?? sightings.map(\.atMs).max() ?? start
        engine.reset()
        engine.setup = setup
        var updates: [PositioningUpdate] = []
        var nextRefreshMs = start + PositioningRefresh.intervalMs
        for sighting in sightings {
            while sighting.atMs > nextRefreshMs, nextRefreshMs <= end {
                updates.append(engine.refresh(nowMs: nextRefreshMs))
                nextRefreshMs += PositioningRefresh.intervalMs
            }
            engine.record(beacon: sighting.beacon, rssi: sighting.rssi, atMs: sighting.atMs)
        }
        while nextRefreshMs <= end {
            updates.append(engine.refresh(nowMs: nextRefreshMs))
            nextRefreshMs += PositioningRefresh.intervalMs
        }
        return updates
    }
}
