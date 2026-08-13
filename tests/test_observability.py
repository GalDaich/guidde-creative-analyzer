import contextlib
import json
import unittest
from base64 import b64encode
from pathlib import Path
from unittest.mock import Mock, patch

from pydantic import ValidationError

from guidde_creative_analyzer.config import AppConfig, RunInput
from guidde_creative_analyzer.creative import ShotPlan, render_storyboard_image_with_openai
from guidde_creative_analyzer.observability import langsmith_tracing_context
from guidde_creative_analyzer.workflow import WorkflowDependencies, run_workflow


def app_config(
    *,
    tracing: bool,
    langsmith_api_key: str | None = None,
    langsmith_project: str | None = None,
    langsmith_endpoint: str = "https://api.smith.langchain.com",
) -> AppConfig:
    return AppConfig(
        _env_file=None,
        meta_access_token="fake-meta-token",
        openai_api_key="fake-openai-key",
        openai_text_model="gpt-5.6-terra",
        langsmith_tracing=tracing,
        langsmith_api_key=langsmith_api_key,
        langsmith_project=langsmith_project,
        langsmith_endpoint=langsmith_endpoint,
    )


def workflow_dependencies() -> WorkflowDependencies:
    return WorkflowDependencies(
        fetcher=lambda run_input: Mock(),
        annotator=lambda candidates: Mock(),
        analyst=lambda candidate, ranked: Mock(),
        image_renderer=lambda shot: b"",
        artifacts_root=Path("unused"),
        text_model="gpt-5.6-terra",
    )


class LangSmithConfigurationTests(unittest.TestCase):
    def test_disabled_tracing_requires_no_key_or_client(self) -> None:
        config = app_config(tracing=False)

        with (
            patch(
                "guidde_creative_analyzer.observability.langsmith.Client"
            ) as client_class,
            patch(
                "guidde_creative_analyzer.observability.langsmith.tracing_context",
                return_value=contextlib.nullcontext(),
            ) as tracing_context,
        ):
            with langsmith_tracing_context(config):
                pass

        client_class.assert_not_called()
        tracing_context.assert_called_once_with(enabled=False)

    def test_enabled_tracing_requires_a_nonempty_key(self) -> None:
        for value in (None, ""):
            with self.subTest(langsmith_api_key=value):
                with self.assertRaises(ValidationError):
                    app_config(tracing=True, langsmith_api_key=value)

    def test_enabled_tracing_uses_configured_key_and_project(self) -> None:
        config = app_config(
            tracing=True,
            langsmith_api_key="fake-langsmith-key",
            langsmith_project="guidde-test",
            langsmith_endpoint="https://eu.api.smith.langchain.com/",
        )

        with (
            patch(
                "guidde_creative_analyzer.observability.langsmith.Client"
            ) as client_class,
            patch(
                "guidde_creative_analyzer.observability.langsmith.tracing_context",
                return_value=contextlib.nullcontext(),
            ) as tracing_context,
        ):
            with langsmith_tracing_context(config):
                pass

        client = client_class.return_value
        client_class.assert_called_once_with(
            api_url="https://eu.api.smith.langchain.com",
            api_key="fake-langsmith-key",
        )
        tracing_context.assert_called_once_with(
            enabled=True,
            client=client,
            project_name="guidde-test",
        )
        client.close.assert_called_once_with()


class TraceMetadataTests(unittest.TestCase):
    def test_graph_invocation_receives_only_approved_metadata_and_tags(self) -> None:
        compiled_graph = Mock()
        compiled_graph.invoke.return_value = {"storyboard_complete": True}

        with patch(
            "guidde_creative_analyzer.workflow.build_workflow",
            return_value=compiled_graph,
        ):
            result = run_workflow(
                RunInput(
                    competitors=["Scribe", "Loom"],
                    lookback_days=30,
                    provider="meta_ad_library",
                ),
                workflow_dependencies(),
                run_id="safe-trace-metadata",
            )

        self.assertEqual(result, {"storyboard_complete": True})
        state, invocation_config = compiled_graph.invoke.call_args.args
        self.assertEqual(state["run_id"], "safe-trace-metadata")
        self.assertEqual(
            invocation_config,
            {
                "run_name": "guidde-creative-analyzer",
                "tags": ["guidde-creative-analyzer", "fixed-workflow"],
                "metadata": {
                    "run_id": "safe-trace-metadata",
                    "competitors": ["Scribe", "Loom"],
                    "country": "US",
                    "lookback_days": 30,
                    "provider": "meta_ad_library",
                    "text_model": "gpt-5.6-terra",
                    "image_model": "gpt-image-2",
                },
            },
        )
        serialized = json.dumps(invocation_config).casefold()
        for forbidden in ("api_key", "access_token", "source_url", "credential"):
            self.assertNotIn(forbidden, serialized)

    def test_image_sdk_call_uses_langsmith_openai_wrapper(self) -> None:
        shot = ShotPlan(
            shot_number=1,
            duration="2 seconds",
            purpose="Hook",
            visual="Original Guidde product scene",
            on_screen_copy="Create guides faster",
            voiceover="Turn a workflow into a guide.",
            transition="Cut",
            image_prompt="Clean landscape software storyboard frame",
        )
        raw_client = Mock()
        wrapped_client = Mock()
        wrapped_client.images.generate.return_value = Mock(
            data=[Mock(b64_json=b64encode(b"image-bytes").decode())]
        )

        with (
            patch(
                "guidde_creative_analyzer.creative.OpenAI",
                return_value=raw_client,
            ),
            patch(
                "guidde_creative_analyzer.creative.wrap_openai",
                return_value=wrapped_client,
            ) as wrapper,
        ):
            result = render_storyboard_image_with_openai(
                shot,
                api_key="fake-openai-key",
            )

        self.assertEqual(result, b"image-bytes")
        wrapper.assert_called_once_with(raw_client)
        wrapped_client.images.generate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
