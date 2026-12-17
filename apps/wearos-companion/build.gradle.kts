// Synthetic-only Wear OS Compose Companion Scaffold (Blueprint v1.6 Ch. 32 / DCR-01)
plugins {
    id("com.android.application") version "8.5.0" apply false
    kotlin("android") version "2.0.0" apply false
}

// SYNTHETIC_ONLY = true; REAL_HEALTH_CONNECT_ENABLED = false until G1/G2 sign-off.
extra["syntheticOnly"] = true
extra["realHealthConnectEnabled"] = false
extra["targetOpenApiRoute"] = "/v1/observations/batch"
