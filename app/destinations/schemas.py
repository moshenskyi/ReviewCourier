from pydantic import BaseModel, ConfigDict, Field


class TelegramChat(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    type: str = Field(pattern=r"^(private|group|supergroup|channel)$")
    title: str | None = Field(default=None, max_length=255)
    username: str | None = Field(default=None, max_length=64)
    first_name: str | None = Field(default=None, alias="first_name", max_length=255)


class TelegramIncomingMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message_id: int = Field(alias="message_id", ge=0)
    text: str | None = Field(default=None, max_length=4096)
    chat: TelegramChat


class TelegramUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    update_id: int = Field(alias="update_id", ge=0)
    message: TelegramIncomingMessage | None = None
    channel_post: TelegramIncomingMessage | None = Field(default=None, alias="channel_post")

    @property
    def incoming_message(self) -> TelegramIncomingMessage | None:
        return self.message or self.channel_post


class TelegramDestinationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chat_id: str = Field(min_length=1, max_length=32, pattern=r"^-?[0-9]+$")
    chat_type: str = Field(pattern=r"^(private|group|supergroup|channel)$")


class TelegramSendResponseMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message_id: int


class TelegramSendResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ok: bool
    result: TelegramSendResponseMessage | None = None


class TelegramBooleanResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ok: bool
    result: bool | None = None


class TelegramErrorParameters(BaseModel):
    model_config = ConfigDict(extra="ignore")

    retry_after: int | None = Field(default=None, ge=1, le=3600)


class TelegramErrorResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ok: bool
    error_code: int | None = None
    description: str | None = Field(default=None, max_length=4096)
    parameters: TelegramErrorParameters | None = None


class SlackIncomingWebhook(BaseModel):
    model_config = ConfigDict(extra="ignore")

    channel: str = Field(min_length=1, max_length=255)
    channel_id: str = Field(min_length=1, max_length=64)
    url: str = Field(
        min_length=1,
        max_length=2048,
        pattern=r"^https://hooks\.slack(?:-gov)?\.com/services/[A-Za-z0-9/_-]+$",
    )


class SlackOAuthResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ok: bool
    scope: str = ""
    team: dict[str, object]
    incoming_webhook: SlackIncomingWebhook


class SlackDestinationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    webhook_url: str = Field(
        min_length=1,
        max_length=2048,
        pattern=r"^https://hooks\.slack(?:-gov)?\.com/services/[A-Za-z0-9/_-]+$",
    )
    channel_id: str = Field(min_length=1, max_length=64)


class EmailDestinationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)


class WebhookDestinationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2048)
    signing_secret: str = Field(min_length=32, max_length=128)
