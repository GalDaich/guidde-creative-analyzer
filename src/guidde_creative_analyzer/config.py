from enum import StrEnum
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


class RetrievalProvider(StrEnum):
    FIRECRAWL = "firecrawl"


class RunInput(BaseModel):
    """User-controlled inputs plus the fixed comparison scope."""

    competitors: Annotated[tuple[Competitor, ...], Field(min_length=1)] = (
        DEFAULT_COMPETITORS
    )
    lookback_days: Annotated[int, Field(gt=0)] | None = None
    country: Literal["US"] = "US"
    max_ads_per_competitor: Literal[10] = 10
    provider: Literal[RetrievalProvider.FIRECRAWL] = RetrievalProvider.FIRECRAWL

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


class RetrievalConfig(BaseSettings):
    """Credential for the verified Firecrawl retrieval route."""

    firecrawl_api_key: Annotated[SecretStr, Field(min_length=1)] | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    def firecrawl_credential(self) -> str:
        if self.firecrawl_api_key is None:
            raise ValueError("FIRECRAWL_API_KEY is required")
        return self.firecrawl_api_key.get_secret_value()


class AppConfig(RetrievalConfig):
    """Environment-backed workflow configuration; secrets remain redacted."""

    openai_api_key: Annotated[SecretStr, Field(min_length=1)]
    openai_text_model: Annotated[str, Field(min_length=1)]
    langsmith_tracing: bool = False
    langsmith_api_key: Annotated[SecretStr, Field(min_length=1)] | None = None
    langsmith_project: Annotated[str, Field(min_length=1)] | None = None
    langsmith_endpoint: Annotated[str, Field(min_length=1)] = (
        "https://api.smith.langchain.com"
    )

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
        endpoint = self.langsmith_endpoint.rstrip("/")
        if not endpoint.startswith(("https://", "http://")):
            raise ValueError("LANGSMITH_ENDPOINT must be an HTTP(S) URL")
        self.langsmith_endpoint = endpoint
        return self


def validation_messages(error: ValidationError) -> str:
    """Return actionable validation errors without including rejected values."""

    messages = []
    for item in error.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in item["loc"]) or "configuration"
        messages.append(f"{location}: {item['msg']}")
    return "; ".join(messages)
