from dataclasses import dataclass

import httpx


class VerificationDeliveryError(Exception):
    """Raised when a verification message cannot be accepted by the provider."""


@dataclass(frozen=True, slots=True)
class ResendVerificationNotifier:
    api_key: str
    sender: str
    public_base_url: str

    def send(self, email: str, code: str, idempotency_key: str) -> None:
        payload = {
            "from": self.sender,
            "to": [email],
            "subject": "Verify your ReviewCourier email",
            "text": (
                f"Your ReviewCourier verification code is: {code}\n\n"
                f"Enter it at {self.public_base_url.rstrip('/')}/auth/verify-email. "
                "The code expires in 30 minutes."
            ),
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Idempotency-Key": idempotency_key,
        }
        try:
            with httpx.Client(
                base_url="https://api.resend.com",
                timeout=httpx.Timeout(10.0, connect=3.0),
            ) as client:
                response = client.post("/emails", json=payload, headers=headers)
                response.raise_for_status()
        except httpx.HTTPError as error:
            raise VerificationDeliveryError("Verification email delivery failed.") from error
