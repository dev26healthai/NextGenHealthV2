"""Global Context Engine separating independent dimensions (Blueprint Ch. 38, p. 94)."""

from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TrustedContext(BaseModel):
    """Immutable, server-derived trusted global context for a subject."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ui_locale: str = Field(min_length=2)
    conversation_locale: str = Field(min_length=2)
    residence_country: str = Field(min_length=2, max_length=2)
    current_country: str = Field(min_length=2, max_length=2)
    storefront_country: str = Field(min_length=2, max_length=2)
    currency: str = Field(min_length=3, max_length=3)
    jurisdiction: str = Field(min_length=2)
    data_home_cell: str = Field(min_length=1)
    iana_timezone: str = Field(min_length=1)
    context_revision: int = Field(ge=0)

    @field_validator("iana_timezone")
    @classmethod
    def validate_iana_timezone(cls, value: str) -> str:
        """Verify timezone is a canonical IANA tzdb identifier."""
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: {value}") from exc
        return value


def with_locale_preference(
    ctx: TrustedContext,
    *,
    ui_locale: str | None = None,
    conversation_locale: str | None = None,
) -> TrustedContext:
    """Update UI or conversation locale without mutating billing, jurisdiction, or data home (I18N-02 / REG-01)."""
    return ctx.model_copy(
        update={
            "ui_locale": ui_locale or ctx.ui_locale,
            "conversation_locale": conversation_locale or ctx.conversation_locale,
            "context_revision": ctx.context_revision + 1,
        }
    )


def with_travel_context(
    ctx: TrustedContext,
    *,
    current_country: str,
    iana_timezone: str,
) -> TrustedContext:
    """Record temporary travel location/timezone without changing data_home_cell, storefront, or currency (REG-09 / GOP-02)."""
    ZoneInfo(iana_timezone)
    return ctx.model_copy(
        update={
            "current_country": current_country.upper(),
            "iana_timezone": iana_timezone,
            "context_revision": ctx.context_revision + 1,
        }
    )
