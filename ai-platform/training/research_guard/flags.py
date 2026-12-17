"""Default-Disabled Biological Simulation & Foundation-Model Research Guard (PR-21, T21)."""

from __future__ import annotations


class ResearchFlagGuard:
    """Denies direct research endpoint access unless explicitly enabled by an approved research protocol."""

    def __init__(self) -> None:
        self._approved_protocols: dict[str, str] = {}

    def authorize_protocol(self, protocol_id: str, approval_ref: str) -> None:
        self._approved_protocols[protocol_id] = approval_ref

    def check_access(self, *, protocol_id: str | None) -> tuple[bool, str]:
        if not protocol_id or protocol_id not in self._approved_protocols:
            return False, "RESEARCH_ENDPOINT_DISABLED"
        return True, "APPROVED_RESEARCH_PROTOCOL"
