"""Expected body of a webhook."""

import uuid
from datetime import datetime

from framework.schemas.base import StrictModel


class Webhook(StrictModel):
    id: uuid.UUID
    url: str
    created_at: datetime
