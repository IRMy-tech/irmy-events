from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, TypeAdapter, field_validator, model_validator
from ..shared.actors import EventBase, PluginActorContext
from ..shared.fields import (
    ActionItemDescription,
    ActionItemSummary,
    IncidentCloseReason,
    IncidentDescription,
    IncidentDescriptionRequired,
    IncidentNoteText,
    IncidentRoleLabel,
    IncidentTitle,
)

_DATETIME = TypeAdapter(datetime)


class IncidentCreateInput(BaseModel):
    applicationId: str
    environmentId: str
    title: IncidentTitle
    description: IncidentDescriptionRequired
    severity: Literal["critical", "high", "medium", "low"]
    incidentRoles: dict[IncidentRoleLabel, str] = {}
    participants: list[str] = []
    typeId: Optional[str] = None  # incident type; null = no type


class IncidentCommandCreate(EventBase):
    """incident.command.create — plugin requests creation of a new incident."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incident: IncidentCreateInput


class IncidentCommandCreateFromAlert(EventBase):
    """incident.command.createFromAlert — plugin creates an incident from an open alert.

    `alertId` is the alert chain (parent alert) id — the only alert id the
    platform publishes. The incident's application and environment are taken
    from the alert and cannot be overridden. `title` / `description` default to
    the alert's subject / description. The platform assigns the app+env (falling
    back to the service) tech and product owners as roles and adds the current
    on-call plus `initiatorUserId` (the IRMy user who triggered the action in the
    plugin) as participants."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    alertId: str
    severity: Literal["critical", "high", "medium", "low"]
    title: Optional[IncidentTitle] = None
    description: Optional[IncidentDescription] = None
    initiatorUserId: Optional[str] = None
    typeId: Optional[str] = None  # incident type; null = no type


class IncidentCommandUpdate(EventBase):
    """incident.command.update — plugin updates incident title and/or description."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    title: Optional[IncidentTitle] = None
    description: Optional[IncidentDescriptionRequired] = None


class IncidentCommandChangeSeverity(EventBase):
    """incident.command.changeSeverity — plugin changes incident severity."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    newSeverity: Literal["critical", "high", "medium", "low"]


class IncidentCommandChangeType(EventBase):
    """incident.command.changeType — plugin sets, changes or (typeId null) clears the
    incident type."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    typeId: Optional[str] = None


class IncidentCommandChangeState(EventBase):
    """incident.command.changeState — plugin transitions incident state.

    Plugins drive every manual transition a user can: acknowledged,
    investigating, confirmed, resolved, confirmed again from resolved (reopen)
    and closed. `closed` is a manual close from `investigating` only (false
    positive / duplicate) and requires `closeReason`; a resolved incident is
    closed by the platform itself when its postmortem is completed."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    newState: Literal["acknowledged", "investigating", "confirmed", "resolved", "closed"]
    closeReason: Optional[IncidentCloseReason] = None

    @model_validator(mode="after")
    def _close_reason_required(self):
        if self.newState == "closed" and not (self.closeReason and self.closeReason.strip()):
            raise ValueError("closeReason is required when newState is \"closed\"")
        return self


class IncidentCommandAssignRole(EventBase):
    """incident.command.assignRole — plugin assigns a user to an incident role."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    roleLabel: IncidentRoleLabel
    userId: str


class IncidentCommandAddParticipant(EventBase):
    """incident.command.addParticipant — plugin adds a participant to an incident."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    userId: str


class IncidentNoteInput(BaseModel):
    type: Literal["update", "note", "actionTaken"]
    content: IncidentNoteText


class IncidentCommandAddComment(EventBase):
    """incident.command.addComment — plugin adds a typed comment to the timeline."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    note: IncidentNoteInput


class ActionItemInput(BaseModel):
    summary: ActionItemSummary
    description: Optional[ActionItemDescription] = None
    assignedTo: Optional[str] = None
    dueDate: Optional[datetime] = None


class IncidentCommandAddActionItem(EventBase):
    """incident.command.addActionItem — plugin adds an action item to an incident."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    actionItem: ActionItemInput


class IncidentCommandCompleteActionItem(EventBase):
    """incident.command.completeActionItem — plugin marks an action item as done."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    actionItemId: str


class IncidentCommandUpdateActionItem(EventBase):
    """incident.command.updateActionItem — plugin edits an action item's
    summary, description, assignee, and/or due date.

    `description`/`assignedTo`/`dueDate` use tri-state semantics on the wire:
    absent or `null` = leave unchanged, `""` = clear the field, any other value
    = set it. `summary` cannot be cleared (it's required on the entity), so it
    is plain optional: absent/`null` = unchanged, any value = set it.
    The service rejects the command if every field ends up unchanged."""

    actorType: Literal["plugin"]
    actorContext: PluginActorContext
    incidentId: str
    actionItemId: str
    summary: Optional[ActionItemSummary] = None
    description: Optional[ActionItemDescription] = None
    assignedTo: Optional[str] = None
    dueDate: Optional[str] = None

    @field_validator("dueDate")
    @classmethod
    def _validate_due_date(cls, value: Optional[str]) -> Optional[str]:
        # Stays a string on the wire ("" means "clear"), but a set value must be a
        # parseable ISO-8601 datetime so the consumer never receives garbage.
        if value:
            try:
                _DATETIME.validate_python(value)
            except ValueError:
                raise ValueError(f"dueDate must be an ISO-8601 datetime or \"\" to clear, got {value!r}")
        return value
