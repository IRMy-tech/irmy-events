from irmy_events import AuditIntegrationRuleDelete, AuditIntegrationRuleSnapshot

_RULE = {"id": "r-1", "owner": "user", "eventDomain": "incident", "events": ["--all--"],
         "condition": None, "reactionBlocks": []}


def test_owner_user_and_entity_scope_are_optional():
    rule = AuditIntegrationRuleSnapshot.model_validate(_RULE)  # pre-1.1.0 producers
    assert rule.ownerUser is None and rule.entityScope is None


def test_system_delete_of_a_personal_rule_with_deleted_scope_target():
    event = AuditIntegrationRuleDelete.model_validate({
        "actorType": "system", "actorContext": {"reason": "applicationDeleted"},
        "entity": "integrationRule", "action": "delete", "occurredAt": "2026-10-02T10:00:00Z",
        "before": {**_RULE,
                   "ownerUser": {"id": "u-1", "firstName": "Olena", "lastName": "Koval", "email": "o@example.com"},
                   "entityScope": {"application": {"id": "a-1", "name": "billing-api"}}},
        "after": None,
    })
    assert event.before.ownerUser.id == "u-1"
    assert event.before.entityScope.application.name == "billing-api"
    assert event.before.entityScope.service is None
