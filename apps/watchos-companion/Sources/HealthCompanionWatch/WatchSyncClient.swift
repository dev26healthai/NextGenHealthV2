import Foundation

public enum WatchSyncError: Error, Equatable {
    case realHealthKitProhibited
    case consentRequired
    case networkFailure(String)
}

/// Offline-queued synthetic batch sync client for `/v1/observations/batch`.
public final class WatchSyncClient {
    private let baseURL: URL
    private let tenantId: String
    private let accountId: String
    private let subjectId: String
    private var pendingQueue: [WatchObservationRecord] = []

    public init(baseURL: URL, tenantId: String, accountId: String, subjectId: String) {
        self.baseURL = baseURL
        self.tenantId = tenantId
        self.accountId = accountId
        self.subjectId = subjectId
    }

    public func enqueueSynthetic(_ record: WatchObservationRecord) throws {
        guard WatchSafetyConstants.syntheticOnly, !WatchSafetyConstants.realHealthKitEnabled else {
            throw WatchSyncError.realHealthKitProhibited
        }
        guard record.consentVersion > 0 else {
            throw WatchSyncError.consentRequired
        }
        pendingQueue.append(record)
    }

    public func buildBatchRequest() throws -> URLRequest {
        var req = URLRequest(url: baseURL.appendingPathComponent("/v1/observations/batch"))
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(tenantId, forHTTPHeaderField: "x-actor-tenant-id")
        req.setValue(accountId, forHTTPHeaderField: "x-actor-account-id")
        req.setValue(subjectId, forHTTPHeaderField: "x-subject-id")
        req.setValue("true", forHTTPHeaderField: "x-synthetic-only")
        req.httpBody = try JSONEncoder().encode(["observations": pendingQueue])
        return req
    }
}
