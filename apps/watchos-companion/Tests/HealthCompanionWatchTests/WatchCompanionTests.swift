import XCTest
@testable import HealthCompanionWatch

final class WatchCompanionTests: XCTestCase {
    func testSyntheticOnlyAndUnknownMetadataHonesty() {
        XCTAssertTrue(WatchSafetyConstants.syntheticOnly)
        XCTAssertFalse(WatchSafetyConstants.realHealthKitEnabled)
        XCTAssertEqual(ObservedVersion.unknown.displayValue, "UNKNOWN")
        XCTAssertEqual(ObservedVersion.known("watchOS 10.6").displayValue, "watchOS 10.6")

        let meta = WatchDeviceMetadata(sourceId: "src-watch-1")
        XCTAssertEqual(meta.model, .unknown)
        XCTAssertEqual(meta.firmware, .unknown)
    }

    func testConsentRequiredBeforeQueueingAndBatchHeaders() throws {
        let client = WatchSyncClient(
            baseURL: URL(string: "http://127.0.0.1:8000")!,
            tenantId: "tenant-demo",
            accountId: "acc-demo",
            subjectId: "11111111-1111-4111-8111-111111111111"
        )

        let unconsented = WatchObservationRecord(
            id: "obs-0",
            metricCode: "rhr",
            valueNumber: 62.0,
            unit: "bpm",
            observedAtIso: "2026-12-17T08:00:00Z",
            consentVersion: 0
        )
        XCTAssertThrowsError(try client.enqueueSynthetic(unconsented))

        let consented = WatchObservationRecord(
            id: "obs-1",
            metricCode: "rhr",
            valueNumber: 62.0,
            unit: "bpm",
            observedAtIso: "2026-12-17T08:00:00Z",
            consentVersion: 1
        )
        try client.enqueueSynthetic(consented)
        let req = try client.buildBatchRequest()
        XCTAssertEqual(req.httpMethod, "POST")
        XCTAssertTrue(req.url?.path.hasSuffix("/v1/observations/batch") == true)
        XCTAssertEqual(req.value(forHTTPHeaderField: "x-actor-tenant-id"), "tenant-demo")
        XCTAssertEqual(req.value(forHTTPHeaderField: "x-synthetic-only"), "true")
    }
}
