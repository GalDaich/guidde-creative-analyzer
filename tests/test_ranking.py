import unittest
from datetime import UTC, datetime, timedelta

from guidde_creative_analyzer.ranking import (
    CandidateAnnotation,
    CandidateAnnotationBatch,
    DimensionAnnotation,
    PrimaryAngle,
    annotate_and_rank_candidates,
)
from guidde_creative_analyzer.registry import Competitor, resolve_page
from guidde_creative_analyzer.retrieval import (
    AdCandidate,
    CandidateProvenance,
    CreativeFormat,
)

RETRIEVED_AT = datetime(2026, 8, 13, 12, tzinfo=UTC)


def candidate(ad_id: str, competitor: Competitor, days_running: int) -> AdCandidate:
    page = resolve_page(competitor)
    return AdCandidate(
        ad_id=ad_id,
        competitor=competitor,
        page_id=page.advertiser_page_ids[0],
        page_name=competitor.value,
        creative_format=CreativeFormat.IMAGE,
        ad_delivery_start_time=RETRIEVED_AT - timedelta(days=days_running),
        ad_delivery_stop_time=None,
        days_running=days_running,
        bodies=(f"Body for {ad_id}",),
        link_captions=(),
        link_descriptions=(),
        link_titles=(),
        publisher_platforms=("FACEBOOK",),
        provenance=CandidateProvenance(
            source_url=f"https://www.facebook.com/ads/library/?id={ad_id}",
            retrieved_at=RETRIEVED_AT,
            country="US",
            lookback_days=None,
        ),
    )


def annotation(
    ad_id: str,
    *,
    angle: PrimaryAngle = PrimaryAngle.SPEED_OR_EFFICIENCY,
    strength_scores: tuple[int, int, int, int] = (50, 50, 50, 50),
) -> CandidateAnnotation:
    dimensions = [
        DimensionAnnotation(score=score, rationale=f"Grounded rationale {index}")
        for index, score in enumerate(strength_scores, start=1)
    ]
    return CandidateAnnotation(
        ad_id=ad_id,
        primary_angle=angle,
        primary_angle_rationale="The supplied copy emphasizes this angle.",
        hook_clarity=dimensions[0],
        problem_promise_clarity=dimensions[1],
        proof_credibility=dimensions[2],
        cta_clarity=dimensions[3],
    )


def fake_annotator(
    *annotations: CandidateAnnotation,
):
    def annotate(candidates: tuple[AdCandidate, ...]) -> CandidateAnnotationBatch:
        return CandidateAnnotationBatch(annotations=annotations)

    return annotate


