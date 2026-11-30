"""Constrained field types for payloads other services send *into* the platform
(alert.request.process, alert.command.*, incident.command.*), with the limits from
Confluence INF "User input validation" — the same limits the HTTP APIs enforce, so
alerts and incidents created through events cannot bypass them.

Strings are trimmed before they are validated (as in `irmy_common.validation`).
State snapshots the platform publishes itself are deliberately not constrained:
rows stored before these limits existed must still be publishable.
"""
from typing import Annotated, Any

from pydantic import BeforeValidator, Field, StringConstraints

# "A-Za-z0-9_- including spaces"
NAME_PATTERN = r"^[A-Za-z0-9_\- ]+$"
# "Keys: A-Za-z0-9_-"
KEY_PATTERN = r"^[A-Za-z0-9_-]+$"


def name_str(max_length: int) -> Any:
    """A name: letters, digits, `_`, `-` and spaces; trimmed; 1..max_length characters."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length,
                                            pattern=NAME_PATTERN)]


def text_str(max_length: int, *, min_length: int | None = None) -> Any:
    """Free text: any characters; trimmed; up to max_length characters (at least min_length if given)."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length,
                                            max_length=max_length)]


def key_str(max_length: int = 64) -> Any:
    """A map key: letters, digits, `_` and `-`; trimmed; 1..max_length characters."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length,
                                            pattern=KEY_PATTERN)]


# ── alert ────────────────────────────────────────────────────────────────────
ALERT_LABELS_MAX = 50
ALERT_CUSTOM_FIELDS_MAX = 50
ALERT_CUSTOM_VALUE_MAX = 256

AlertExternalId = name_str(128)
AlertSubject = text_str(256)
AlertDescription = text_str(1024)
AlertLabels = Annotated[list[text_str(64, min_length=1)], Field(max_length=ALERT_LABELS_MAX)]
AlertPriority = Annotated[int, Field(ge=1, le=5)]
AlertNoteText = text_str(1024, min_length=1)
AlertCloseReason = text_str(512, min_length=1)


def _custom_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        value = value.strip()
        if len(value) > ALERT_CUSTOM_VALUE_MAX:
            raise ValueError(f"String values must have at most {ALERT_CUSTOM_VALUE_MAX} characters")
        return value
    raise ValueError("A value must be a string, number, boolean, null or a list of those")


def _custom_value(value: Any) -> Any:
    if isinstance(value, list):
        return [_custom_scalar(item) for item in value]
    return _custom_scalar(value)


# A flat map: a value is a scalar or a list of scalars, nested objects are rejected.
AlertCustomFields = Annotated[
    dict[key_str(64), Annotated[Any, BeforeValidator(_custom_value)]],
    Field(max_length=ALERT_CUSTOM_FIELDS_MAX),
]

# ── incident ─────────────────────────────────────────────────────────────────
IncidentTitle = text_str(256, min_length=1)  # any characters (User input validation: Incident Title)
IncidentDescription = text_str(2048)
IncidentDescriptionRequired = text_str(2048, min_length=1)
IncidentRoleLabel = name_str(128)
IncidentNoteText = text_str(4096, min_length=1)
IncidentCloseReason = text_str(4096)
ActionItemSummary = text_str(256, min_length=3)
ActionItemDescription = text_str(4096)
