import contextlib
import json
import unittest
from base64 import b64encode
from pathlib import Path
from unittest.mock import Mock, patch

import langsmith
from langsmith import get_current_run_tree
from openai.types.images_response import ImagesResponse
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
        analyst=lambda candidate, ranked, visual_evidence: Mock(),
        image_renderer=lambda shot: b"",
        artifacts_root=Path("unused"),
        text_model="gpt-5.6-terra",
    )


def image_response() -> ImagesResponse:
    return ImagesResponse.model_validate(
        {
            "created": 1_775_000_000,
            "data": [{"b64_json": b64encode(b"image-bytes").decode()}],
            "size": "1024x1536",
            "quality": "medium",
            "output_format": "png",
            "usage": {
                "input_tokens": 100,
                "output_tokens": 200,
                "total_tokens": 300,
                "input_tokens_details": {
                    "image_tokens": 0,
                    "text_tokens": 100,
                },
                "output_tokens_details": {
                    "image_tokens": 200,
                    "text_tokens": 0,
                },
            },
        }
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

    def test_image_sdk_call_creates_redacted_costed_llm_span(self) -> None:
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
        raw_client.images.generate.return_value = image_response()
        image_run = Mock()

        with (
            patch(
                "guidde_creative_analyzer.creative.OpenAI",
                return_value=raw_client,
            ),
            patch(
                "guidde_creative_analyzer.creative.langsmith.trace",
                return_value=contextlib.nullcontext(image_run),
            ) as trace,
        ):
            result = render_storyboard_image_with_openai(
                shot,
                api_key="fake-openai-key",
            )

        self.assertEqual(result, b"image-bytes")
        raw_client.images.generate.assert_called_once()
        prompt = raw_client.images.generate.call_args.kwargs["prompt"]
        self.assertIn("vertical 9:16", prompt)
        self.assertIn("Guidde blue #0062FF", prompt)
        self.assertIn("Guidde yellow #F8C521", prompt)
        self.assertNotIn("landscape storyboard", prompt)
        trace_kwargs = trace.call_args.kwargs
        self.assertEqual(trace.call_args.args, ("GPT Image 2",))
        self.assertEqual(trace_kwargs["run_type"], "llm")
        self.assertEqual(trace_kwargs["inputs"]["shot_number"], 1)
        self.assertEqual(trace_kwargs["metadata"]["ls_provider"], "openai")
        self.assertEqual(trace_kwargs["metadata"]["ls_model_name"], "gpt-image-2")
        serialized_inputs = json.dumps(trace_kwargs["inputs"])
        self.assertNotIn("fake-openai-key", serialized_inputs)
        self.assertNotIn(b64encode(b"image-bytes").decode(), serialized_inputs)

        output_call, usage_call = image_run.set.call_args_list
        self.assertEqual(output_call.kwargs["outputs"]["status"], "rendered")
        self.assertEqual(output_call.kwargs["outputs"]["byte_size"], 11)
        self.assertNotIn("image-bytes", json.dumps(output_call.kwargs))
        usage = usage_call.kwargs["usage_metadata"]
        self.assertEqual(usage["input_tokens"], 100)
        self.assertEqual(usage["output_tokens"], 200)
        self.assertAlmostEqual(usage["input_cost"], 0.0005)
        self.assertAlmostEqual(usage["output_cost"], 0.006)
        self.assertAlmostEqual(usage["total_cost"], 0.0065)

    def test_image_span_inherits_render_and_write_parent(self) -> None:
        shot = ShotPlan(
            shot_number=2,
            duration="2 seconds",
            purpose="Proof",
            visual="Original Guidde product scene",
            on_screen_copy="Show the workflow",
            voiceover="Capture it once.",
            transition="Cut",
            image_prompt="Clean vertical software storyboard frame",
        )
        raw_client = Mock()
        observed_runs = []

        def generate(**kwargs):
            observed_runs.append(get_current_run_tree())
            return image_response()

        raw_client.images.generate.side_effect = generate
        langsmith_client = Mock()
        with (
            patch(
                "guidde_creative_analyzer.creative.OpenAI",
                return_value=raw_client,
            ),
            langsmith.tracing_context(
                enabled=True,
                client=langsmith_client,
                project_name="guidde-test",
            ),
            langsmith.trace("render_and_write", run_type="chain") as parent,
        ):
            render_storyboard_image_with_openai(
                shot,
                api_key="fake-openai-key",
            )

        child = observed_runs[0]
        self.assertIsNotNone(child)
        assert child is not None
        self.assertEqual(child.name, "GPT Image 2")
        self.assertEqual(child.run_type, "llm")
        self.assertEqual(child.parent_run_id, parent.id)
        self.assertEqual(child.inputs["shot_number"], 2)
        self.assertNotIn("fake-openai-key", json.dumps(child.inputs))
        self.assertAlmostEqual(child.metadata["usage_metadata"]["total_cost"], 0.0065)


if __name__ == "__main__":
    unittest.main()
