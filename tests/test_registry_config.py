import unittest

from pydantic import ValidationError

from guidde_creative_analyzer.config import RunInput
from guidde_creative_analyzer.registry import (
    COMPETITOR_PAGES,
    Competitor,
    resolve_competitor,
)


class RegistryAndInputTests(unittest.TestCase):
    def test_registry_has_all_supported_public_page_ids(self) -> None:
        self.assertEqual(
            {item.page_id for item in COMPETITOR_PAGES.values()},
            {
                "100069391503275",
                "100063467743674",
                "100064902063505",
                "100069778609104",
            },
        )
        self.assertEqual(set(COMPETITOR_PAGES), set(Competitor))

    def test_aliases_resolve_and_duplicate_inputs_collapse(self) -> None:
        run_input = RunInput(
            competitors=["ScribeHow", "use loom", "LOOM", "TechSmith", "walk me"]
        )

        self.assertEqual(
            run_input.competitors,
            (
                Competitor.SCRIBE,
                Competitor.LOOM,
                Competitor.CAMTASIA,
                Competitor.WALKME,
            ),
        )
        self.assertEqual(resolve_competitor("  walkme inc "), Competitor.WALKME)

    def test_unknown_competitor_and_invalid_lookback_fail(self) -> None:
        with self.assertRaisesRegex(ValidationError, "unsupported competitor"):
            RunInput(competitors=["Not A Competitor"])

        with self.assertRaises(ValidationError):
            RunInput(competitors=["Scribe"], lookback_days=0)


if __name__ == "__main__":
    unittest.main()
