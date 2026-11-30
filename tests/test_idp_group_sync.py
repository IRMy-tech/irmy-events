import pytest
from pydantic import ValidationError
from irmy_events import AuditGroupCreate, AuditUserModify, EVENT_REGISTRY, RoutingKeys


def test_idp_can_create_a_group_and_round_trip_through_registry():
    payload = dict(actorType="idp", actorContext=dict(id="provider-1", name="Company", protocol="oidc"),
                   entity="group", action="create", before=None,
                   after=dict(id="group-1", name="Operations", description="Created by the identity provider", members=[]),
                   occurredAt="2026-11-10T20:00:00Z")
    model = EVENT_REGISTRY[RoutingKeys.AUDIT_GROUP_CREATE].payload_model
    event = model.model_validate(payload)
    assert isinstance(event, AuditGroupCreate)
    assert model.model_validate_json(event.model_dump_json()) == event
    with pytest.raises(ValidationError):
        model.model_validate({**payload, "actorContext": {"reason": "wrong actor shape"}})


def test_idp_membership_change_uses_user_modify_contract():
    before = dict(id="user-1", firstName="Alice", lastName="Example", email="alice@example.com", isBlocked=False,
                  role=dict(id="role-1", name="User"), groups=[dict(id="local-1", name="Local")])
    after = {**before, "groups": [*before["groups"], dict(id="group-1", name="Operations")]}
    event = AuditUserModify.model_validate(dict(actorType="idp", actorContext=dict(id="provider-1", name="Company", protocol="oidc"),
        entity="user", action="modify", before=before, after=after, occurredAt="2026-11-10T20:00:00Z"))
    assert event.after.groups[-1].name == "Operations"