class CandidateRankingTests(unittest.TestCase):
    def test_ties_use_days_running_then_lexicographically_smaller_ad_id(self) -> None:
        candidates = (
            candidate("c", Competitor.SCRIBE, 20),
            candidate("a", Competitor.LOOM, 10),
            candidate("b", Competitor.CAMTASIA, 20),
        )
        annotations = (
            annotation("a", strength_scores=(27, 27, 28, 28)),
            annotation("b", strength_scores=(0, 0, 0, 0)),
            annotation("c", strength_scores=(0, 0, 0, 0)),
        )

        result = annotate_and_rank_candidates(
            candidates,
            lookback_days=100,
            annotator=fake_annotator(*annotations),
        )

        self.assertEqual([item.ad_id for item in result.candidates], ["b", "c", "a"])
        self.assertEqual(result.winner_ad_id, "b")
        self.assertEqual(
            result.tie_break_outcome,
            "Final-score and days_running tie resolved by smaller ad ID.",
        )

    def test_angle_recurrence_counts_distinct_competitors_not_ad_volume(self) -> None:
        candidates = (
            candidate("scribe-1", Competitor.SCRIBE, 10),
            candidate("scribe-2", Competitor.SCRIBE, 10),
            candidate("loom-1", Competitor.LOOM, 10),
            candidate("camtasia-1", Competitor.CAMTASIA, 10),
        )
        annotations = (
            annotation("scribe-1"),
            annotation("scribe-2"),
            annotation("loom-1"),
            annotation(
                "camtasia-1",
                angle=PrimaryAngle.EDUCATION_OR_SUPPORT,
            ),
        )

        calls: list[tuple[str, ...]] = []

        def annotator(batch: tuple[AdCandidate, ...]) -> CandidateAnnotationBatch:
            calls.append(tuple(item.ad_id for item in batch))
            return CandidateAnnotationBatch(annotations=annotations)

        result = annotate_and_rank_candidates(
            candidates,
            lookback_days=10,
            annotator=annotator,
        )
        scores = {
            item.ad_id: item.angle_recurrence_score for item in result.candidates
        }

        self.assertAlmostEqual(scores["scribe-1"], 2 / 3)
        self.assertAlmostEqual(scores["scribe-2"], 2 / 3)
        self.assertAlmostEqual(scores["loom-1"], 2 / 3)
        self.assertAlmostEqual(scores["camtasia-1"], 1 / 3)
        self.assertEqual(
            calls,
            [("scribe-1", "scribe-2", "loom-1", "camtasia-1")],
        )

    def test_no_lookback_normalizes_longevity_and_applies_55_25_20(self) -> None:
        candidates = (
            candidate("shorter", Competitor.SCRIBE, 5),
            candidate("longer", Competitor.LOOM, 10),
        )

        result = annotate_and_rank_candidates(
            candidates,
            lookback_days=None,
            annotator=fake_annotator(annotation("shorter"), annotation("longer")),
        )
        ranked_by_id = {item.ad_id: item for item in result.candidates}

        self.assertEqual(ranked_by_id["shorter"].longevity_score, 0.5)
        self.assertEqual(ranked_by_id["longer"].longevity_score, 1.0)
        self.assertEqual(result.applied_weights.longevity, 0.55)
        self.assertEqual(result.applied_weights.angle_recurrence, 0.25)
        self.assertEqual(result.applied_weights.creative_strength, 0.20)
        self.assertAlmostEqual(ranked_by_id["shorter"].final_score, 0.625)
        self.assertAlmostEqual(ranked_by_id["longer"].final_score, 0.9)

    def test_one_competitor_renormalizes_weights_and_limits_confidence(self) -> None:
        item = candidate("only", Competitor.SCRIBE, 5)

        result = annotate_and_rank_candidates(
            (item,),
            lookback_days=10,
            annotator=fake_annotator(
                annotation("only", strength_scores=(100, 100, 100, 100))
            ),
        )

        ranked = result.candidates[0]
        self.assertIsNone(ranked.angle_recurrence_score)
        self.assertAlmostEqual(result.applied_weights.longevity, 0.55 / 0.75)
        self.assertEqual(result.applied_weights.angle_recurrence, 0)
        self.assertAlmostEqual(result.applied_weights.creative_strength, 0.20 / 0.75)
        self.assertAlmostEqual(
            ranked.final_score,
            (0.55 / 0.75) * 0.5 + (0.20 / 0.75),
        )
        self.assertEqual(result.confidence, "limited")
        self.assertIn("unavailable", result.confidence_limitations[0])

    def test_missing_annotation_is_rejected(self) -> None:
        candidates = (
            candidate("one", Competitor.SCRIBE, 10),
            candidate("two", Competitor.LOOM, 10),
        )

        with self.assertRaisesRegex(ValueError, "missing ad IDs: two"):
            annotate_and_rank_candidates(
                candidates,
                lookback_days=None,
                annotator=fake_annotator(annotation("one")),
            )

    def test_duplicate_annotation_is_rejected(self) -> None:
        candidates = (candidate("one", Competitor.SCRIBE, 10),)

        with self.assertRaisesRegex(ValueError, "duplicate ad IDs: one"):
            annotate_and_rank_candidates(
                candidates,
                lookback_days=None,
                annotator=fake_annotator(annotation("one"), annotation("one")),
            )

    def test_empty_candidates_skip_annotation(self) -> None:
        calls = 0

        def annotator(candidates: tuple[AdCandidate, ...]) -> CandidateAnnotationBatch:
            nonlocal calls
            calls += 1
            return CandidateAnnotationBatch(annotations=())

        result = annotate_and_rank_candidates(
            (), lookback_days=None, annotator=annotator
        )

        self.assertEqual(calls, 0)
        self.assertEqual(result.candidates, ())
        self.assertIsNone(result.winner_ad_id)
        self.assertEqual(result.confidence, "unavailable")

    def test_more_than_40_candidates_are_rejected_before_annotation(self) -> None:
        candidates = tuple(
            candidate(str(index), Competitor.SCRIBE, 1) for index in range(41)
        )

        with self.assertRaisesRegex(ValueError, "at most 40"):
            annotate_and_rank_candidates(
                candidates,
                lookback_days=None,
                annotator=lambda batch: self.fail("annotator must not be called"),
            )


if __name__ == "__main__":
    unittest.main()
