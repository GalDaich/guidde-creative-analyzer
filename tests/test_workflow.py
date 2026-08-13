import contextlib
import hashlib
import json
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import langsmith
from langsmith import get_current_run_tree
from pydantic import ValidationError

from guidde_creative_analyzer.creative import (
    CreativeBrief,
    EvidenceAnalysis,
    ShotPlan,
    VisualStyleAnalysis,
    WinnerAnalysis,
    WinnerEvidenceField,
)
from guidde_creative_analyzer.media import (
    VisualEvidenceImage,
    WinnerVisualEvidence,
)
from guidde_creative_analyzer.ranking import (
    CandidateAnnotation,
    CandidateAnnotationBatch,
    DimensionAnnotation,
    PrimaryAngle,
)
from guidde_creative_analyzer.registry import Competitor, resolve_page
from guidde_creative_analyzer.retrieval import (
    AdCandidate,
    CandidateProvenance,
    CreativeFormat,
    MediaKind,
    PageResolution,
    RequestProvenance,
    RetrievalResult,
)
from guidde_creative_analyzer.config import AppConfig, RunInput
from guidde_creative_analyzer.observability import langsmith_tracing_context
from guidde_creative_analyzer.workflow import WorkflowDependencies, run_workflow

RETRIEVED_AT = datetime(2026, 8, 13, 12, tzinfo=UTC)
PNG = b"\x89PNG\r\n\x1a\nmock-frame"


def candidate() -> AdCandidate:
    page = resolve_page(Competitor.SCRIBE)
    return AdCandidate(
        ad_id="ad-123",
        competitor=Competitor.SCRIBE,
        page_id=page.advertiser_page_ids[0],
        page_name="Scribe",
        creative_format=CreativeFormat.VIDEO,
        ad_delivery_start_time=RETRIEVED_AT - timedelta(days=20),
        ad_delivery_stop_time=None,
        days_running=20,
        bodies=("Turn a process into a guide.",),
        link_captions=("Learn more",),
        link_descriptions=(),
        link_titles=("Work faster",),
        publisher_platforms=("FACEBOOK",),
        provenance=CandidateProvenance(
            source_url="https://www.facebook.com/ads/library/?id=ad-123",
            retrieved_at=RETRIEVED_AT,
            country="US",
            lookback_days=30,
        ),
    )


def retrieval_result() -> RetrievalResult:
    item = candidate()
    page = resolve_page(item.competitor)
    return RetrievalResult(
        retrieved_at=RETRIEVED_AT,
        country="US",
        lookback_days=30,
        max_ads_per_competitor=10,
        page_resolutions=(
            PageResolution(
                competitor=item.competitor,
                page_id=item.page_id,
                public_url=page.advertiser_public_url,
            ),
        ),
        requests=(
            RequestProvenance(
                competitor=item.competitor,
                page_id=item.page_id,
                endpoint="https://graph.facebook.com/v25.0/ads_archive",
                country="US",
                platform="FACEBOOK",
                requested_limit=10,
                pages_fetched=1,
                raw_items_received=1,
            ),
        ),
        candidates=(item,),
        exclusions=(),
    )


def annotations() -> CandidateAnnotationBatch:
    dimension = DimensionAnnotation(score=75, rationale="Grounded in supplied copy.")
    return CandidateAnnotationBatch(
        annotations=(
            CandidateAnnotation(
                ad_id="ad-123",
                primary_angle=PrimaryAngle.SPEED_OR_EFFICIENCY,
                primary_angle_rationale="The supplied copy promises faster work.",
                hook_clarity=dimension,
                problem_promise_clarity=dimension,
                proof_credibility=dimension,
                cta_clarity=dimension,
            ),
        )
    )


