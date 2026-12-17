package com.healthintel.wear

/**
 * Offline-resilient synthetic batch sync queue targeting `/v1/observations/batch`.
 */
class WearSyncClient(
    private val baseUrl: String,
    private val tenantId: String,
    private val accountId: String,
    private val subjectId: String,
) {
    private val pendingQueue = mutableListOf<WearObservationRecord>()

    fun enqueueSynthetic(record: WearObservationRecord) {
        check(WearSafetyConstants.SYNTHETIC_ONLY && !WearSafetyConstants.REAL_HEALTH_CONNECT_ENABLED) {
            "Live Health Connect ingestion prohibited while SYNTHETIC_ONLY=true"
        }
        require(record.consentVersion > 0) {
            "Explicit sync consent_version > 0 required before queueing"
        }
        pendingQueue.add(record)
    }

    fun buildRequestHeaders(): Map<String, String> = mapOf(
        "Content-Type" to "application/json",
        "x-actor-tenant-id" to tenantId,
        "x-actor-account-id" to accountId,
        "x-subject-id" to subjectId,
        "x-synthetic-only" to "true",
    )

    fun queuedCount(): Int = pendingQueue.size

    fun targetUrl(): String = "${baseUrl.trimEnd('/')}/v1/observations/batch"
}
