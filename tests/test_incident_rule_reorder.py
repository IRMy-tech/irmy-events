"""audit.incidentRule.reorder and the rule's order in its audit snapshot."""
import pytest
from pydantic import ValidationError
from irmy_events import (
    AuditIncidentRuleCreate,
    AuditIncidentRuleReorder,
    EVENT_REGISTRY,
    RoutingKeys,
    validate_outgoing,
)

_USER = {"actorType": "user",
         "actorContext": {"id": "u-1", "firstName": "Ann", "lastName": "Lee", "email": "ann@example.com",
                          "role": {"id": "r-1", "name": "Owner", "permissions": ["Can Login"], "permissionsBitMask": 1}}}
_RULE = {"id": "rule-1", "name": "P1 alerts", "condition": None, "incidentSeverity": "high", "enabled": True,
         "roleAssignments": [], "createdAt": "2026-11-09T08:00:00Z"}


def test_incident_rule_reorder_round_trips_with_and_without_scope():
    base = {**_USER, "entity": "incidentRule", "action": "reorder", "occurredAt": "2026-11-09T09:00:00Z",
            "before": [{"id": "r-a", "name": "a"}, {"id": "r-b", "name": "b"}],
            "after": [{"id": "r-b", "name": "b"}, {"id": "r-a", "name": "a"}]}
    body = validate_outgoing(RoutingKeys.AUDIT_INCIDENT_RULE_REORDER, AuditIncidentRuleReorder.model_validate(base))
    assert [r["id"] for r in body["after"]] == ["r-b", "r-a"]
    scoped = {**base, "environment": {"id": "e-1", "name": "production", "description": ""}}
    validate_outgoing(RoutingKeys.AUDIT_INCIDENT_RULE_REORDER, AuditIncidentRuleReorder.model_validate(scoped))


def test_reorder_is_subscribable_not_publishable():
    meta = EVENT_REGISTRY[RoutingKeys.AUDIT_INCIDENT_RULE_REORDER]
    assert meta.routing_key == "audit.incidentRule.reorder"
    assert meta.plugin_subscribable and not meta.plugin_publishable


def test_rule_snapshot_carries_its_order():
    event = {**_USER, "entity": "incidentRule", "action": "create", "occurredAt": "2026-11-09T09:00:00Z",
             "before": None}
    with_order = AuditIncidentRuleCreate.model_validate({**event, "after": {**_RULE, "order": 2}})
    assert with_order.after.order == 2
    with pytest.raises(ValidationError):  # the order is required
        AuditIncidentRuleCreate.model_validate({**event, "after": _RULE})
