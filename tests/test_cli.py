import contextlib
import io
import unittest

from guidde_creative_analyzer.cli import build_parser, main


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

    def test_meta_provider_typo_alias_is_accepted_and_normalized(self) -> None:
        args = build_parser().parse_args(
            ["retrieve-ads", "--provider", "meta_add_library"]
        )

        self.assertEqual(args.provider.value, "meta_ad_library")

    def test_run_help_describes_inputs_without_provider_call(self) -> None:
        stdout = io.StringIO()
        with self.assertRaises(SystemExit) as exit_context:
            with contextlib.redirect_stdout(stdout):
                main(["run", "--help"])

        self.assertEqual(exit_context.exception.code, 0)
        self.assertIn("--competitor NAME", stdout.getvalue())
        self.assertIn("--lookback-days LOOKBACK_DAYS", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
