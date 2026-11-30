"""Audit contracts for installed packages, integrations and integration rules."""

from typing import Literal, Optional
from .base import AuditEventBase
from .snapshots import (
    AuditPluginRef,
    AuditPluginSnapshot,
    AuditIntegrationRef,
    AuditIntegrationSnapshot,
    AuditPluginDefaultsSnapshot,
    AuditIntegrationConfigSnapshot,
    AuditIntegrationRuleSnapshot,
    AuditServiceSnapshot,
)


class AuditPluginInstall(AuditEventBase):
    entity: Literal["plugin"]
    action: Literal["install"]
    before: None
    after: AuditPluginSnapshot


class AuditPluginUninstall(AuditEventBase):
    entity: Literal["plugin"]
    action: Literal["uninstall"]
    before: AuditPluginSnapshot
    after: None


class AuditPluginUpdate(AuditEventBase):
    entity: Literal["plugin"]
    action: Literal["update"]
    before: AuditPluginSnapshot
    after: AuditPluginSnapshot


class AuditPluginDefaultRulesModify(AuditEventBase):
    entity: Literal["pluginDefaultRules"]
    action: Literal["modify"]
    plugin: AuditPluginRef
    before: AuditPluginDefaultsSnapshot
    after: AuditPluginDefaultsSnapshot


class AuditIntegrationCreate(AuditEventBase):
    entity: Literal["integration"]
    action: Literal["create"]
    before: None
    after: AuditIntegrationSnapshot


class AuditIntegrationModify(AuditEventBase):
    entity: Literal["integration"]
    action: Literal["modify"]
    before: AuditIntegrationSnapshot
    after: AuditIntegrationSnapshot


class AuditIntegrationDelete(AuditEventBase):
    entity: Literal["integration"]
    action: Literal["delete"]
    before: AuditIntegrationSnapshot
    after: None


class AuditIntegrationEnable(AuditEventBase):
    entity: Literal["integration"]
    action: Literal["enable"]
    before: AuditIntegrationSnapshot
    after: AuditIntegrationSnapshot


class AuditIntegrationDisable(AuditEventBase):
    entity: Literal["integration"]
    action: Literal["disable"]
    before: AuditIntegrationSnapshot
    after: AuditIntegrationSnapshot


class AuditIntegrationConfigModify(AuditEventBase):
    entity: Literal["integrationConfig"]
    action: Literal["modify"]
    plugin: AuditPluginRef
    integration: AuditIntegrationRef
    before: AuditIntegrationConfigSnapshot
    after: AuditIntegrationConfigSnapshot


class AuditIntegrationRuleCreate(AuditEventBase):
    entity: Literal["integrationRule"]
    action: Literal["create"]
    service: Optional[AuditServiceSnapshot] = None
    before: None
    after: AuditIntegrationRuleSnapshot


class AuditIntegrationRuleModify(AuditEventBase):
    entity: Literal["integrationRule"]
    action: Literal["modify"]
    service: Optional[AuditServiceSnapshot] = None
    before: AuditIntegrationRuleSnapshot
    after: AuditIntegrationRuleSnapshot


class AuditIntegrationRuleDelete(AuditEventBase):
    entity: Literal["integrationRule"]
    action: Literal["delete"]
    service: Optional[AuditServiceSnapshot] = None
    before: AuditIntegrationRuleSnapshot
    after: None
