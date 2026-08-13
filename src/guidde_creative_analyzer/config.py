from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from guidde_creative_analyzer.registry import (
    DEFAULT_COMPETITORS,
    Competitor,
    resolve_competitor,
)


class RunInput(BaseModel):
    """User-controlled inputs plus the fixed comparison scope."""

    competitors: Annotated[tuple[Competitor, ...], Field(min_length=1)] = (
        DEFAULT_COMPETITORS
    )
    lookback_days: Annotated[int, Field(gt=0)] | None = None
    country: Literal["US"] = "US"
    max_ads_per_competitor: Literal[10] = 10

    model_config = ConfigDict(extra="forbid")

    @field_validator("competitors", mode="before")
    @classmethod
    def normalize_competitors(cls, value: object) -> object:
        if not isinstance(value, (list, tuple)):
            return value

        normalized: list[Competitor] = []
        for item in value:
            if isinstance(item, Competitor):
                competitor = item
            elif isinstance(item, str):
                competitor = resolve_competitor(item)
            else:
                names = ", ".join(competitor.value for competitor in Competitor)
                raise ValueError(f"unsupported competitor; choose one of: {names}")
            if competitor not in normalized:
                normalized.append(competitor)
        return tuple(normalized)


class AppConfig(BaseSettings):
    """Environment-backed provider configuration; secrets remain redacted."""

    meta_access_token: Annotated[SecretStr, Field(min_length=1)]
    openai_api_key: Annotated[SecretStr, Field(min_length=1)]
    openai_text_model: Annotated[str, Field(min_length=1)]
    langsmith_tracing: bool = False
    langsmith_api_key: Annotated[SecretStr, Field(min_length=1)] | None = None
    langsmith_project: Annotated[str, Field(min_length=1)] | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def require_langsmith_key_when_tracing(self) -> "AppConfig":
        if self.langsmith_tracing and self.langsmith_api_key is None:
            raise ValueError(
                "LANGSMITH_API_KEY is required when LANGSMITH_TRACING is enabled"
            )
        return self


class MetaConfig(BaseSettings):
    """The only credential needed by the Phase 2 retrieval command."""

    meta_access_token: Annotated[SecretStr, Field(min_length=1)]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


def validation_messages(error: ValidationError) -> str:
    """Return actionable validation errors without including rejected values."""

    messages = []
    for item in error.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in item["loc"]) or "configuration"
        messages.append(f"{location}: {item['msg']}")
    return "; ".join(messages)
