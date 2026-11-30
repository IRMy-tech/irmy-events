from typing import Literal
from ..shared.actors import EventBase, SystemActorContext


class MaintenanceCommandGarbageCollect(EventBase):
    """maintenance.command.garbageCollect — published by scheduler on the shared
    garbage-collection schedule. Every service that owns data (application_management,
    incident_management, audit-log) purges its own tables using the ``garbageCollection``
    block of its own global_config.yaml; the event itself carries no settings."""

    actorType: Literal["system"]
    actorContext: SystemActorContext
