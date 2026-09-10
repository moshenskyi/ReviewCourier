from enum import StrEnum


class ProviderType(StrEnum):
    GOOGLE_PLAY = "google_play"


class ConnectionStatus(StrEnum):
    CONNECTED = "connected"
    RETRYING = "retrying"
    NEEDS_ATTENTION = "needs_attention"
