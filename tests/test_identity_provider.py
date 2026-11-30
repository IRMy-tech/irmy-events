import pytest
from pydantic import ValidationError
from irmy_events import (
    AuditIdentityProviderCreate, AuditIdentityProviderModify,
    AuditIdentityProviderSnapshot, EVENT_REGISTRY, RoutingKeys,
)


def snapshot():
    return dict(providerId="provider-1", displayName="Company SSO", issuerUrl="https://id.example.com",
                clientId="irmy", hasClientSecret=True, scopes="openid email profile", enabled=True,
                autoCreateUsers=True, allowedEmailDomains=["example.com"])


@pytest.mark.parametrize("key,model,action", [
    (RoutingKeys.AUDIT_IDENTITY_PROVIDER_CREATE, AuditIdentityProviderCreate, "create"),
    (RoutingKeys.AUDIT_IDENTITY_PROVIDER_MODIFY, AuditIdentityProviderModify, "modify"),
])
def test_identity_provider_registry_and_payload(key, model, action):
    event = model.model_validate(dict(actorType="system", actorContext={"reason": "test"},
        entity="identityProvider", action=action, before=None if action == "create" else snapshot(),
        after=snapshot(), occurredAt="2026-11-10T20:00:00Z"))
    assert EVENT_REGISTRY[key].payload_model is model
    assert model.model_validate_json(event.model_dump_json()) == event


@pytest.mark.parametrize("field", ["clientSecret", "encryptedClientSecret"])
def test_credentials_are_refused_in_snapshots(field):
    with pytest.raises(ValidationError):
        AuditIdentityProviderSnapshot.model_validate({**snapshot(), field: "must-not-leak"})


def test_group_sync_settings_are_backward_compatible_and_validated():
    assert AuditIdentityProviderSnapshot.model_validate(snapshot()).groupsClaimName == "groups"
    settings = AuditIdentityProviderSnapshot.model_validate({**snapshot(), "groupsClaimName": "teams", "autoCreateGroups": True, "ssoSessionLifetimeHours": 8})
    assert settings.autoCreateGroups and settings.ssoSessionLifetimeHours == 8
    with pytest.raises(ValidationError):
        AuditIdentityProviderSnapshot.model_validate({**snapshot(), "ssoSessionLifetimeHours": 0})
