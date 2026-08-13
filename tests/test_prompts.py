import unittest

from guidde_creative_analyzer.creative import (
    ShotPlan,
    _storyboard_image_prompt,
    _WINNER_ANALYSIS_INSTRUCTIONS,
)
from guidde_creative_analyzer.ranking import _ANNOTATION_INSTRUCTIONS


class PromptContractTests(unittest.TestCase):
    def test_annotation_prompt_defines_evidence_angle_and_score_contracts(self) -> None:
        prompt = _ANNOTATION_INSTRUCTIONS

        self.assertIn("Evaluate only the supplied text fields", prompt)
        self.assertIn("preserve input order", prompt)
        self.assertIn("single dominant buyer-facing outcome", prompt)
        for angle in (
            "speed_or_efficiency",
            "simplification_or_automation",
            "documentation_or_knowledge_sharing",
            "onboarding_or_product_adoption",
            "collaboration_or_async_work",
            "education_or_support",
            "proof_or_standardization",
            "other",
        ):
            self.assertIn(angle, prompt)
        for anchor in ("0 =", "25 =", "50 =", "75 =", "100 ="):
            self.assertIn(anchor, prompt)
        self.assertIn('A generic "Learn more"', prompt)
        self.assertIn("A bare claim or product feature is not strong proof", prompt)
        self.assertIn("no rationale claims access to visuals", prompt)

    def test_winner_prompt_requires_one_strategy_and_one_causal_story(self) -> None:
        prompt = _WINNER_ANALYSIS_INSTRUCTIONS

        self.assertIn("senior performance-creative strategist", prompt)
        self.assertIn("Evidence hierarchy", prompt)
        self.assertIn("the only source visuals you", prompt)
        self.assertIn("one priority audience and job", prompt)
        self.assertIn("one supported Guidde mechanism", prompt)
        self.assertIn("one visible product-demonstration proof plan", prompt)
        self.assertIn("one causal 15–20 second story", prompt)
        self.assertIn("3–8 words", prompt)
        self.assertIn("rather than repeat on-screen copy", prompt)
        self.assertIn("must not request numbers", prompt)
        self.assertIn("unlabeled progress dots", prompt)
        self.assertIn("genuinely empty canvas", prompt)
        self.assertIn("do not request red, purple, pink, peach", prompt)
        self.assertIn("silently verify", prompt)

    def test_image_prompt_is_a_text_free_guidde_visual_plate(self) -> None:
        shot = ShotPlan(
            shot_number=5,
            duration="0:14–0:18",
            purpose="Land one credible outcome.",
            visual="A finished schematic video guide beside empty negative space.",
            on_screen_copy="DO NOT LEAK THIS COPY",
            voiceover="DO NOT LEAK THIS VOICEOVER",
            transition="Hold on the end card.",
            image_prompt=(
                "Finished schematic guide, dominant focal area on the lower right, "
                "empty upper-left negative space."
            ),
        )

        prompt = _storyboard_image_prompt(shot)

        self.assertIn("# Deliverable", prompt)
        self.assertIn("# Communication goal", prompt)
        self.assertIn("# Scene and action", prompt)
        self.assertIn("# Brand and series art direction", prompt)
        self.assertIn("# Composition", prompt)
        self.assertIn("# Hard constraints", prompt)
        self.assertIn(shot.purpose, prompt)
        self.assertIn(shot.visual, prompt)
        self.assertIn(shot.image_prompt, prompt)
        self.assertNotIn(shot.on_screen_copy, prompt)
        self.assertNotIn(shot.voiceover, prompt)
        self.assertIn("Guidde blue #0062FF", prompt)
        self.assertIn("Guidde yellow #F8C521", prompt)
        self.assertNotIn("headline and high-contrast text", prompt)
        for excluded_color in ("#CB0000", "#9377F0", "#F859C1", "#F98665"):
            self.assertNotIn(excluded_color, prompt)
        self.assertIn("black placeholder bars", prompt)
        self.assertIn("genuinely empty negative space", prompt)
        self.assertIn("fabricate the guidde logo", prompt.casefold())


if __name__ == "__main__":
    unittest.main()
