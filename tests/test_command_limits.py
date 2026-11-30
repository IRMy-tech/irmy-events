"""Incoming alert / incident payloads carry the limits of Confluence INF "User input validation"."""
import pytest
from pydantic import ValidationError

from irmy_events import (
    AlertCommandAddNote,
    AlertCommandClose,
    AlertCommandCreate,
    AlertRequestProcess,
    IncidentCommandAddActionItem,
    IncidentCommandAddComment,
    IncidentCommandAssignRole,
    IncidentCommandCreate,
    IncidentCommandUpdate,
)

_PLUGIN = {"actorType": "plugin", "actorContext": {"id": "11111111-1111-1111-1111-111111111111", "name": "slack"}}
_ID = "22222222-2222-2222-2222-222222222222"


def _parsed(**overrides):
    data = {"externalAlertId": "checkout-5xx eu_west-1", "priority": 3, "applicationId": _ID,
            "environmentId": _ID}
    data.update(overrides)
    return {"action": "open", "connectionId": _ID, "parsedData": data}


def _alert(**overrides):
    return AlertCommandCreate(**_PLUGIN, alert=_parsed(**overrides)["parsedData"])


@pytest.mark.parametrize("build", [lambda **o: AlertRequestProcess(**_parsed(**o)), _alert])
def test_valid_alert_at_the_limits(build):
    event = build(subject=" s " * 1, description="d" * 1024, labels=["l" * 64] * 50,
                  customFields={f"k{i}": "v" * 256 for i in range(49)} | {"hosts": ["a", 1, True, None]})
    alert = event.parsedData if isinstance(event, AlertRequestProcess) else event.alert
    assert alert.subject == "s"
    assert len(alert.labels) == 50 and len(alert.customFields) == 50


@pytest.mark.parametrize("build", [lambda **o: AlertRequestProcess(**_parsed(**o)), _alert])
@pytest.mark.parametrize("overrides", [
    {"externalAlertId": "host:8080/api"},
    {"externalAlertId": "x" * 129},
    {"externalAlertId": "  "},
    {"subject": "s" * 257},
    {"description": "d" * 1025},
    {"labels": ["l"] * 51},
    {"labels": ["l" * 65]},
    {"labels": [" "]},
    {"priority": 0},
    {"priority": 6},
    {"customFields": {f"k{i}": 1 for i in range(51)}},
    {"customFields": {"bad key": 1}},
    {"customFields": {"k": "v" * 257}},
    {"customFields": {"k": {"nested": 1}}},
    {"customFields": {"k": [[1]]}},
])
def test_alert_over_the_limits_is_rejected(build, overrides):
    with pytest.raises(ValidationError):
        build(**overrides)


def test_alert_note_and_close_reason_limits():
    AlertCommandAddNote(**_PLUGIN, alertId=_ID, note={"content": "n" * 1024})
    AlertCommandClose(**_PLUGIN, alertId=_ID, closeReason="r" * 512)
    with pytest.raises(ValidationError):
        AlertCommandAddNote(**_PLUGIN, alertId=_ID, note={"content": "n" * 1025})
    with pytest.raises(ValidationError):
        AlertCommandAddNote(**_PLUGIN, alertId=_ID, note={"content": " "})
    with pytest.raises(ValidationError):
        AlertCommandClose(**_PLUGIN, alertId=_ID, closeReason="r" * 513)


def _incident(**overrides):
    data = {"applicationId": _ID, "environmentId": _ID, "title": "Checkout down", "description": "5xx",
            "severity": "high"}
    data.update(overrides)
    return IncidentCommandCreate(**_PLUGIN, incident=data)


@pytest.mark.parametrize("overrides", [
    {"title": " "},
    {"title": "t" * 257},
    {"description": " "},
    {"description": "d" * 2049},
    {"incidentRoles": {"Tech/Owner": _ID}},
])
def test_incident_create_over_the_limits_is_rejected(overrides):
    with pytest.raises(ValidationError):
        _incident(**overrides)


def test_other_incident_command_limits():
    _incident(title="t" * 256, description="d" * 2048, incidentRoles={"Tech Owner": _ID})
    IncidentCommandUpdate(**_PLUGIN, incidentId=_ID, title="New title")
    # The incident title takes any characters.
    assert _incident(title=" Checkout: down! — 5xx > 95% ").incident.title == "Checkout: down! — 5xx > 95%"
    IncidentCommandUpdate(**_PLUGIN, incidentId=_ID, title="Помилка оплати / EU")
    IncidentCommandAssignRole(**_PLUGIN, incidentId=_ID, roleLabel="Tech Owner", userId=_ID)
    with pytest.raises(ValidationError):
        IncidentCommandUpdate(**_PLUGIN, incidentId=_ID, description=" ")
    with pytest.raises(ValidationError):
        IncidentCommandAssignRole(**_PLUGIN, incidentId=_ID, roleLabel="r" * 129, userId=_ID)
    with pytest.raises(ValidationError):
        IncidentCommandAddComment(**_PLUGIN, incidentId=_ID, note={"type": "note", "content": "c" * 4097})
    with pytest.raises(ValidationError):
        IncidentCommandAddActionItem(**_PLUGIN, incidentId=_ID, actionItem={"summary": "ab"})
