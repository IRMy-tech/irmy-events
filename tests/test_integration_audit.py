"""The package/runtime split is a breaking event contract, without legacy keys."""

import pytest
from irmy_events import (
    EVENT_REGISTRY,
    RoutingKeys,
    AuditIntegrationCreate,
    AuditIntegrationModify,
    AuditIntegrationDelete,
    AuditIntegrationEnable,
    AuditIntegrationDisable,
    AuditIntegrationConfigModify,
    AuditIntegrationRuleCreate,
    AuditIntegrationRuleModify,
    AuditIntegrationRuleDelete,
    AuditPluginDefaultRulesModify,
)


@pytest.mark.parametrize(
    "key,model",
    [
        ("audit.integration.create", AuditIntegrationCreate),
        ("audit.integration.modify", AuditIntegrationModify),
        ("audit.integration.delete", AuditIntegrationDelete),
        ("audit.integration.enable", AuditIntegrationEnable),
        ("audit.integration.disable", AuditIntegrationDisable),
        ("audit.integration.configModify", AuditIntegrationConfigModify),
        ("audit.integrationRule.create", AuditIntegrationRuleCreate),
        ("audit.integrationRule.modify", AuditIntegrationRuleModify),
        ("audit.integrationRule.delete", AuditIntegrationRuleDelete),
        ("audit.plugin.defaultRulesModify", AuditPluginDefaultRulesModify),
    ],
)
def test_canonical_integration_audit_keys_have_their_typed_payloads(key, model):
    routing_key = RoutingKeys(key)
    assert EVENT_REGISTRY[routing_key].payload_model is model
    assert EVENT_REGISTRY[routing_key].plugin_subscribable
    assert not EVENT_REGISTRY[routing_key].plugin_publishable


@pytest.mark.parametrize(
    "key",
    [
        "audit.plugin.enable",
        "audit.plugin.disable",
        "audit.pluginConfig.modify",
        "audit.pluginRule.create",
        "audit.pluginRule.modify",
        "audit.pluginRule.delete",
        "audit.integrationConfig.modify",
        "audit.pluginDefaultRules.modify",
    ],
)
def test_removed_or_rejected_spellings_have_no_aliases(key):
    with pytest.raises(ValueError):
        RoutingKeys(key)


def test_package_audits_have_no_runtime_state_and_integration_audits_have_provenance():
    from irmy_events import AuditPluginSnapshot, AuditIntegrationSnapshot

    assert "enabled" not in AuditPluginSnapshot.model_fields
    integration = AuditIntegrationSnapshot(
        id="integration-1",
        name="Primary mail",
        enabled=True,
        plugin={"id": "package-1", "name": "email"},
        settings={},
    )
    assert integration.id != integration.plugin.id
    assert integration.name == "Primary mail"


def test_integration_description_survives_audit_serialization_and_clear():
    from irmy_events import AuditIntegrationSnapshot

    before = AuditIntegrationSnapshot(
        id="integration-1", name="Support SMTP", enabled=True,
        description="Support team notifications", plugin={"id": "package-1", "name": "email"},
        settings={},
    )
    assert AuditIntegrationSnapshot.model_validate_json(before.model_dump_json()).description == before.description
    after = before.model_copy(update={"description": None})
    assert after.model_dump(mode="json")["description"] is None


def test_integration_settings_survive_audit_serialization():
    from irmy_events import AuditIntegrationModify, AuditIntegrationSnapshot

    before = AuditIntegrationSnapshot(id="integration-1", name="Support SMTP", enabled=True,
                                      plugin={"id": "package-1", "name": "email"},
                                      settings={"logLevel": "WARNING", "memoryLimitMb": 256})
    after = before.model_copy(update={"settings": {"logLevel": "WARNING", "memoryLimitMb": 512}})
    event = AuditIntegrationModify.model_validate({
        "actorType": "serviceAccount",
        "actorContext": {"id": "sa-1", "name": "agent", "role": {"id": "r-1", "name": "Agent", "permissions": ["MANAGE_PLUGINS"], "permissionsBitMask": 64}},
        "entity": "integration", "action": "modify", "occurredAt": "2026-11-18T12:00:00Z",
        "before": before.model_dump(mode="json"), "after": after.model_dump(mode="json"),
    })
    dumped = event.model_dump(mode="json")
    assert dumped["before"]["settings"]["memoryLimitMb"] == 256
    assert dumped["after"]["settings"]["memoryLimitMb"] == 512
