import unittest

from pydantic import ValidationError

from guidde_creative_analyzer.config import RetrievalConfig, RunInput
from guidde_creative_analyzer.registry import (
    COMPETITOR_PAGES,
    Competitor,
    resolve_competitor,
)


class RegistryAndInputTests(unittest.TestCase):
    def test_registry_has_all_supported_public_page_ids(self) -> None:
        self.assertEqual(
            {
                page_id
                for item in COMPETITOR_PAGES.values()
                for page_id in item.advertiser_page_ids
            },
            {
                "110376044484488",
                "115407078489594",
                "14531695471",
                "180728395378883",
                "652803181257722",
            },
        )
        self.assertEqual(set(COMPETITOR_PAGES), set(Competitor))
        self.assertEqual(
            COMPETITOR_PAGES[Competitor.LOOM].advertiser_page_ids,
            ("115407078489594",),
        )
        self.assertEqual(
            COMPETITOR_PAGES[Competitor.LOOM].advertiser_public_url,
            "https://www.facebook.com/Atlassian",
        )
        self.assertTrue(
            COMPETITOR_PAGES[Competitor.LOOM].requires_product_evidence
        )
        self.assertEqual(
            COMPETITOR_PAGES[Competitor.WALKME].advertiser_page_ids,
            ("180728395378883", "652803181257722"),
        )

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

        with self.assertRaises(ValidationError):
            RunInput(competitors=["Scribe"], provider="meta_ad_library")

    def test_firecrawl_credential_is_required(self) -> None:
        config = RetrievalConfig(
            _env_file=None,
            firecrawl_api_key="firecrawl-key",
        )
        self.assertEqual(config.firecrawl_credential(), "firecrawl-key")

        with self.assertRaisesRegex(ValueError, "FIRECRAWL_API_KEY is required"):
            RetrievalConfig(_env_file=None).firecrawl_credential()


if __name__ == "__main__":
    unittest.main()
