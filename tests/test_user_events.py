"""user.password.setupRequested and audit.organization.ownerChange."""
import pytest
from pydantic import ValidationError

from irmy_events import (
    EVENT_REGISTRY,
    AuditOrganizationOwnerChange,
    RoutingKeys,
    UserPasswordSetupRequested,
)
from irmy_events.registry import EventCategory

_ROLE = {"id": "r", "name": "Owner", "permissions": [], "permissionsBitMask": 1}
_USER_CTX = {"id": "u", "firstName": "A", "lastName": "B", "email": "a@b.c", "role": _ROLE}
_ANN = {"id": "1", "firstName": "Ann", "lastName": "Ingris", "email": "ai@vi.ai"}
_BOB = {"id": "2", "firstName": "Bob", "lastName": "Ross", "email": "br@vi.ai"}


def _setup(**overrides):
    data = {"actorType": "user", "actorContext": _USER_CTX, "user": _ANN, "setupUrl": "encrypted",
            "occurredAt": "2026-10-27T00:00:00Z"}
    data.update(overrides)
    return data


def test_setup_requested_validates_and_is_plugin_facing():
    event = UserPasswordSetupRequested.model_validate(_setup())
    assert event.user.email == "ai@vi.ai" and event.setupUrl == "encrypted"
    meta = EVENT_REGISTRY[RoutingKeys.USER_PASSWORD_SETUP_REQUESTED]
    assert RoutingKeys.USER_PASSWORD_SETUP_REQUESTED == "user.password.setupRequested"
    assert meta.payload_model is UserPasswordSetupRequested
    assert meta.category is EventCategory.USER_MANAGEMENT
    assert meta.plugin_subscribable and not meta.plugin_publishable


@pytest.mark.parametrize("bad", [{"actorType": "system"}, {"setupUrl": None}, {"user": None}])
def test_setup_requested_refuses_bad_payloads(bad):
    with pytest.raises(ValidationError):
        UserPasswordSetupRequested.model_validate(_setup(**bad))


def test_owner_change_validates():
    event = AuditOrganizationOwnerChange.model_validate({
        "actorType": "user", "actorContext": _USER_CTX, "entity": "organization", "action": "ownerChange",
        "before": {"id": "org", "owner": _ANN}, "after": {"id": "org", "owner": _BOB}, "occurredAt": "2026-10-27T00:00:00Z",
    })
    assert event.before.owner.id == "1" and event.after.owner.id == "2"
    meta = EVENT_REGISTRY[RoutingKeys.AUDIT_ORGANIZATION_OWNER_CHANGE]
    assert RoutingKeys.AUDIT_ORGANIZATION_OWNER_CHANGE == "audit.organization.ownerChange"
    assert meta.payload_model is AuditOrganizationOwnerChange and meta.category is EventCategory.AUDIT


def test_owner_change_needs_both_owners():
    with pytest.raises(ValidationError):
        AuditOrganizationOwnerChange.model_validate({
            "actorType": "user", "actorContext": _USER_CTX, "entity": "organization", "action": "ownerChange",
            "before": None, "after": {"id": "org", "owner": _BOB}, "occurredAt": "2026-10-27T00:00:00Z",
        })
