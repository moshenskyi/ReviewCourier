class ProviderError(Exception):
    """Stable base error for external provider operations."""

    default_code = "provider_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or self.default_code


class ConnectionNeedsAttentionError(ProviderError):
    default_code = "connection_needs_attention"


class ProviderRateLimitedError(ProviderError):
    default_code = "provider_rate_limited"


class TransientProviderError(ProviderError):
    default_code = "provider_transient"


class PermanentProviderError(ProviderError):
    default_code = "provider_permanent"
