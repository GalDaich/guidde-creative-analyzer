import unittest

from pydantic import ValidationError

from guidde_creative_analyzer.config import RetrievalConfig, RetrievalProvider, RunInput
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
        self.assertEqual(
            COMPETITOR_PAGES[Competitor.LOOM].firecrawl_page_ids,
            ("115407078489594",),
        )
        self.assertEqual(
            COMPETITOR_PAGES[Competitor.LOOM].firecrawl_public_url,
            "https://www.facebook.com/Atlassian",
        )
        self.assertTrue(
            COMPETITOR_PAGES[Competitor.LOOM].firecrawl_requires_product_evidence
        )
        self.assertEqual(
            COMPETITOR_PAGES[Competitor.WALKME].firecrawl_page_ids,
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

    def test_only_selected_provider_credential_is_required(self) -> None:
        firecrawl = RetrievalConfig(
            _env_file=None,
            firecrawl_api_key="firecrawl-key",
        )
        meta = RetrievalConfig(
            _env_file=None,
            meta_access_token="meta-token",
        )

        self.assertEqual(
            firecrawl.credential_for(RetrievalProvider.FIRECRAWL),
            "firecrawl-key",
        )
        self.assertEqual(
            meta.credential_for(RetrievalProvider.META_AD_LIBRARY),
            "meta-token",
        )
        with self.assertRaisesRegex(ValueError, "META_ACCESS_TOKEN is required"):
            firecrawl.credential_for(RetrievalProvider.META_AD_LIBRARY)


if __name__ == "__main__":
    unittest.main()
