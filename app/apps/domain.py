from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class AppStatus(StrEnum):
    CONNECTED = "connected"
    RETRYING = "retrying"
    NEEDS_ATTENTION = "needs_attention"


@dataclass(frozen=True, slots=True)
class PollClaim:
    app_id: UUID
    lease_token: UUID
