package com.healthintel.wear

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

/**
 * Billing-, quota-, and LLM-independent emergency guidance screen with logical RTL-safe padding (PR-09, FSE-03).
 */
@Composable
fun UrgentGuidanceScreen(
    emergencyContact: String,
    localizedMessage: String,
) {
    Column(
        modifier = Modifier.padding(PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 12.dp))
    ) {
        Text(text = "SYNTHETIC EMERGENCY GUIDANCE")
        Text(text = localizedMessage)
        Text(text = "Local Emergency Resource: $emergencyContact")
    }
}
