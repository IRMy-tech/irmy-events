from typing import Any, Literal, Optional, Union
from pydantic import BaseModel, model_validator
from ..shared.actors import EventBase, PluginActorContext, SystemActorContext
from ..shared.fields import (
    AlertCloseReason,
    AlertCustomFields,
    AlertDescription,
    AlertExternalId,
    AlertLabels,
    AlertNoteText,
    AlertPriority,
    AlertSubject,
)
from .snapshots import AlertCommandInput


class NoteInput(BaseModel):
    content: AlertNoteText


class AlertRequestData(BaseModel):
    """The raw HTTP request a webhook was delivered with (``data`` of alert.request.receive)."""

    headers: dict[str, str] = {}
    queryParams: dict[str, str] = {}
    method: Literal["GET", "POST"]
    body: Optional[dict[str, Any]] = None  # POST only


class AlertRequestReceive(BaseModel):
    """alert.request.receive — published by alert_listener for every webhook delivered
    to ``/alerts/{connectionId}``; consumed by connection_management, which runs the
    connection's pipelines over ``data``. No actor envelope: the sender is an
    external, unauthenticated system."""

    connectionId: str
    data: AlertRequestData


class ParsedAlertData(BaseModel):
    """Parsed alert payload inside alert.request.process for ``open`` / ``update``.
    ``applicationId`` / ``environmentId`` are always set: they come from the assign
    node the pipeline ended in; a branch that ends in a dropping assign node is not
    published at all.

    A field the pipeline did not set is omitted (``null``): on ``update`` the alert keeps
    its value, on ``open`` it is empty. ``[]`` / ``{}`` / ``""`` clear it."""

    externalAlertId: AlertExternalId
    subject: Optional[AlertSubject] = None
    description: Optional[AlertDescription] = None
    labels: Optional[AlertLabels] = None
    priority: AlertPriority
    applicationId: str
    environmentId: str
    customFields: Optional[AlertCustomFields] = None


class AlertCommandCreate(EventBase):
    """alert.command.create — plugin requests creation of a new alert."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    alert: AlertCommandInput


class AlertCommandAcknowledge(EventBase):
    """alert.command.acknowledge — plugin acknowledges an alert."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    alertId: str


class AlertCommandClose(EventBase):
    """alert.command.close — plugin closes an alert."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    alertId: str
    closeReason: AlertCloseReason


class AlertCommandAddNote(EventBase):
    """alert.command.addNote — plugin adds a note to an alert."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    alertId: str
    note: NoteInput


class AlertCommandReassign(EventBase):
    """alert.command.reassign — fired by escalation timer (system) or plugin."""

    actorType: Literal["system", "plugin"]
    actorContext: Union[SystemActorContext, PluginActorContext]
    alertId: str
    userId: str


class AlertRequestProcess(BaseModel):
    """alert.request.process — published by connection_management when an external
    monitoring system delivers an alert through a configured connection. No actor
    envelope: the consumer (application_management) attributes the alert to the
    system itself.

    ``open`` / ``update`` carry the alert in ``parsedData``. ``close`` carries only
    ``externalAlertId``: application_management closes the open alert with that id,
    whatever its application and environment."""

    action: Literal["open", "update", "close"]
    connectionId: str
    parsedData: Optional[ParsedAlertData] = None
    externalAlertId: Optional[AlertExternalId] = None

    @model_validator(mode="after")
    def _shape_matches_action(self) -> "AlertRequestProcess":
        if self.action == "close":
            if self.externalAlertId is None or self.parsedData is not None:
                raise ValueError("close carries externalAlertId and no parsedData")
        elif self.parsedData is None or self.externalAlertId is not None:
            raise ValueError(f"{self.action} carries parsedData and no top-level externalAlertId")
        return self
