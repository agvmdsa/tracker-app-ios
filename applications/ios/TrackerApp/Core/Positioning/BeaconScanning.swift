import Foundation

@MainActor
protocol BeaconScanning: AnyObject {
    /// The latest sighting of each beacon seen in the last few seconds.
    var sightings: [BeaconID: BeaconSighting] { get }
    var isBluetoothUnavailable: Bool { get }

    /// Starts listening: `onSighting` gets every advertisement received, not just the latest one per
    /// beacon, until the returned listener is cancelled. One radio scan serves every listener and runs
    /// while at least one listens, so the Positioning screen and a fingerprint recording never take
    /// it from each other (the Android app's `SharedBleScanner`).
    func listen(_ onSighting: @escaping @MainActor (BeaconSighting) -> Void) -> ScanListener
}

/// One listener of a `BeaconScanning`. `cancel()` stops it, and the radio when it was the last.
@MainActor
final class ScanListener {
    private var onCancel: (() -> Void)?

    init(onCancel: @escaping () -> Void) {
        self.onCancel = onCancel
    }

    /// Cancelling twice does nothing the second time.
    func cancel() {
        onCancel?()
        onCancel = nil
    }
}

/// The listeners of one scan: who gets each advertisement, and when the radio has to start (the
/// first listener) and can stop (the last one gone). `BeaconScanner` and the fakes share it.
@MainActor
final class ScanListeners {
    private var handlers: [Int: @MainActor (BeaconSighting) -> Void] = [:]
    private var nextID = 0
    private let onFirst: () -> Void
    private let onLast: () -> Void

    init(onFirst: @escaping () -> Void, onLast: @escaping () -> Void) {
        self.onFirst = onFirst
        self.onLast = onLast
    }

    var isEmpty: Bool { handlers.isEmpty }

    @discardableResult
    func add(_ handler: @escaping @MainActor (BeaconSighting) -> Void) -> ScanListener {
        let id = nextID
        nextID += 1
        let wasEmpty = handlers.isEmpty
        handlers[id] = handler
        if wasEmpty { onFirst() }
        return ScanListener { [weak self] in self?.remove(id) }
    }

    func notify(_ sighting: BeaconSighting) {
        for handler in handlers.values { handler(sighting) }
    }

    private func remove(_ id: Int) {
        guard handlers.removeValue(forKey: id) != nil else { return }
        if handlers.isEmpty { onLast() }
    }
}
