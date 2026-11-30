from irmy_events.alert.commands import AlertRequestProcess, ParsedAlertData


def _parsed(**extra):
    return {"externalAlertId": "prom-1", "priority": 2, "applicationId": "a", "environmentId": "e", **extra}


def test_unset_labels_and_custom_fields_are_none():
    data = ParsedAlertData.model_validate(_parsed())
    assert data.labels is None
    assert data.customFields is None


def test_empty_labels_and_custom_fields_stay_empty():
    data = ParsedAlertData.model_validate(_parsed(labels=[], customFields={}))
    assert data.labels == []
    assert data.customFields == {}


def test_update_carries_only_what_was_sent():
    event = AlertRequestProcess.model_validate(
        {"action": "update", "connectionId": "c", "parsedData": _parsed(labels=["cpu"])})
    assert event.parsedData.labels == ["cpu"]
    assert event.parsedData.customFields is None
