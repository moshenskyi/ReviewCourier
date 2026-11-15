class DestinationError(Exception):
    """Stable base error for destination operations."""

    default_code = "destination_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code or self.default_code


class TransientDestinationError(DestinationError):
    default_code = "destination_transient"


class DestinationRateLimitedError(TransientDestinationError):
    default_code = "destination_rate_limited"

    def __init__(self, message: str, *, retry_after_seconds: int | None = None) -> None:
        super().__init__(message, code=self.default_code)
        self.retry_after_seconds = retry_after_seconds


class PermanentDestinationError(DestinationError):
    default_code = "destination_permanent"


class DestinationNeedsAttentionError(PermanentDestinationError):
    default_code = "destination_needs_attention"


class DestinationImageRejectedError(PermanentDestinationError):
    default_code = "telegram_photo_rejected"
