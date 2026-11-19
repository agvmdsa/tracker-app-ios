import Foundation
import Observation
import os

/// Observing, live: every advertisement the scanner hears goes into a `PositioningEngine`, which is
/// refreshed once a second; the result is shown on the Observer screen and reported to the API. The
/// engine is behind its contract (`PositioningEngine`), so another one — a trained model, say — is
/// one argument away. The Android app's `DeviceListViewModel` does the same with its engine.
@Observable
@MainActor
final class PositioningSession {
    private static let logger = Logger(subsystem: "com.airtagclone.TrackerApp", category: "PositioningSession")
    private static let refreshInterval = TimeInterval(PositioningRefresh.intervalMs) / 1_000

    private(set) var anchorRanges: [AnchorRange] = []
    private(set) var fix: ObserverFix?

    /// The anchors and the calibration the engine positions with now.
    var setup: PositioningSetup {
        calibrationStore.positioningSetup(anchors: anchorStore.anchors)
    }

    /// The model the ranges come from, for the anchors configured now.
    var calibration: PathLossCalibration { setup.calibration }

    /// The strongest anchor's current median, to take as "RSSI encostado" while touching it. Nil until
    /// an anchor is ranged.
    var currentTouchRSSI: Double? {
        anchorRanges.compactMap(\.rssi).max()
    }

    /// The mean of the anchors' current median RSSIs, to take as "RSSI no centro" while standing in
    /// the middle. Nil until an anchor is ranged.
    var currentCenterRSSI: Double? {
        let rssis = anchorRanges.compactMap(\.rssi)
        guard !rssis.isEmpty else { return nil }
        return rssis.reduce(0, +) / Double(rssis.count)
    }

    @ObservationIgnored private let scanner: any BeaconScanning
    @ObservationIgnored private let anchorStore: AnchorStore
    @ObservationIgnored private let calibrationStore: CalibrationStore
    @ObservationIgnored private let engine: any PositioningEngine
    @ObservationIgnored private let observerID: BeaconID
    @ObservationIgnored private let reporter: (any PositioningReporting)?
    @ObservationIgnored private var listener: ScanListener?
    @ObservationIgnored private var refreshTimer: Timer?

    init(
        scanner: any BeaconScanning,
        anchorStore: AnchorStore,
        calibrationStore: CalibrationStore,
        engine: any PositioningEngine = PathLossPositioningEngine(),
        observerID: BeaconID = DeviceIdentity.beaconID,
        reporter: (any PositioningReporting)? = nil
    ) {
        self.scanner = scanner
        self.anchorStore = anchorStore
        self.calibrationStore = calibrationStore
        self.engine = engine
        self.observerID = observerID
        self.reporter = reporter
    }

    func start() {
        engine.reset()
        engine.setup = setup
        // Every advertisement, not just the latest per beacon: the range comes from their median.
        listener?.cancel()
        listener = scanner.listen { [weak self] sighting in
            self?.engine.record(beacon: sighting.beaconID, rssi: sighting.rssi, atMs: sighting.monotonicMs)
        }
        refreshTimer?.invalidate()
        refreshTimer = Timer.scheduledTimer(withTimeInterval: Self.refreshInterval, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.refresh() }
        }
    }

    /// Stops listening and forgets the readings.
    func stop() {
        listener?.cancel()
        listener = nil
        refreshTimer?.invalidate()
        refreshTimer = nil
        engine.reset()
    }

    /// `nowMs` is on `MonotonicClock`, the sightings' clock; tests pass their own.
    func refresh(nowMs: Int64 = MonotonicClock.nowMs()) {
        engine.setup = setup
        let update = engine.refresh(nowMs: nowMs)
        show(update)
        report(update)
    }

    /// The anchors or the calibration changed: shows them at once, from the last refresh's readings,
    /// instead of on the next refresh. Not reported: the API gets one report a second.
    func setupChanged() {
        engine.setup = setup
        if let update = engine.rangeAgain() { show(update) }
    }

    private func show(_ update: PositioningUpdate) {
        anchorRanges = update.ranges
        fix = update.fix
    }

    private func report(_ update: PositioningUpdate) {
        guard let reporter, !update.ranges.isEmpty else { return }
        let observerID = observerID
        let deviceModel = DeviceIdentity.model
        let reports = update.ranges.map { range in
            let stats = update.sampleStats[range.anchor.id] ?? SampleStats(count: 0, stdDev: 0)
            return PositioningReport(
                observerID: observerID.value,
                anchorID: range.anchor.id.value,
                rssi: Int((range.rssi ?? 0).rounded()),
                distanceMeters: range.distanceMeters,
                seenAt: Date(),
                sampleCount: stats.count,
                rssiStdDev: stats.stdDev,
                deviceModel: deviceModel
            )
        }
        let fixReport = update.fix.map { fix in
            ObserverFixReport(
                observerID: observerID.value,
                x: fix.position.x,
                y: fix.position.y,
                uncertaintyMeters: fix.uncertaintyMeters,
                recordedAt: Date(),
                anchorCount: update.ranges.count
            )
        }
        Task {
            await Self.send { try await reporter.send(reports) }
            if let fixReport {
                await Self.send { try await reporter.send(fixReport) }
            }
        }
    }

    /// A cancelled task stops quietly instead of being logged as a failed report — the fix the
    /// Android app needed (`sendOrLog`).
    private static func send(_ operation: () async throws -> Void) async {
        do {
            try await operation()
        } catch is CancellationError {
            return
        } catch {
            logger.error("failed to report: \(error.localizedDescription, privacy: .public)")
        }
    }
}
