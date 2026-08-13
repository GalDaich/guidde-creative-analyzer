from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import langsmith

from guidde_creative_analyzer.config import AppConfig


@contextmanager
def langsmith_tracing_context(config: AppConfig) -> Iterator[None]:
    """Enable one scoped LangSmith trace without mutating the environment."""

    if not config.langsmith_tracing:
        with langsmith.tracing_context(enabled=False):
            yield
        return

    if config.langsmith_api_key is None:  # AppConfig rejects this before execution.
        raise ValueError("LANGSMITH_API_KEY is required when tracing is enabled")

    client = langsmith.Client(
        api_url=config.langsmith_endpoint,
        api_key=config.langsmith_api_key.get_secret_value(),
    )
    try:
        with langsmith.tracing_context(
            enabled=True,
            client=client,
            project_name=config.langsmith_project,
        ):
            yield
    finally:
        client.close()
