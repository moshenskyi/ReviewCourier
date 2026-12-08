from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.providers.google_play.oauth import GOOGLE_PLAY_SCOPE


class OAuthCredential(BaseModel):
    model_config = ConfigDict(extra="ignore")

    access_token: str = Field(min_length=1, max_length=4096)
    refresh_token: str | None = Field(default=None, min_length=1, max_length=4096)
    token_type: str = Field(default="Bearer", max_length=32)
    expires_at: float | None = None
    scope: str = Field(default="", max_length=4096)

    @field_validator("scope", mode="before")
    @classmethod
    def normalize_scope(cls, value: object) -> object:
        if isinstance(value, list):
            items = cast(list[object], value)
            if all(isinstance(item, str) for item in items):
                return " ".join(cast(list[str], items))
        return cast(object, value)

    def grants_google_play(self) -> bool:
        return GOOGLE_PLAY_SCOPE in self.scope.split()


class GoogleIdentity(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sub: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=320)
    email_verified: bool


class GoogleOAuthGrant(BaseModel):
    credential: OAuthCredential
    identity: GoogleIdentity

    @classmethod
    def from_provider_token(cls, token: dict[str, Any]) -> "GoogleOAuthGrant":
        return cls.model_validate(
            {
                "credential": token,
                "identity": token.get("userinfo"),
            }
        )


class ProviderTimestamp(BaseModel):
    model_config = ConfigDict(extra="ignore")

    seconds: str = Field(pattern=r"^-?[0-9]{1,19}$")
    nanos: int = Field(default=0, ge=0, le=999_999_999)


class DeviceMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_name: str | None = Field(default=None, alias="productName", max_length=255)
    manufacturer: str | None = Field(default=None, max_length=255)


class UserComment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str = Field(default="", max_length=10_000)
    last_modified: ProviderTimestamp | None = Field(default=None, alias="lastModified")
    star_rating: int = Field(alias="starRating", ge=1, le=5)
    reviewer_language: str | None = Field(default=None, alias="reviewerLanguage", max_length=64)
    device: str | None = Field(default=None, max_length=255)
    app_version_code: int | None = Field(default=None, alias="appVersionCode", ge=0)
    app_version_name: str | None = Field(default=None, alias="appVersionName", max_length=255)
    device_metadata: DeviceMetadata | None = Field(default=None, alias="deviceMetadata")


class DeveloperComment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str = Field(default="", max_length=10_000)
    last_modified: ProviderTimestamp | None = Field(default=None, alias="lastModified")


class ReviewReplyResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reply_text: str = Field(alias="replyText", max_length=10_000)
    last_edited: ProviderTimestamp | None = Field(default=None, alias="lastEdited")


class ReplyResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    result: ReviewReplyResult


class Comment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    user_comment: UserComment | None = Field(default=None, alias="userComment")
    developer_comment: DeveloperComment | None = Field(default=None, alias="developerComment")


class GoogleReview(BaseModel):
    model_config = ConfigDict(extra="ignore")

    review_id: str = Field(alias="reviewId", min_length=1, max_length=1024)
    author_name: str | None = Field(default=None, alias="authorName", max_length=500)
    comments: list[Comment] = Field(default_factory=lambda: list[Comment](), max_length=100)


class TokenPagination(BaseModel):
    model_config = ConfigDict(extra="ignore")

    next_page_token: str | None = Field(default=None, alias="nextPageToken", max_length=4096)


class ReviewsListResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reviews: list[GoogleReview] = Field(default_factory=lambda: list[GoogleReview]())
    token_pagination: TokenPagination | None = Field(default=None, alias="tokenPagination")
