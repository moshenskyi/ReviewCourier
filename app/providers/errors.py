class ProviderError(Exception):
    """Stable base error for external provider operations."""


class ConnectionNeedsAttentionError(ProviderError):
    pass


class ProviderRateLimitedError(ProviderError):
    pass


class TransientProviderError(ProviderError):
    pass


class PermanentProviderError(ProviderError):
    pass
