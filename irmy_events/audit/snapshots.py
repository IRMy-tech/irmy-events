from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel
from ..shared.refs import UserRef, NamedRef
from ..incident.snapshots import IncidentTypeRef
from ..conditions import Condition


# ---------------------------------------------------------------------------
# Shared person / group refs used only in audit snapshots
# ---------------------------------------------------------------------------


class AuditOwnerRef(BaseModel):
    """techOwner / productOwner reference inside AuditApplicationSnapshot
    and AuditServiceSnapshot."""

    id: str
    firstName: str
    lastName: str
    email: str


# ---------------------------------------------------------------------------
# user_management snapshots
# ---------------------------------------------------------------------------


class AuditUserSnapshot(BaseModel):
    id: str
    firstName: str
    lastName: str
    email: str
    isBlocked: bool
    role: NamedRef
    groups: list[NamedRef]


class AuditServiceAccountSnapshot(BaseModel):
    id: str
    name: str
    role: NamedRef
    expirationDate: Optional[datetime] = None


class AuditRoleSnapshot(BaseModel):
    id: str
    name: str
    description: str
    permissions: list[str]
    permissionsBitMask: int


class AuditGroupSnapshot(BaseModel):
    id: str
    name: str
    description: str
    members: list[UserRef]


# ---------------------------------------------------------------------------
# application_management snapshots
# ---------------------------------------------------------------------------


class AuditApplicationSnapshot(BaseModel):
    """Full application snapshot used in audit events.
    Different from the lightweight ApplicationSnapshot used in operational events."""

    id: str
    name: str
    description: str
    tags: dict[str, str]
    techOwner: Optional[AuditOwnerRef] = None
    productOwner: Optional[AuditOwnerRef] = None


class AuditServiceSnapshot(BaseModel):
    """Full service snapshot used in audit events.
    Different from the lightweight ServiceSnapshot used in operational events."""

    id: str
    name: str
    description: str
    tags: dict[str, str]
    techOwner: Optional[AuditOwnerRef] = None
    productOwner: Optional[AuditOwnerRef] = None


class AuditEnvironmentSnapshot(BaseModel):
    id: str
    name: str
    description: str


class AuditEscalationStepSnapshot(BaseModel):
    """One escalation step. `delaySeconds` is relative to alert creation time."""
    delaySeconds: int
    user: UserRef


class AuditOnCallParticipant(BaseModel):
    order: int
    shiftDurationSeconds: int
    user: Optional[UserRef] = None
    group: Optional[NamedRef] = None


class AuditOnCallRotationSnapshot(BaseModel):
    id: str
    participants: list[AuditOnCallParticipant]
    startedAt: datetime


class AuditOnCallRotationOverrideSnapshot(BaseModel):
    id: str
    parentRotation: AuditOnCallRotationSnapshot
    user: Optional[UserRef] = None
    group: Optional[NamedRef] = None
    startedAt: datetime
    endedAt: datetime


class AuditSilenceRuleSnapshot(BaseModel):
    id: str
    name: str
    action: Literal["skipNotification", "drop"]
    condition: Condition
    enabled: bool
    order: int


class AuditServiceAclEntry(BaseModel):
    user: Optional[UserRef] = None
    group: Optional[NamedRef] = None
    aclLevel: Literal["Participant", "Manager"]


class AuditServiceAclSnapshot(BaseModel):
    entries: list[AuditServiceAclEntry]


# ---------------------------------------------------------------------------
# incident_management snapshots
# ---------------------------------------------------------------------------


class AuditIncidentRoleAssignment(BaseModel):
    roleLabel: str
    assigneeType: Literal["productOwner", "techOwner", "user", "none"]
    user: Optional[UserRef] = None


class AuditIncidentRuleSnapshot(BaseModel):
    id: str
    name: str
    condition: Optional[Condition] = None  # null: every alert of the rule's scope
    incidentSeverity: Literal["critical", "high", "medium", "low"]
    enabled: bool
    roleAssignments: list[AuditIncidentRoleAssignment]
    createdAt: datetime
    incidentType: Optional[IncidentTypeRef] = None  # type of the incidents the rule opens
    # 0-based position among the rules of the same scope (evaluated in this order)
    order: int


# ---------------------------------------------------------------------------
# connection_management snapshots
# ---------------------------------------------------------------------------


