"""Version-Pinned HL7 FHIR R4 & International Patient Summary (IPS) Exporter (PR-19, GHP-01..03)."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from health_contracts.observation import CanonicalObservation

# Verified LOINC & UCUM mappings (Ch. 05 / Ch. 46)
LOINC_CODES = {
    "rhr": ("40443-4", "Resting heart rate", "bpm", "/min"),
    "hrv_rmssd": ("80404-7", "R-R interval.standard deviation (RMSSD)", "ms", "ms"),
    "sleep_duration": ("93832-4", "Sleep duration", "min", "min"),
    "steps": ("55423-8", "Number of steps", "count", "{steps}"),
    "respiratory_rate": ("9279-1", "Respiratory rate", "breaths/min", "/min"),
}


class FhirIpsExporter:
    """Builds version-pinned FHIR R4 IPS Bundle preserving original units, method provenance, and explicit missingness."""

    IPS_PROFILE = "http://hl7.org/fhir/uv/ips/StructureDefinition/Bundle-uv-ips|2.0.1"

    def export_ips_bundle(
        self,
        *,
        subject_id: str,
        consent_granted: bool,
        locale_tag: str,
        observations: list[CanonicalObservation],
        cutoff: datetime,
    ) -> dict[str, object]:
        if not consent_granted:
            raise PermissionError("Explicit export consent required before generating FHIR IPS bundle")

        entries: list[dict[str, object]] = [
            {
                "fullUrl": f"urn:uuid:{uuid4()}",
                "resource": {
                    "resourceType": "Composition",
                    "status": "final",
                    "type": {
                        "coding": [{"system": "http://loinc.org", "code": "60591-5", "display": "Patient summary Document"}]
                    },
                    "subject": {"reference": f"Patient/{subject_id}"},
                    "date": cutoff.isoformat(),
                    "language": locale_tag,
                    "title": "Health Intelligence Synthetic Patient Summary (Non-Diagnostic)",
                    "section": [
                        {
                            "title": "Wearable Measurements",
                            "code": {"coding": [{"system": "http://loinc.org", "code": "8716-3", "display": "Vital signs"}]},
                            "emptyReason": None if observations else {
                                "coding": [{"system": "http://terminology.hl7.org/CodeSystem/list-empty-reason", "code": "nilknown", "display": "No authorized observations"}]
                            },
                        },
                        {
                            "title": "Diagnoses & Allergies",
                            "emptyReason": {
                                "coding": [{"system": "http://terminology.hl7.org/CodeSystem/list-empty-reason", "code": "notasked", "display": "Excluded from wellness MVP"}]
                            },
                        },
                    ],
                },
            }
        ]

        for obs in observations[-25:]:
            loinc, display, orig_unit, ucum = LOINC_CODES.get(
                obs.metric_code, ("unknown", obs.metric_code, obs.unit, obs.unit)
            )
            entries.append(
                {
                    "fullUrl": f"urn:uuid:{obs.id}",
                    "resource": {
                        "resourceType": "Observation",
                        "id": str(obs.id),
                        "status": "final",
                        "code": {"coding": [{"system": "http://loinc.org", "code": loinc, "display": display}]},
                        "subject": {"reference": f"Patient/{subject_id}"},
                        "effectivePeriod": {
                            "start": obs.start_at.isoformat(),
                            "end": obs.end_at.isoformat(),
                        },
                        "valueQuantity": {
                            "value": obs.value_number,
                            "unit": orig_unit,
                            "system": "http://unitsofmeasure.org",
                            "code": ucum,
                        },
                        "method": {"text": f"{obs.origin_kind}:{obs.method}"},
                        "meta": {"tag": [{"code": str(obs.quality_state)}]},
                    },
                }
            )

        return {
            "resourceType": "Bundle",
            "id": str(uuid4()),
            "meta": {"profile": [self.IPS_PROFILE]},
            "type": "document",
            "timestamp": cutoff.isoformat(),
            "entry": entries,
        }
