"""alert.deleted, incident.deleted and audit.silenceRule.reorder."""
import pytest
from pydantic import ValidationError

from irmy_events import (
    AlertDeleted,
    AuditSilenceRuleReorder,
    EVENT_REGISTRY,
    IncidentDeleted,
    RoutingKeys,
    validate_outgoing,
)

_SA = {"actorType": "serviceAccount",
       "actorContext": {"id": "sa-1", "name": "terraform",
                        "role": {"id": "r-1", "name": "Owner", "permissions": ["Can Login"], "permissionsBitMask": 1}}}
_SCOPE = {"application": {"id": "a-1", "name": "api", "tags": {}},
          "service": {"id": "s-1", "name": "payments", "tags": {}},
          "environment": {"id": "e-1", "name": "production"}}


def test_alert_deleted_round_trips():
    event = AlertDeleted.model_validate({**_SA, **_SCOPE, "alert": {
        "id": "al-1", "externalAlertId": "prom-1", "subject": "CPU", "description": None, "labels": ["cpu"],
        "priority": 2, "customFields": {}, "createdAt": "2026-10-25T08:00:00Z",
        "state": "acknowledged", "deletedAt": "2026-10-25T09:00:00Z"}})
    body = validate_outgoing(RoutingKeys.ALERT_DELETED, event)
    assert body["alert"]["state"] == "acknowledged"


def test_incident_deleted_round_trips():
    event = IncidentDeleted.model_validate({**_SA, **_SCOPE, "deletedAt": "2026-10-25T09:00:00Z", "incident": {
        "id": "i-1", "title": "Checkout down", "description": "5xx", "severity": "high", "state": "resolved",
        "incidentRoles": {}, "participants": [], "createdAt": "2026-10-25T08:00:00Z", "number": 42}})
    assert validate_outgoing(RoutingKeys.INCIDENT_DELETED, event)["incident"]["number"] == 42


def test_silence_rule_reorder_round_trips_with_and_without_scope():
    base = {**_SA, "entity": "silenceRule", "action": "reorder", "occurredAt": "2026-10-25T09:00:00Z",
            "before": [{"id": "r-a", "name": "a"}, {"id": "r-b", "name": "b"}],
            "after": [{"id": "r-b", "name": "b"}, {"id": "r-a", "name": "a"}]}
    validate_outgoing(RoutingKeys.AUDIT_SILENCE_RULE_REORDER, AuditSilenceRuleReorder.model_validate(base))
    scoped = {**base, "service": {"id": "s-1", "name": "payments", "description": "", "tags": {}}}
    validate_outgoing(RoutingKeys.AUDIT_SILENCE_RULE_REORDER, AuditSilenceRuleReorder.model_validate(scoped))


@pytest.mark.parametrize("actor_type", ["plugin", "system", "rule"])
def test_deletions_are_made_by_users_and_service_accounts_only(actor_type):
    with pytest.raises(ValidationError):
        IncidentDeleted.model_validate({"actorType": actor_type, "actorContext": {"id": "p", "name": "x", "reason": "x"},
                                        **_SCOPE, "deletedAt": "2026-10-25T09:00:00Z", "incident": {}})


@pytest.mark.parametrize("key", [RoutingKeys.ALERT_DELETED, RoutingKeys.INCIDENT_DELETED,
                                 RoutingKeys.AUDIT_SILENCE_RULE_REORDER])
def test_new_keys_are_subscribable_not_publishable(key):
    meta = EVENT_REGISTRY[key]
    assert meta.plugin_subscribable and not meta.plugin_publishable
