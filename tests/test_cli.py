import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import SecretStr

from guidde_creative_analyzer.cli import CliProgress, build_parser, main


class TtyBuffer(io.StringIO):
    def isatty(self) -> bool:
        return True


class CliTests(unittest.TestCase):
    def test_top_level_help_has_retrieval_command_without_provider_call(self) -> None:
        stdout = io.StringIO()
        with self.assertRaises(SystemExit) as exit_context:
            with contextlib.redirect_stdout(stdout):
                main(["--help"])

        self.assertEqual(exit_context.exception.code, 0)
        self.assertIn("retrieve-ads", stdout.getvalue())
        self.assertIn("run", stdout.getvalue())

    def test_retrieval_help_describes_inputs(self) -> None:
        stdout = io.StringIO()
        with self.assertRaises(SystemExit) as exit_context:
            with contextlib.redirect_stdout(stdout):
                main(["retrieve-ads", "--help"])

        self.assertEqual(exit_context.exception.code, 0)
        self.assertIn("--competitor NAME", stdout.getvalue())
        self.assertIn("--lookback-days LOOKBACK_DAYS", stdout.getvalue())
        self.assertIn("--provider {firecrawl,meta_ad_library}", stdout.getvalue())

    def test_alias_is_accepted_by_parser_and_input_validation(self) -> None:
        args = build_parser().parse_args(
            ["retrieve-ads", "--competitor", "ScribeHow", "--lookback-days", "30"]
        )
        self.assertEqual(args.competitors, ["ScribeHow"])
        self.assertEqual(args.lookback_days, 30)
        self.assertEqual(args.provider.value, "firecrawl")

    def test_run_help_describes_inputs_without_provider_call(self) -> None:
        stdout = io.StringIO()
        with self.assertRaises(SystemExit) as exit_context:
            with contextlib.redirect_stdout(stdout):
                main(["run", "--help"])

        self.assertEqual(exit_context.exception.code, 0)
        self.assertIn("--competitor NAME", stdout.getvalue())
        self.assertIn("--lookback-days LOOKBACK_DAYS", stdout.getvalue())

    def test_progress_output_is_minimal_and_identifies_graph_step(self) -> None:
        stderr = io.StringIO()
        progress = CliProgress(stderr)
        progress("fetch_ads", "started")
        progress("fetch_ads", "completed")

        self.assertEqual(
            stderr.getvalue().splitlines(),
            [
                "→ [2/5] Fetch and normalize ads...",
                "✓ [2/5] Fetch and normalize ads",
            ],
        )

    def test_interactive_progress_renders_and_cleans_up_spinner(self) -> None:
        stderr = TtyBuffer()
        progress = CliProgress(stderr)

        progress("fetch_ads", "started")
        progress("fetch_ads", "completed")

        output = stderr.getvalue()
        self.assertIn("\r⠋ [2/5] Fetch and normalize ads...", output)
        self.assertTrue(output.endswith("\r✓ [2/5] Fetch and normalize ads\n"))

    def test_active_progress_is_marked_failed_when_workflow_raises(self) -> None:
        stderr = io.StringIO()
        progress = CliProgress(stderr)

        progress("analyze_winner", "started")
        progress.fail_active()
        progress.close()

        self.assertEqual(
            stderr.getvalue().splitlines(),
            [
                "→ [4/5] Analyze winner and plan creative...",
                "✗ [4/5] Analyze winner and plan creative",
            ],
        )

    def test_run_wires_graph_progress_to_the_cli(self) -> None:
        config = SimpleNamespace(
            openai_api_key=SecretStr("fake-openai-key"),
            openai_text_model="gpt-5.6-terra",
            credential_for=lambda provider: "fake-provider-key",
        )

        def fake_workflow(run_input, dependencies, *, progress):
            progress("validate_input", "started")
            progress("validate_input", "completed")
            return {
                "artifact_directory": "artifacts/test-run",
                "storyboard_complete": True,
            }

        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch(
                "guidde_creative_analyzer.cli.AppConfig",
                return_value=config,
            ),
            patch(
                "guidde_creative_analyzer.cli.langsmith_tracing_context",
                return_value=contextlib.nullcontext(),
            ),
            patch(
                "guidde_creative_analyzer.cli.run_workflow",
                side_effect=fake_workflow,
            ),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            exit_code = main(["run", "--competitor", "Scribe"])

        self.assertEqual(exit_code, 0)
        self.assertIn("→ [1/5] Validate input...", stderr.getvalue())
        self.assertIn("✓ [1/5] Validate input", stderr.getvalue())
        self.assertIn("Artifacts written: artifacts/test-run", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
