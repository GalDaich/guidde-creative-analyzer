from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass
from datetime import UTC, datetime
from operator import add
from pathlib import Path
from typing import Annotated, Literal, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict

from guidde_creative_analyzer.artifacts import validate_run_id, write_run_artifacts
from guidde_creative_analyzer.config import RunInput
from guidde_creative_analyzer.creative import (
    IMAGE_MODEL,
    ImageRenderer,
    WinnerAnalysis,
    WinnerAnalyst,
)
from guidde_creative_analyzer.media import (
    WinnerVisualEvidence,
    load_winner_visual_evidence,
)
from guidde_creative_analyzer.ranking import (
    CandidateAnnotator,
    RankedCandidate,
    RankingResult,
    annotate_and_rank_candidates,
)
from guidde_creative_analyzer.retrieval import AdCandidate, RetrievalResult

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

AdFetcher = Callable[[RunInput], RetrievalResult]
VisualEvidenceLoader = Callable[[AdCandidate], WinnerVisualEvidence]
ProgressReporter = Callable[[str, Literal["started", "completed", "failed"]], None]


class StoryboardImageResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    shot_number: int
    model_id: Literal["gpt-image-2"]
    status: Literal["rendered", "failed"]
    filename: str | None = None
    error: str | None = None


class WorkflowState(TypedDict, total=False):
    run_id: str
    run_input: RunInput
    retrieval: RetrievalResult
    ranking: RankingResult
    winner: AdCandidate
    ranked_winner: RankedCandidate
    winner_visual_evidence: WinnerVisualEvidence
    analysis: WinnerAnalysis
    image_results: tuple[StoryboardImageResult, ...]
    image_bytes: dict[int, bytes]
    storyboard_complete: bool
    artifact_directory: str
    node_history: Annotated[list[str], add]


@dataclass(frozen=True)
class WorkflowDependencies:
    fetcher: AdFetcher
    annotator: CandidateAnnotator
    analyst: WinnerAnalyst
    image_renderer: ImageRenderer
    artifacts_root: Path
    text_model: str
    visual_evidence_loader: VisualEvidenceLoader = load_winner_visual_evidence
    image_model: str = IMAGE_MODEL


def build_workflow(dependencies: WorkflowDependencies):
    """Build the fixed, in-memory LangGraph."""

    def validate_input_node(state: WorkflowState) -> dict[str, object]:
        run_input = RunInput.model_validate(state["run_input"])
        validate_run_id(state["run_id"])
        if not dependencies.text_model.strip():
            raise ValueError("OPENAI_TEXT_MODEL must be configured")
        if dependencies.image_model != IMAGE_MODEL:
            raise ValueError(f"image model must be {IMAGE_MODEL}")
        return {"run_input": run_input, "node_history": ["validate_input"]}

    def fetch_ads_node(state: WorkflowState) -> dict[str, object]:
        run_input = state["run_input"]
        retrieval = dependencies.fetcher(run_input)
        _validate_retrieval_scope(run_input, retrieval)
        return {"retrieval": retrieval, "node_history": ["fetch_ads"]}

    def annotate_and_rank_node(state: WorkflowState) -> dict[str, object]:
        retrieval = state["retrieval"]
        ranking = annotate_and_rank_candidates(
            retrieval.candidates,
            lookback_days=state["run_input"].lookback_days,
            annotator=dependencies.annotator,
        )
        return {"ranking": ranking, "node_history": ["annotate_and_rank"]}

    def analyze_winner_node(state: WorkflowState) -> dict[str, object]:
        winner_ad_id = state["ranking"].winner_ad_id
        if winner_ad_id is None:
            raise ValueError("No eligible ads were available for winner analysis")
        winner = next(
            item for item in state["retrieval"].candidates if item.ad_id == winner_ad_id
        )
        ranked_winner = next(
            item for item in state["ranking"].candidates if item.ad_id == winner_ad_id
        )
        visual_evidence = dependencies.visual_evidence_loader(winner)
        analysis = dependencies.analyst(winner, ranked_winner, visual_evidence)
        if analysis.evidence_ad_id != winner.ad_id:
            raise ValueError("winner analysis returned an unexpected evidence ad ID")
        if analysis.evidence_source_url != winner.provenance.source_url:
            raise ValueError("winner analysis returned an unexpected evidence source URL")
        return {
            "winner": winner,
            "ranked_winner": ranked_winner,
            "winner_visual_evidence": visual_evidence,
            "analysis": analysis,
            "node_history": ["analyze_winner"],
        }

    def render_and_write_node(state: WorkflowState) -> dict[str, object]:
        image_results: list[StoryboardImageResult] = []
        image_bytes: dict[int, bytes] = {}
        shots = state["analysis"].shot_plans
        with ThreadPoolExecutor(
            max_workers=len(shots),
            thread_name_prefix="guidde-image",
        ) as executor:
            render_futures = tuple(
                executor.submit(
                    copy_context().run,
                    dependencies.image_renderer,
                    shot,
                )
                for shot in shots
            )

        for shot, render_future in zip(shots, render_futures, strict=True):
            filename = f"images/shot-{shot.shot_number:02d}.png"
            try:
                content = render_future.result()
                if not content.startswith(PNG_SIGNATURE):
                    raise ValueError("renderer output is not a PNG image")
            except Exception as error:  # Each shot is an independent required output.
                image_results.append(
                    StoryboardImageResult(
                        shot_number=shot.shot_number,
                        model_id=IMAGE_MODEL,
                        status="failed",
                        error=_safe_error(error),
                    )
                )
                continue
            image_bytes[shot.shot_number] = content
            image_results.append(
                StoryboardImageResult(
                    shot_number=shot.shot_number,
                    model_id=IMAGE_MODEL,
                    status="rendered",
                    filename=filename,
                )
            )
        serialized_results = tuple(
            item.model_dump(mode="json") for item in image_results
        )
        node_history = (*state.get("node_history", []), "render_and_write")
        path = write_run_artifacts(
            artifacts_root=dependencies.artifacts_root,
            run_id=state["run_id"],
            run_input=state["run_input"],
            retrieval=state["retrieval"],
            ranking=state["ranking"],
            winner=state["winner"],
            ranked_winner=state["ranked_winner"],
            visual_evidence=state["winner_visual_evidence"],
            analysis=state["analysis"],
            image_results=serialized_results,
            image_bytes=image_bytes,
            text_model=dependencies.text_model,
            image_model=dependencies.image_model,
            node_history=node_history,
        )
        return {
            "image_results": tuple(image_results),
            "image_bytes": image_bytes,
            "storyboard_complete": len(image_bytes) == 5,
            "artifact_directory": str(path),
            "node_history": ["render_and_write"],
        }

    graph = StateGraph(WorkflowState)
    graph.add_node("validate_input", validate_input_node)
    graph.add_node("fetch_ads", fetch_ads_node)
    graph.add_node("annotate_and_rank", annotate_and_rank_node)
    graph.add_node("analyze_winner", analyze_winner_node)
    graph.add_node("render_and_write", render_and_write_node)
    graph.add_edge(START, "validate_input")
    graph.add_edge("validate_input", "fetch_ads")
    graph.add_edge("fetch_ads", "annotate_and_rank")
    graph.add_edge("annotate_and_rank", "analyze_winner")
    graph.add_edge("analyze_winner", "render_and_write")
    graph.add_edge("render_and_write", END)
    return graph.compile()


