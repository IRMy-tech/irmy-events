from ..routing_keys import RoutingKeys
from ..scheduler.events import SchedulerRequestCancel, SchedulerRequestCreateRecurring
from ..shared.actors import SystemActorContext
from .commands import MaintenanceCommandGarbageCollect

# One schedule shared by every service that owns data: each of them sends the same request
# at startup, so whichever arrives last leaves scheduler with the same job.
GARBAGE_COLLECTION_SCHEDULE_ID = "garbage-collection"


def garbage_collection_schedule_request(
    enabled: bool, schedule: str
) -> SchedulerRequestCreateRecurring | SchedulerRequestCancel:
    """The scheduler.request that sets up (``enabled``) or removes the shared
    garbage-collection job; ``schedule`` is the 5-field UTC cron from the
    ``garbageCollection`` config block."""
    if not enabled:
        return SchedulerRequestCancel(
            internalScheduleId=GARBAGE_COLLECTION_SCHEDULE_ID,
            action="cancel",
            scheduleType="recurring",
        )
    command = MaintenanceCommandGarbageCollect(
        actorType="system",
        actorContext=SystemActorContext(reason="scheduledGarbageCollection"),
    )
    return SchedulerRequestCreateRecurring(
        internalScheduleId=GARBAGE_COLLECTION_SCHEDULE_ID,
        action="create",
        description="Purge data older than the configured retention",
        scheduleType="recurring",
        executeWhen=schedule,
        sendEvent={
            "routingKey": RoutingKeys.MAINTENANCE_COMMAND_GARBAGE_COLLECT.value,
            "eventData": command.model_dump(mode="json"),
        },
    )