def winner_analysis() -> WinnerAnalysis:
    observation = EvidenceAnalysis(
        observation="The supplied copy says a process becomes a guide.",
        interpretation="This frames documentation as a faster workflow.",
        evidence_fields=(WinnerEvidenceField.AD_COPY,),
    )
    shots = tuple(
        ShotPlan(
            shot_number=number,
            duration=f"{number} seconds",
            purpose=f"Purpose {number}",
            visual=f"Original Guidde visual {number}",
            on_screen_copy=f"Copy {number}",
            voiceover=f"Voiceover {number}",
            transition=f"Transition {number}",
            image_prompt=f"Landscape Guidde storyboard scene {number}",
        )
        for number in range(1, 6)
    )
    return WinnerAnalysis(
        evidence_ad_id="ad-123",
        evidence_source_url="https://www.facebook.com/ads/library/?id=ad-123",
        hook=observation,
        angle=observation,
        structure=observation,
        audience_and_pain=observation,
        promise_and_proof=observation,
        cta=observation,
        adaptation_for_guidde=observation,
        visual_style=VisualStyleAnalysis(
            source_visual_evidence="unavailable",
            observation=(
                "No source visual evidence is available in the retrieved "
                "structured fields."
            ),
            interpretation_limit="No source visual-style claim can be supported.",
            recommended_guidde_visual_style="Use original clean product UI scenes.",
        ),
        creative_brief=CreativeBrief(
            objective="Show how Guidde reduces documentation effort.",
            audience="Customer-facing product teams.",
            insight="Documentation is delayed when creation feels repetitive.",
            core_message="Capture once and share a useful guide.",
            promise="Create a guide with less repetitive work.",
            proof="Show an original product workflow from capture to guide.",
            tone="Practical and confident.",
            cta="Try Guidde.",
            format="Five-shot social video concept.",
            guardrails=("Do not invent performance statistics.",),
        ),
        shot_plans=shots,
    )


def source_visual_evidence() -> WinnerVisualEvidence:
    content = b"\x89PNG\r\n\x1a\nsource-creative"
    return WinnerVisualEvidence(
        status="available",
        attempted_asset_count=1,
        images=(
            VisualEvidenceImage(
                evidence_id="visual-01",
                source_media_kind=MediaKind.IMAGE,
                source_url="https://scontent-lax3-1.xx.fbcdn.net/source.png",
                source_position=1,
                mime_type="image/png",
                extension="png",
                byte_size=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
                content=content,
            ),
        ),
        limitations=(),
    )


def winner_analysis_with_visual() -> WinnerAnalysis:
    return winner_analysis().model_copy(
        update={
            "visual_style": VisualStyleAnalysis(
                source_visual_evidence="available",
                observation="The supplied image uses a centered product window.",
                evidence_image_ids=("visual-01",),
                interpretation_limit="This observation is limited to one image.",
                recommended_guidde_visual_style=(
                    "Use a Guidde-blue product demo composition."
                ),
            )
        }
    )


