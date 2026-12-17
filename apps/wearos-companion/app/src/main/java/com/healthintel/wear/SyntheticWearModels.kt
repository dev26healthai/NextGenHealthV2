package com.healthintel.wear

object WearSafetyConstants {
    const val SYNTHETIC_ONLY: Boolean = true
    const val REAL_HEALTH_CONNECT_ENABLED: Boolean = false
}

/**
 * DCR-01 honesty: unknown wearable OS or firmware is never fabricated as a concrete string.
 */
sealed class ObservedVersion {
    data class Known(val value: String) : ObservedVersion()
    data object Unknown : ObservedVersion()

    fun displayValue(): String = when (this) {
        is Known -> value
        Unknown -> "UNKNOWN"
    }
}

data class WearDeviceMetadata(
    val sourceId: String,
    val model: ObservedVersion = ObservedVersion.Unknown,
    val wearableOs: ObservedVersion = ObservedVersion.Unknown,
    val firmware: ObservedVersion = ObservedVersion.Unknown,
)

data class WearObservationRecord(
    val id: String,
    val metricCode: String,
    val valueNumber: Double,
    val unit: String,
    val observedAtIso: String,
    val consentVersion: Int,
)
