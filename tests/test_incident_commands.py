import pytest
from pydantic import ValidationError

from irmy_events import EVENT_REGISTRY, IncidentCommandChangeState, IncidentCommandCreateFromAlert, RoutingKeys

_PLUGIN = {"actorType": "plugin", "actorContext": {"id": "11111111-1111-1111-1111-111111111111", "name": "slack"}}
_INCIDENT_ID = "22222222-2222-2222-2222-222222222222"


@pytest.mark.parametrize("state", ["acknowledged", "investigating", "confirmed", "resolved"])
def test_change_state_without_close_reason(state):
    cmd = IncidentCommandChangeState(**_PLUGIN, incidentId=_INCIDENT_ID, newState=state)
    assert cmd.closeReason is None


def test_change_state_closed_requires_close_reason():
    with pytest.raises(ValidationError):
        IncidentCommandChangeState(**_PLUGIN, incidentId=_INCIDENT_ID, newState="closed")
    with pytest.raises(ValidationError):
        IncidentCommandChangeState(**_PLUGIN, incidentId=_INCIDENT_ID, newState="closed", closeReason="  ")
    cmd = IncidentCommandChangeState(**_PLUGIN, incidentId=_INCIDENT_ID, newState="closed", closeReason="duplicate")
    assert cmd.closeReason == "duplicate"


def test_change_state_rejects_unknown_state():
    with pytest.raises(ValidationError):
        IncidentCommandChangeState(**_PLUGIN, incidentId=_INCIDENT_ID, newState="open")


def test_create_from_alert_defaults():
    cmd = IncidentCommandCreateFromAlert(**_PLUGIN, alertId="33333333-3333-3333-3333-333333333333", severity="high")
    assert cmd.title is None and cmd.description is None and cmd.initiatorUserId is None
    meta = EVENT_REGISTRY[RoutingKeys.INCIDENT_COMMAND_CREATE_FROM_ALERT]
    assert meta.payload_model is IncidentCommandCreateFromAlert
    assert meta.plugin_publishable and not meta.plugin_subscribable


def test_no_postmortem_commands():
    assert not [k for k in RoutingKeys if k.value.startswith("postmortem.command.")]
