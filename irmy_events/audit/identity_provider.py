"""Installation OIDC settings audits. Credentials never belong in snapshots."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .base import AuditEventBase


class AuditIdentityProviderSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    providerId: str
    displayName: str
    issuerUrl: str
    clientId: str
    hasClientSecret: bool
    scopes: str
    enabled: bool
    autoCreateUsers: bool
    allowedEmailDomains: list[str]
    groupsClaimName: str = "groups"
    autoCreateGroups: bool = False
    ssoSessionLifetimeHours: int = Field(default=24, ge=1, le=720)


class AuditIdentityProviderCreate(AuditEventBase):
    entity: Literal["identityProvider"]
    action: Literal["create"]
    before: None
    after: AuditIdentityProviderSnapshot


class AuditIdentityProviderModify(AuditEventBase):
    entity: Literal["identityProvider"]
    action: Literal["modify"]
    before: AuditIdentityProviderSnapshot
    after: AuditIdentityProviderSnapshot
