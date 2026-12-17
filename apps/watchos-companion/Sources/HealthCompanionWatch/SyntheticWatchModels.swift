import Foundation

/// Synthetic-only watchOS companion contracts (DCR-01 / SYNTHETIC_ONLY=true).
public enum WatchSafetyConstants {
    public static let syntheticOnly: Bool = true
    public static let realHealthKitEnabled: Bool = false
}

public enum ObservedVersion: Equatable, Codable, Sendable {
    case known(String)
    case unknown

    public var displayValue: String {
        switch self {
        case .known(let value):
            return value
        case .unknown:
            return "UNKNOWN"
        }
    }
}

public struct WatchDeviceMetadata: Equatable, Sendable {
    public let sourceId: String
    public let model: ObservedVersion
    public let wearableOS: ObservedVersion
    public let firmware: ObservedVersion

    public init(
        sourceId: String,
        model: ObservedVersion = .unknown,
        wearableOS: ObservedVersion = .unknown,
        firmware: ObservedVersion = .unknown
    ) {
        self.sourceId = sourceId
        self.model = model
        self.wearableOS = wearableOS
        self.firmware = firmware
    }
}

public struct WatchObservationRecord: Codable, Sendable {
    public let id: String
    public let metricCode: String
    public let valueNumber: Double
    public let unit: String
    public let observedAtIso: String
    public let consentVersion: Int

    public init(
        id: String,
        metricCode: String,
        valueNumber: Double,
        unit: String,
        observedAtIso: String,
        consentVersion: Int
    ) {
        self.id = id
        self.metricCode = metricCode
        self.valueNumber = valueNumber
        self.unit = unit
        self.observedAtIso = observedAtIso
        self.consentVersion = consentVersion
    }
}
