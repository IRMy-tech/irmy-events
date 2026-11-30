import pytest
from pydantic import ValidationError

from irmy_events import EVENT_REGISTRY, MaintenanceCommandGarbageCollect, RoutingKeys


def test_garbage_collect_is_internal():
    meta = EVENT_REGISTRY[RoutingKeys.MAINTENANCE_COMMAND_GARBAGE_COLLECT]
    assert meta.payload_model is MaintenanceCommandGarbageCollect
    assert meta.plugin_subscribable is False
    assert meta.plugin_publishable is False


def test_garbage_collect_accepts_the_system_actor():
    event = MaintenanceCommandGarbageCollect.model_validate(
        {"actorType": "system", "actorContext": {"reason": "scheduledGarbageCollection"}}
    )
    assert event.actorContext.reason == "scheduledGarbageCollection"


def test_garbage_collect_rejects_other_actors():
    with pytest.raises(ValidationError):
        MaintenanceCommandGarbageCollect.model_validate(
            {"actorType": "user", "actorContext": {"id": "u", "name": "n"}}
        )


def test_schedule_request_creates_the_shared_recurring_job():
    from irmy_events.maintenance import GARBAGE_COLLECTION_SCHEDULE_ID, garbage_collection_schedule_request

    request = garbage_collection_schedule_request(True, "0 3 * * *")
    body = request.model_dump(mode="json")
    assert body["internalScheduleId"] == GARBAGE_COLLECTION_SCHEDULE_ID
    assert body["action"] == "create"
    assert body["scheduleType"] == "recurring"
    assert body["executeWhen"] == "0 3 * * *"
    assert body["sendEvent"]["routingKey"] == "maintenance.command.garbageCollect"
    MaintenanceCommandGarbageCollect.model_validate(body["sendEvent"]["eventData"])


def test_schedule_request_cancels_when_disabled():
    from irmy_events.maintenance import garbage_collection_schedule_request

    body = garbage_collection_schedule_request(False, "0 3 * * *").model_dump(mode="json")
    assert body == {"internalScheduleId": "garbage-collection", "action": "cancel", "scheduleType": "recurring"}
