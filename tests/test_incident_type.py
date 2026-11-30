"""Incident number and type: snapshot fields, incident.command.changeType and the
three incident.type.* events."""
import pytest
from pydantic import ValidationError

from irmy_events import (
    EVENT_REGISTRY, IncidentCommandChangeType, IncidentCommandCreate, IncidentSnapshot,
    IncidentTypeAssigned, IncidentTypeChanged, IncidentTypeCleared, RoutingKeys,
)
from irmy_events.audit.snapshots import AuditIncidentRuleSnapshot

_PLUGIN = {"actorType": "plugin", "actorContext": {"id": "11111111-1111-1111-1111-111111111111", "name": "slack"}}
_SECURITY = {"id": "00000000-0000-4000-a000-000000000003", "name": "Security"}
_OUTAGE = {"id": "00000000-0000-4000-a000-000000000001", "name": "Outage"}
_INCIDENT = {
    "id": "22222222-2222-2222-2222-222222222222", "title": "t", "description": "d", "severity": "high",
    "state": "open", "incidentRoles": {}, "participants": [], "createdAt": "2026-10-22T10:00:00Z",
}
_SNAPSHOTS = {
    "application": {"id": "a", "name": "app", "tags": {}},
    "service": {"id": "s", "name": "svc", "tags": {}},
    "environment": {"id": "e", "name": "prod"},
}


def test_snapshot_without_number_and_type_still_validates():
    snap = IncidentSnapshot(**_INCIDENT)
    assert snap.number is None and snap.type is None


def test_snapshot_carries_number_and_type():
    snap = IncidentSnapshot(**_INCIDENT, number=42, type=_SECURITY)
    assert snap.number == 42 and snap.type.name == "Security"


def test_change_type_command_clears_with_null():
    cmd = IncidentCommandChangeType(**_PLUGIN, incidentId=_INCIDENT["id"])
    assert cmd.typeId is None
    meta = EVENT_REGISTRY[RoutingKeys.INCIDENT_COMMAND_CHANGE_TYPE]
    assert meta.payload_model is IncidentCommandChangeType
    assert meta.plugin_publishable and not meta.plugin_subscribable


def test_create_command_type_is_optional():
    base = {"applicationId": "a", "environmentId": "e", "title": "t", "description": "d", "severity": "low"}
    assert IncidentCommandCreate(**_PLUGIN, incident=base).incident.typeId is None
    assert IncidentCommandCreate(**_PLUGIN, incident={**base, "typeId": _SECURITY["id"]}).incident.typeId == _SECURITY["id"]


@pytest.mark.parametrize("key,model", [
    (RoutingKeys.INCIDENT_TYPE_ASSIGNED, IncidentTypeAssigned),
    (RoutingKeys.INCIDENT_TYPE_CHANGED, IncidentTypeChanged),
    (RoutingKeys.INCIDENT_TYPE_CLEARED, IncidentTypeCleared),
])
def test_type_events_are_subscribable(key, model):
    meta = EVENT_REGISTRY[key]
    assert meta.payload_model is model and meta.plugin_subscribable and not meta.plugin_publishable
    assert key.value.startswith("incident.type.")


def test_type_event_shapes():
    common = {"actorType": "user", "actorContext": {"id": "u", "firstName": "A", "lastName": "B", "email": "a@b.c",
                                                    "role": {"id": "r", "name": "Owner", "permissions": [],
                                                             "permissionsBitMask": 255}},
              "incident": _INCIDENT, "typeChangedAt": "2026-10-22T10:00:00Z", **_SNAPSHOTS}
    assert IncidentTypeAssigned(**common, newType=_SECURITY).newType.name == "Security"
    assert IncidentTypeChanged(**common, previousType=_OUTAGE, newType=_SECURITY).previousType.name == "Outage"
    assert IncidentTypeCleared(**common, previousType=_SECURITY).previousType.name == "Security"
    with pytest.raises(ValidationError):
        IncidentTypeChanged(**common, newType=_SECURITY)        # previousType required
    with pytest.raises(ValidationError):
        IncidentTypeAssigned(**common)                          # newType required


def test_incident_rule_audit_snapshot_has_optional_type():
    base = {"id": "r", "name": "n", "condition": None, "incidentSeverity": "high", "enabled": True,
            "roleAssignments": [], "createdAt": "2026-10-22T10:00:00Z", "order": 0}
    assert AuditIncidentRuleSnapshot(**base).incidentType is None
    assert AuditIncidentRuleSnapshot(**base, incidentType=_SECURITY).incidentType.id == _SECURITY["id"]
