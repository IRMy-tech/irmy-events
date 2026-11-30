import pytest
from pydantic import ValidationError

from irmy_events import (
    AlertRequestProcess,
    AlertRequestReceive,
    EVENT_REGISTRY,
    OutgoingEventError,
    RoutingKeys,
    SchedulerRequestCancel,
    validate_outgoing,
)

# What connection_management actually publishes (connectionmanager Models/ProcessedAlert.cs).
_PROCESS = {
    "action": "open",
    "connectionId": "7d5c2f9e-0000-0000-0000-000000000001",
    "parsedData": {
        "externalAlertId": "prom-1", "subject": "CPU", "description": None, "labels": ["cpu"],
        "priority": 2, "applicationId": "a-1", "environmentId": "e-1", "customFields": {},
    },
}
_RECEIVE = {
    "connectionId": "7d5c2f9e-0000-0000-0000-000000000001",
    "data": {"headers": {"content-type": "application/json"}, "queryParams": {"a": "1"},
             "method": "POST", "body": {"status": "firing"}},
}


# --------------------------------------------------------------------------- alert.request.*


def test_alert_request_process_has_no_actor_envelope():
    event = AlertRequestProcess.model_validate(_PROCESS)
    assert event.parsedData.applicationId == "a-1"
    assert "actorType" not in event.model_dump()


@pytest.mark.parametrize("missing", ["applicationId", "environmentId", "externalAlertId", "priority"])
def test_alert_request_process_requires(missing):
    body = {**_PROCESS, "parsedData": {k: v for k, v in _PROCESS["parsedData"].items() if k != missing}}
    with pytest.raises(ValidationError):
        AlertRequestProcess.model_validate(body)


def test_alert_request_receive():
    event = AlertRequestReceive.model_validate(_RECEIVE)
    assert event.data.body == {"status": "firing"}
    get = AlertRequestReceive.model_validate({"connectionId": "c", "data": {"method": "GET"}})
    assert get.data.body is None and get.data.headers == {}
    with pytest.raises(ValidationError):
        AlertRequestReceive.model_validate({"connectionId": "c", "data": {"method": "PUT"}})
    with pytest.raises(ValidationError):  # the deprecated PascalCase shape
        AlertRequestReceive.model_validate({"ConnectionId": "c", "Data": {"Method": "GET"}})


def test_alert_request_receive_is_registered():
    meta = EVENT_REGISTRY[RoutingKeys.ALERT_REQUEST_RECEIVE]
    assert meta.payload_model is AlertRequestReceive
    assert not meta.plugin_subscribable and not meta.plugin_publishable


# --------------------------------------------------------------------------- validate_outgoing


def test_validate_outgoing_returns_json_body():
    event = AlertRequestReceive.model_validate(_RECEIVE)
    assert validate_outgoing(RoutingKeys.ALERT_REQUEST_RECEIVE, event) == event.model_dump(mode="json")
    assert validate_outgoing("alert.request.receive", event)["connectionId"] == _RECEIVE["connectionId"]


def test_validate_outgoing_rejects_unknown_key():
    with pytest.raises(OutgoingEventError, match="Unknown routing key"):
        validate_outgoing("alert.request.nope", AlertRequestReceive.model_validate(_RECEIVE))


def test_validate_outgoing_rejects_model_of_another_key():
    with pytest.raises(OutgoingEventError, match="expected AlertRequestProcess"):
        validate_outgoing(RoutingKeys.ALERT_REQUEST_PROCESS, AlertRequestReceive.model_validate(_RECEIVE))


def test_validate_outgoing_rejects_body_that_does_not_round_trip():
    broken = AlertRequestReceive.model_construct(connectionId=None, data=None)  # bypasses validation
    with pytest.raises(OutgoingEventError, match="does not validate"):
        validate_outgoing(RoutingKeys.ALERT_REQUEST_RECEIVE, broken)


def test_validate_outgoing_key_without_single_model_only_checks_registration():
    assert EVENT_REGISTRY[RoutingKeys.SCHEDULER_REQUEST].payload_model is None
    event = SchedulerRequestCancel(internalScheduleId="job-1", action="cancel", scheduleType="oneShot")
    assert validate_outgoing(RoutingKeys.SCHEDULER_REQUEST, event)["internalScheduleId"] == "job-1"


_CLOSE = {"action": "close", "connectionId": "7d5c2f9e-0000-0000-0000-000000000001", "externalAlertId": "prom-1"}


def test_alert_request_process_close_carries_only_the_external_id():
    event = AlertRequestProcess.model_validate(_CLOSE)
    assert (event.externalAlertId, event.parsedData) == ("prom-1", None)
    assert validate_outgoing(RoutingKeys.ALERT_REQUEST_PROCESS, event)["externalAlertId"] == "prom-1"


@pytest.mark.parametrize("body", [
    {**_CLOSE, "externalAlertId": None},                                   # close without the id
    {**_CLOSE, "parsedData": _PROCESS["parsedData"]},                      # close with parsedData
    {**_PROCESS, "parsedData": None},                                      # open without parsedData
    {**_PROCESS, "externalAlertId": "prom-1"},                             # open with a top-level id
    {**_CLOSE, "externalAlertId": "bad/id"},                               # limits still apply
])
def test_alert_request_process_shape_follows_the_action(body):
    with pytest.raises(ValidationError):
        AlertRequestProcess.model_validate(body)
