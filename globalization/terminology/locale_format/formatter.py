"""Locale-Aware Display Formatting Preserving Canonical Numeric Values (I18N-06, TI18N06)."""

from __future__ import annotations

from dataclasses import dataclass

LOCALE_DECIMALS = {
    "en-IN": ".",
    "hi-IN": ".",
    "ar-AE": "٫",
    "ja-JP": ".",
    "de-DE": ",",
}


@dataclass(frozen=True)
class FormattedMetricDisplay:
    canonical_value: float
    canonical_unit: str
    display_text: str
    locale_tag: str


class LocaleFormatter:
    """Formats values for display per BCP-47 locale without mutating canonical numbers or units."""

    def format_value(
        self,
        *,
        canonical_value: float,
        canonical_unit: str,
        locale_tag: str,
        prefer_fahrenheit: bool = False,
    ) -> FormattedMetricDisplay:
        val = canonical_value
        unit = canonical_unit
        if prefer_fahrenheit and canonical_unit == "°C":
            val = round((canonical_value * 9.0 / 5.0) + 32.0, 1)
            unit = "°F"

        sep = LOCALE_DECIMALS.get(locale_tag, ".")
        num_str = f"{val:.1f}".replace(".", sep)
        return FormattedMetricDisplay(
            canonical_value=canonical_value,
            canonical_unit=canonical_unit,
            display_text=f"{num_str} {unit}",
            locale_tag=locale_tag,
        )