class AuditPipelinesSnapshot(BaseModel):
    """Pipeline trees per alert action. Each tree is a full JSON snapshot of the
    pipeline configuration; its shape is owned by connection_management and is
    not validated here. `open` is always present; `close` / `update` are null
    when the connection or template has no logic for that action."""

    open: dict[str, Any]
    close: Optional[dict[str, Any]] = None
    update: Optional[dict[str, Any]] = None


class AuditKeywordSnapshot(BaseModel):
    name: str
    macro: str


class AuditConnectionSnapshot(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    enabled: bool
    source: str
    # null if the template the connection was created from has been deleted
    template: Optional[NamedRef] = None
    pipelines: AuditPipelinesSnapshot


class AuditConnectionTemplateSnapshot(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    source: str
    instruction: Optional[str] = None
    # true only for the system-level Blank template, which is never deleted
    isBlank: bool
    pipelines: AuditPipelinesSnapshot
    keywords: list[AuditKeywordSnapshot]


# ---------------------------------------------------------------------------
# plugin_management snapshots
#
# Plugins are organisation-scoped like connections. Scoped config / reactions
# reference services/apps/envs by id only — plugin_management is the emitter and
# does not own those entities' names, so context envelopes here carry ids, not
# full AuditService/Application/Environment snapshots.
# ---------------------------------------------------------------------------


class AuditPluginRef(BaseModel):
    """Identifies the plugin a config / rule change belongs to.

    Deliberately no ``version`` -- it's operational detail, not audit-worthy
    anywhere in the plugin domain."""

    id: str
    name: str


class AuditPluginSnapshot(BaseModel):
    """Installed package metadata for install, update and uninstall."""

    id: str
    name: str
    version: str
    displayName: str
    isSystem: bool
    license: Optional[str] = None


class AuditIntegrationRef(BaseModel):
    id: str
    name: str


class AuditIntegrationSnapshot(AuditIntegrationRef):
    """An integration's metadata, enabled state and settings. ``settings`` holds how the
    platform runs it (``logLevel``, ``logMaxEntries``, ``logRetentionHours``,
    ``memoryLimitMb``, …) as a plain object, so a setting added by plugin_management is
    recorded without a new release of this package; it never holds secrets."""

    plugin: AuditPluginRef
    enabled: bool
    description: Optional[str] = None
    settings: dict[str, Any]


class AuditPluginDefaultsSnapshot(BaseModel):
    integration: Optional[AuditIntegrationRef] = None


class AuditIntegrationConfigFieldSnapshot(BaseModel):
    """One config field's audited state. Secret values are never recorded — only
    whether one is set (``isSet``); ``value`` stays null for secrets."""

    key: str
    type: str
    isSecret: bool
    isSet: bool
    value: Optional[Any] = None


class AuditIntegrationConfigSnapshot(BaseModel):
    """An integration's configuration, with secret values redacted."""

    fields: list[AuditIntegrationConfigFieldSnapshot]


class AuditIntegrationRuleBlockSnapshot(BaseModel):
    """One reaction block within a rule's per-integration ordered sequence.
    ``fields`` is safe to record in full -- a capability's config schema can
    never declare a secret field, unlike plugin config (see
    AuditIntegrationConfigFieldSnapshot)."""

    integrationId: str
    integrationName: str
    stepOrder: int
    capability: str
    stopOnError: bool
    fields: dict[str, Any]


class AuditIntegrationRuleEntityScope(BaseModel):
    """A rule's "Applies to": at most one service, application and environment,
    each as ``{id, name}``. The name is the one at the moment of publication --
    for a rule deleted because its target was deleted, the target's last name."""

    service: Optional[NamedRef] = None
    application: Optional[NamedRef] = None
    environment: Optional[NamedRef] = None


class AuditIntegrationRuleSnapshot(BaseModel):
    """A rule's own fields. ``owner`` and (iff ``owner == "service"``) the
    service it belongs to are carried on the event, not here -- see
    AuditIntegrationRuleCreate/Modify/Delete. ``ownerUser`` is set iff
    ``owner == "user"``: usually the actor too, but not when the platform
    deletes the rule itself (``actorType: system``, e.g. its owner was deleted).
    ``entityScope`` is ``null`` for a rule that applies to everything."""

    id: str
    owner: Literal["global", "service", "user"]
    ownerUser: Optional[UserRef] = None
    eventDomain: str
    events: list[str]  # routing keys, or the literal "--all--" sentinel
    condition: Optional[Condition] = None  # null: every event of the rule
    entityScope: Optional[AuditIntegrationRuleEntityScope] = None
    reactionBlocks: list[AuditIntegrationRuleBlockSnapshot]
