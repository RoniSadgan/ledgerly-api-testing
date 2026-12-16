"""Expected bodies of the admin list responses."""

import uuid
from datetime import datetime
from typing import Literal

from framework.schemas.auth import UserProfile
from framework.schemas.base import StrictModel


class AuditLogEntry(StrictModel):
    id: int
    actor_user_id: uuid.UUID
    action: Literal["account.deposit", "account.freeze", "account.unfreeze"]
    account_id: uuid.UUID
    details: dict
    created_at: datetime


class AuditLogPage(StrictModel):
    items: list[AuditLogEntry]
    page: int
    page_size: int
    total: int


class UserPage(StrictModel):
    items: list[UserProfile]
    page: int
    page_size: int
    total: int