def run_workflow(
    run_input: RunInput,
    dependencies: WorkflowDependencies,
    *,
    run_id: str | None = None,
    progress: ProgressReporter | None = None,
) -> WorkflowState:
    resolved_run_id = run_id or _new_run_id()
    workflow = build_workflow(dependencies)
    initial_state: WorkflowState = {
        "run_id": resolved_run_id,
        "run_input": run_input,
        "node_history": [],
    }
    graph_config = {
        "run_name": "guidde-creative-analyzer",
        "tags": ["guidde-creative-analyzer", "fixed-workflow"],
        "metadata": {
            "run_id": resolved_run_id,
            "competitors": [item.value for item in run_input.competitors],
            "country": run_input.country,
            "lookback_days": run_input.lookback_days,
            "provider": run_input.provider.value,
            "text_model": dependencies.text_model,
            "image_model": dependencies.image_model,
        },
    }
    if progress is None:
        return workflow.invoke(initial_state, graph_config)

    final_state: WorkflowState | None = None
    for event in workflow.stream(
        initial_state,
        graph_config,
        stream_mode=("tasks", "values"),
        version="v2",
    ):
        if event["type"] == "values":
            final_state = event["data"]
            continue
        if event["type"] != "tasks":
            continue

        task = event["data"]
        if "result" not in task:
            progress(task["name"], "started")
        elif task["error"] is None:
            progress(task["name"], "completed")
        else:
            progress(task["name"], "failed")

    if final_state is None:
        raise RuntimeError("workflow finished without returning state")
    return final_state


def _validate_retrieval_scope(
    run_input: RunInput,
    retrieval: RetrievalResult,
) -> None:
    if retrieval.provider != run_input.provider:
        raise ValueError("retrieval provider does not match run input")
    if retrieval.country != run_input.country:
        raise ValueError("retrieval country does not match run input")
    if retrieval.lookback_days != run_input.lookback_days:
        raise ValueError("retrieval lookback does not match run input")
    if retrieval.max_ads_per_competitor != run_input.max_ads_per_competitor:
        raise ValueError("retrieval limit does not match run input")
    requested = set(run_input.competitors)
    if any(candidate.competitor not in requested for candidate in retrieval.candidates):
        raise ValueError("retrieval returned a candidate outside the requested competitors")


def _safe_error(error: Exception) -> str:
    message = " ".join(str(error).split())[:300]
    return f"{error.__class__.__name__}: {message}" if message else error.__class__.__name__


def _new_run_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}-{uuid4().hex[:8]}"