class WorkflowTests(unittest.TestCase):
    def test_graph_order_state_and_exactly_five_render_calls(self) -> None:
        events: list[str] = []
        progress_events: list[tuple[str, str]] = []

        def fetcher(run_input: RunInput) -> RetrievalResult:
            events.append("fetch")
            return retrieval_result()

        def annotator(candidates: tuple[AdCandidate, ...]) -> CandidateAnnotationBatch:
            events.append("annotate")
            self.assertEqual([item.ad_id for item in candidates], ["ad-123"])
            return annotations()

        def analyst(ad: AdCandidate, ranked, visual_evidence) -> WinnerAnalysis:
            events.append("analyze")
            self.assertEqual(ad.ad_id, ranked.ad_id)
            self.assertEqual(visual_evidence.status, "unavailable")
            return winner_analysis()

        def renderer(shot: ShotPlan) -> bytes:
            events.append(f"image-{shot.shot_number}")
            return PNG

        with tempfile.TemporaryDirectory() as temporary_directory:
            result = run_workflow(
                RunInput(
                    competitors=["Scribe"],
                    lookback_days=30,
                    provider="meta_ad_library",
                ),
                WorkflowDependencies(
                    fetcher=fetcher,
                    annotator=annotator,
                    analyst=analyst,
                    image_renderer=renderer,
                    artifacts_root=Path(temporary_directory),
                    text_model="gpt-5.6-terra",
                ),
                run_id="graph-order",
                progress=lambda node, status: progress_events.append((node, status)),
            )

        self.assertEqual(
            result["node_history"],
            [
                "validate_input",
                "fetch_ads",
                "annotate_and_rank",
                "analyze_winner",
                "render_and_write",
            ],
        )
        self.assertEqual(events[:3], ["fetch", "annotate", "analyze"])
        self.assertCountEqual(
            events[3:],
            ["image-1", "image-2", "image-3", "image-4", "image-5"],
        )
        self.assertTrue(result["storyboard_complete"])
        self.assertEqual(len(result["analysis"].shot_plans), 5)
        self.assertEqual(len(result["image_results"]), 5)
        self.assertEqual(
            progress_events,
            [
                ("validate_input", "started"),
                ("validate_input", "completed"),
                ("fetch_ads", "started"),
                ("fetch_ads", "completed"),
                ("annotate_and_rank", "started"),
                ("annotate_and_rank", "completed"),
                ("analyze_winner", "started"),
                ("analyze_winner", "completed"),
                ("render_and_write", "started"),
                ("render_and_write", "completed"),
            ],
        )

    def test_five_storyboard_renderers_run_concurrently_in_shot_order(self) -> None:
        all_workers_started = threading.Barrier(5)
        worker_ids: set[int] = set()
        worker_ids_lock = threading.Lock()

        def renderer(shot: ShotPlan) -> bytes:
            with worker_ids_lock:
                worker_ids.add(threading.get_ident())
            all_workers_started.wait(timeout=2)
            return PNG + bytes([shot.shot_number])

        with tempfile.TemporaryDirectory() as temporary_directory:
            result = run_workflow(
                RunInput(
                    competitors=["Scribe"],
                    lookback_days=30,
                    provider="meta_ad_library",
                ),
                WorkflowDependencies(
                    fetcher=lambda run_input: retrieval_result(),
                    annotator=lambda candidates: annotations(),
                    analyst=lambda ad, ranked, visual_evidence: winner_analysis(),
                    image_renderer=renderer,
                    artifacts_root=Path(temporary_directory),
                    text_model="gpt-5.6-terra",
                ),
                run_id="parallel-images",
            )

        self.assertTrue(result["storyboard_complete"])
        self.assertEqual(len(worker_ids), 5)
        self.assertEqual(
            [item.shot_number for item in result["image_results"]],
            [1, 2, 3, 4, 5],
        )
        self.assertEqual(
            [result["image_bytes"][number][-1] for number in range(1, 6)],
            [1, 2, 3, 4, 5],
        )

    def test_parallel_image_spans_inherit_render_and_write_parent(self) -> None:
        all_workers_started = threading.Barrier(5)
        observed: list[tuple[str, object, object]] = []
        observed_lock = threading.Lock()

        def renderer(shot: ShotPlan) -> bytes:
            all_workers_started.wait(timeout=2)
            parent = get_current_run_tree()
            with langsmith.trace(
                "GPT Image 2",
                run_type="llm",
                inputs={"shot_number": shot.shot_number},
            ) as child:
                assert parent is not None
                with observed_lock:
                    observed.append((parent.name, parent.id, child.parent_run_id))
            return PNG

        with tempfile.TemporaryDirectory() as temporary_directory:
            with langsmith.tracing_context(
                enabled=True,
                client=Mock(),
                project_name="guidde-test",
            ):
                result = run_workflow(
                    RunInput(
                        competitors=["Scribe"],
                        lookback_days=30,
                        provider="meta_ad_library",
                    ),
                    WorkflowDependencies(
                        fetcher=lambda run_input: retrieval_result(),
                        annotator=lambda candidates: annotations(),
                        analyst=lambda ad, ranked, visual_evidence: winner_analysis(),
                        image_renderer=renderer,
                        artifacts_root=Path(temporary_directory),
                        text_model="gpt-5.6-terra",
                    ),
                    run_id="parallel-image-traces",
                )

        self.assertTrue(result["storyboard_complete"])
        self.assertEqual(len(observed), 5)
        for parent_name, parent_id, child_parent_id in observed:
            self.assertEqual(parent_name, "render_and_write")
            self.assertEqual(child_parent_id, parent_id)

    def test_exact_five_shot_schema_rejects_four(self) -> None:
        payload = winner_analysis().model_dump()
        payload["shot_plans"] = payload["shot_plans"][:4]

        with self.assertRaisesRegex(ValidationError, "at least 5 items"):
            WinnerAnalysis.model_validate(payload)

    def test_artifacts_include_provenance_models_and_required_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            result = run_workflow(
                RunInput(
                    competitors=["Scribe"],
                    lookback_days=30,
                    provider="meta_ad_library",
                ),
                WorkflowDependencies(
                    fetcher=lambda run_input: retrieval_result(),
                    annotator=lambda candidates: annotations(),
                    analyst=lambda ad, ranked, visual_evidence: winner_analysis(),
                    image_renderer=lambda shot: PNG,
                    artifacts_root=root,
                    text_model="gpt-5.6-terra",
                ),
                run_id="artifact-check",
            )
            artifact_directory = Path(result["artifact_directory"])
            files = sorted(
                str(path.relative_to(artifact_directory))
                for path in artifact_directory.rglob("*")
                if path.is_file()
            )
            self.assertEqual(
                files,
                [
                    "creative-brief.md",
                    "images/shot-01.png",
                    "images/shot-02.png",
                    "images/shot-03.png",
                    "images/shot-04.png",
                    "images/shot-05.png",
                    "ranking.json",
                    "run.json",
                    "storyboard.md",
                    "winning-ad.md",
                ],
            )
            run_payload = json.loads((artifact_directory / "run.json").read_text())
            ranking_payload = json.loads(
                (artifact_directory / "ranking.json").read_text()
            )
            winning_ad = (artifact_directory / "winning-ad.md").read_text()
            storyboard = (artifact_directory / "storyboard.md").read_text()

        self.assertEqual(run_payload["status"], "complete")
        self.assertTrue(run_payload["storyboard_complete"])
        self.assertEqual(run_payload["retrieval"]["country"], "US")
        self.assertEqual(run_payload["retrieval"]["lookback_days"], 30)
        self.assertEqual(run_payload["retrieval"]["provider"], "meta_ad_library")
        self.assertEqual(run_payload["winner"]["ad_id"], "ad-123")
        self.assertEqual(run_payload["winner"]["page_id"], candidate().page_id)
        self.assertEqual(
            run_payload["models"],
            {
                "candidate_annotation": "gpt-5.6-terra",
                "winner_analysis": "gpt-5.6-terra",
                "storyboard_images": "gpt-image-2",
            },
        )
        self.assertEqual(
            run_payload["guidde_brand_context"]["context_id"],
            "guidde-website-2026-08-13",
        )
        self.assertEqual(
            run_payload["guidde_brand_context"]["reviewed_at"],
            "2026-08-13",
        )
        self.assertEqual(len(run_payload["guidde_brand_context"]["sources"]), 7)
        self.assertEqual(ranking_payload["annotation_model_id"], "gpt-5.6-terra")
        self.assertEqual(ranking_payload["candidates"][0]["creative_format"], "video")
        self.assertEqual(
            ranking_payload["candidates"][0]["provenance"]["retrieved_at"],
            RETRIEVED_AT.isoformat().replace("+00:00", "Z"),
        )
        self.assertEqual(
            ranking_payload["candidates"][0]["source_url"],
            "https://www.facebook.com/ads/library/?id=ad-123",
        )
        self.assertIn("Highest-scoring observed proxy", winning_ad)
        self.assertIn("Source visual evidence:** unavailable", winning_ad)
        self.assertIn("**Observation:**", winning_ad)
        self.assertIn("**Interpretation:**", winning_ad)
        self.assertIn("complete (5 of 5 frames rendered)", storyboard)
        self.assertEqual(storyboard.count("## Shot "), 5)

    def test_source_visual_evidence_is_saved_hashed_and_linked(self) -> None:
        evidence = source_visual_evidence()
        with tempfile.TemporaryDirectory() as temporary_directory:
            result = run_workflow(
                RunInput(
                    competitors=["Scribe"],
                    lookback_days=30,
                    provider="meta_ad_library",
                ),
                WorkflowDependencies(
                    fetcher=lambda run_input: retrieval_result(),
                    annotator=lambda candidates: annotations(),
                    analyst=lambda ad, ranked, visual_evidence: (
                        winner_analysis_with_visual()
                    ),
                    visual_evidence_loader=lambda ad: evidence,
                    image_renderer=lambda shot: PNG,
                    artifacts_root=Path(temporary_directory),
                    text_model="gpt-5.6-terra",
                ),
                run_id="source-visual-check",
            )
            artifact_directory = Path(result["artifact_directory"])
            source_path = artifact_directory / "source-media/visual-01.png"
            run_payload = json.loads((artifact_directory / "run.json").read_text())
            winning_ad = (artifact_directory / "winning-ad.md").read_text()

            self.assertEqual(source_path.read_bytes(), evidence.images[0].content)

        visual_payload = run_payload["winner_visual_evidence"]
        self.assertEqual(visual_payload["status"], "available")
        self.assertEqual(
            visual_payload["images"][0]["sha256"], evidence.images[0].sha256
        )
        self.assertEqual(
            visual_payload["images"][0]["filename"],
            "source-media/visual-01.png",
        )
        self.assertEqual(
            run_payload["artifacts"]["source_media_directory"], "source-media"
        )
        self.assertIn("source-media/visual-01.png", winning_ad)
        self.assertIn("Evidence image IDs:** visual-01", winning_ad)

    def test_partial_image_failure_is_preserved_and_all_shots_are_attempted(self) -> None:
        attempted: list[int] = []

        def renderer(shot: ShotPlan) -> bytes:
            attempted.append(shot.shot_number)
            if shot.shot_number == 3:
                raise RuntimeError("mock image provider failure")
            return PNG

        with tempfile.TemporaryDirectory() as temporary_directory:
            result = run_workflow(
                RunInput(
                    competitors=["Scribe"],
                    lookback_days=30,
                    provider="meta_ad_library",
                ),
                WorkflowDependencies(
                    fetcher=lambda run_input: retrieval_result(),
                    annotator=lambda candidates: annotations(),
                    analyst=lambda ad, ranked, visual_evidence: winner_analysis(),
                    image_renderer=renderer,
                    artifacts_root=Path(temporary_directory),
                    text_model="gpt-5.6-terra",
                ),
                run_id="partial-images",
            )
            artifact_directory = Path(result["artifact_directory"])
            run_payload = json.loads((artifact_directory / "run.json").read_text())
            storyboard = (artifact_directory / "storyboard.md").read_text()

            self.assertFalse((artifact_directory / "images/shot-03.png").exists())
            self.assertTrue((artifact_directory / "images/shot-05.png").exists())

        self.assertCountEqual(attempted, [1, 2, 3, 4, 5])
        self.assertEqual(
            [item.shot_number for item in result["image_results"]],
            [1, 2, 3, 4, 5],
        )
        self.assertFalse(result["storyboard_complete"])
        self.assertEqual(run_payload["status"], "partial")
        self.assertFalse(run_payload["storyboard_complete"])
        failed = next(
            item for item in run_payload["image_results"] if item["shot_number"] == 3
        )
        self.assertEqual(failed["status"], "failed")
        self.assertIn("mock image provider failure", failed["error"])
        self.assertIn("incomplete (4 of 5 frames rendered)", storyboard)
        self.assertNotIn("complete (5 of 5 frames rendered)", storyboard)

    def test_tracing_setting_does_not_change_workflow_state_or_artifacts(self) -> None:
        disabled_config = AppConfig(
            _env_file=None,
            meta_access_token="fake-meta-token",
            openai_api_key="fake-openai-key",
            openai_text_model="gpt-5.6-terra",
            langsmith_tracing=False,
            langsmith_api_key=None,
        )
        enabled_config = AppConfig(
            _env_file=None,
            meta_access_token="fake-meta-token",
            openai_api_key="fake-openai-key",
            openai_text_model="gpt-5.6-terra",
            langsmith_tracing=True,
            langsmith_api_key="fake-langsmith-key",
            langsmith_project="guidde-test",
        )

        def execute(root: Path, config: AppConfig):
            dependencies = WorkflowDependencies(
                fetcher=lambda run_input: retrieval_result(),
                annotator=lambda candidates: annotations(),
                analyst=lambda ad, ranked, visual_evidence: winner_analysis(),
                image_renderer=lambda shot: PNG,
                artifacts_root=root,
                text_model="gpt-5.6-terra",
            )
            with langsmith_tracing_context(config):
                return run_workflow(
                    RunInput(
                        competitors=["Scribe"],
                        lookback_days=30,
                        provider="meta_ad_library",
                    ),
                    dependencies,
                    run_id="trace-parity",
                )

        def artifact_snapshot(directory: Path) -> dict[str, bytes]:
            return {
                str(path.relative_to(directory)): path.read_bytes()
                for path in directory.rglob("*")
                if path.is_file()
            }

        with (
            tempfile.TemporaryDirectory() as disabled_directory,
            tempfile.TemporaryDirectory() as enabled_directory,
            patch(
                "guidde_creative_analyzer.observability.langsmith.Client"
            ),
            patch(
                "guidde_creative_analyzer.observability.langsmith.tracing_context",
                return_value=contextlib.nullcontext(),
            ),
        ):
            disabled_result = execute(Path(disabled_directory), disabled_config)
            enabled_result = execute(Path(enabled_directory), enabled_config)
            disabled_artifacts = artifact_snapshot(
                Path(disabled_result["artifact_directory"])
            )
            enabled_artifacts = artifact_snapshot(
                Path(enabled_result["artifact_directory"])
            )

        disabled_state = {
            key: value
            for key, value in disabled_result.items()
            if key != "artifact_directory"
        }
        enabled_state = {
            key: value
            for key, value in enabled_result.items()
            if key != "artifact_directory"
        }
        self.assertEqual(enabled_state, disabled_state)
        self.assertEqual(enabled_artifacts, disabled_artifacts)


if __name__ == "__main__":
    unittest.main()
