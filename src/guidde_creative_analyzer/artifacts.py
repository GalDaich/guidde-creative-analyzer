from __future__ import annotations

import json
import re
from pathlib import Path

from guidde_creative_analyzer.brand import GUIDDE_BRAND_CONTEXT
from guidde_creative_analyzer.config import RunInput
from guidde_creative_analyzer.creative import WinnerAnalysis
from guidde_creative_analyzer.media import WinnerVisualEvidence
from guidde_creative_analyzer.ranking import RankedCandidate, RankingResult
from guidde_creative_analyzer.retrieval import AdCandidate, RetrievalResult

PROXY_STATEMENT = (
    "Highest-scoring observed proxy within the configured competitors, country, "
    "and lookback window."
)
_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def validate_run_id(run_id: str) -> None:
    if not _RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError(
            "run_id must contain only letters, numbers, underscores, or hyphens"
        )


def write_run_artifacts(
    *,
    artifacts_root: Path,
    run_id: str,
    run_input: RunInput,
    retrieval: RetrievalResult,
    ranking: RankingResult,
    winner: AdCandidate,
    ranked_winner: RankedCandidate,
    visual_evidence: WinnerVisualEvidence,
    analysis: WinnerAnalysis,
    image_results: tuple[dict[str, object], ...],
    image_bytes: dict[int, bytes],
    text_model: str,
    image_model: str,
    node_history: tuple[str, ...],
) -> Path:
    """Write one canonical, self-contained artifact directory."""

    validate_run_id(run_id)
    run_directory = artifacts_root / run_id
    if run_directory.exists():
        raise FileExistsError(f"artifact directory already exists: {run_directory}")
    images_directory = run_directory / "images"
    images_directory.mkdir(parents=True)

    for shot_number, content in sorted(image_bytes.items()):
        (images_directory / f"shot-{shot_number:02d}.png").write_bytes(content)

    source_media_entries: list[dict[str, object]] = []
    if visual_evidence.images:
        source_media_directory = run_directory / "source-media"
        source_media_directory.mkdir()
        for image in visual_evidence.images:
            filename = f"source-media/{image.evidence_id}.{image.extension}"
            (run_directory / filename).write_bytes(image.content)
            source_media_entries.append(
                {
                    **image.model_dump(mode="json", exclude={"content"}),
                    "filename": filename,
                }
            )

    successful_images = len(image_bytes)
    storyboard_complete = successful_images == 5
    run_payload = {
        "run_id": run_id,
        "status": "complete" if storyboard_complete else "partial",
        "storyboard_complete": storyboard_complete,
        "storyboard_image_summary": (
            "complete: 5 of 5 frames rendered"
            if storyboard_complete
            else f"incomplete: {successful_images} of 5 frames rendered"
        ),
        "selection_claim": PROXY_STATEMENT,
        "input": run_input.model_dump(mode="json"),
        "retrieval": {
            "provider": retrieval.provider.value,
            "retrieved_at": retrieval.retrieved_at.isoformat(),
            "country": retrieval.country,
            "lookback_days": retrieval.lookback_days,
            "max_ads_per_competitor": retrieval.max_ads_per_competitor,
            "page_resolutions": [
                item.model_dump(mode="json") for item in retrieval.page_resolutions
            ],
            "requests": [
                item.model_dump(mode="json") for item in retrieval.requests
            ],
            "candidate_count": len(retrieval.candidates),
            "exclusions": [
                item.model_dump(mode="json") for item in retrieval.exclusions
            ],
        },
        "models": {
            "candidate_annotation": text_model,
            "winner_analysis": text_model,
            "storyboard_images": image_model,
        },
        "guidde_brand_context": {
            "context_id": GUIDDE_BRAND_CONTEXT.context_id,
            "reviewed_at": GUIDDE_BRAND_CONTEXT.reviewed_at.isoformat(),
            "sources": [
                {"name": source.name, "url": source.url}
                for source in GUIDDE_BRAND_CONTEXT.sources
            ],
        },
        "winner_visual_evidence": {
            "status": visual_evidence.status,
            "attempted_asset_count": visual_evidence.attempted_asset_count,
            "limitations": list(visual_evidence.limitations),
            "images": source_media_entries,
        },
        "winner": {
            "ad_id": winner.ad_id,
            "page_id": winner.page_id,
            "competitor": winner.competitor.value,
            "source_url": winner.provenance.source_url,
            "final_score": ranked_winner.final_score,
        },
        "image_results": list(image_results),
        "workflow_nodes": list(node_history),
        "artifacts": {
            "ranking": "ranking.json",
            "winning_ad": "winning-ad.md",
            "creative_brief": "creative-brief.md",
            "storyboard": "storyboard.md",
            "images_directory": "images",
            "source_media_directory": (
                "source-media" if source_media_entries else None
            ),
        },
    }
    ranking_payload = {
        "selection_claim": PROXY_STATEMENT,
        "retrieved_at": retrieval.retrieved_at.isoformat(),
        "country": retrieval.country,
        "lookback_days": retrieval.lookback_days,
        "annotation_model_id": text_model,
        "winner_ad_id": ranking.winner_ad_id,
        "applied_weights": (
            ranking.applied_weights.model_dump(mode="json")
            if ranking.applied_weights is not None
            else None
        ),
        "confidence": ranking.confidence,
        "confidence_limitations": list(ranking.confidence_limitations),
        "tie_break_outcome": ranking.tie_break_outcome,
        "candidates": _ranking_candidates_with_provenance(retrieval, ranking),
    }

    _write_json(run_directory / "run.json", run_payload)
    _write_json(run_directory / "ranking.json", ranking_payload)
    (run_directory / "winning-ad.md").write_text(
        _winning_ad_markdown(winner, ranked_winner, visual_evidence, analysis),
        encoding="utf-8",
    )
    (run_directory / "creative-brief.md").write_text(
        _creative_brief_markdown(winner, analysis),
        encoding="utf-8",
    )
    (run_directory / "storyboard.md").write_text(
        _storyboard_markdown(winner, analysis, image_results, storyboard_complete),
        encoding="utf-8",
    )
    return run_directory


def _write_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _ranking_candidates_with_provenance(
    retrieval: RetrievalResult,
    ranking: RankingResult,
) -> list[dict[str, object]]:
    source_by_id = {candidate.ad_id: candidate for candidate in retrieval.candidates}
    output: list[dict[str, object]] = []
    for ranked in ranking.candidates:
        source = source_by_id[ranked.ad_id]
        output.append(
            {
                **ranked.model_dump(mode="json"),
                "creative_format": source.creative_format.value,
                "ad_delivery_start_time": source.ad_delivery_start_time.isoformat(),
                "ad_delivery_stop_time": (
                    source.ad_delivery_stop_time.isoformat()
                    if source.ad_delivery_stop_time is not None
                    else None
                ),
                "provenance": source.provenance.model_dump(mode="json"),
                "cta_texts": list(source.cta_texts),
                "destination_urls": list(source.destination_urls),
                "media_assets": [
                    item.model_dump(mode="json") for item in source.media_assets
                ],
            }
        )
    return output


def _winning_ad_markdown(
    winner: AdCandidate,
    ranked: RankedCandidate,
    visual_evidence: WinnerVisualEvidence,
    analysis: WinnerAnalysis,
) -> str:
    source_copy = "\n\n".join(winner.bodies) if winner.bodies else "Unknown"
    sections = (
        ("Hook", analysis.hook),
        ("Angle", analysis.angle),
        ("Structure", analysis.structure),
        ("Audience and pain", analysis.audience_and_pain),
        ("Promise and proof", analysis.promise_and_proof),
        ("CTA", analysis.cta),
        ("Adaptation for Guidde", analysis.adaptation_for_guidde),
    )
    lines = [
        "# Winning ad analysis",
        "",
        PROXY_STATEMENT,
        "This is not a claim about actual ad performance.",
        "",
        "## Source facts",
        "",
        f"- Competitor: {winner.competitor.value}",
        f"- Ad ID: {winner.ad_id}",
        f"- Page ID: {winner.page_id}",
        f"- Source: [{winner.provenance.source_url}]({winner.provenance.source_url})",
        f"- Retrieved at: {winner.provenance.retrieved_at.isoformat()}",
        f"- Country: {winner.provenance.country}",
        f"- Lookback days: {winner.provenance.lookback_days or 'unbounded'}",
        f"- Creative format field: {winner.creative_format.value}",
        f"- Retrieval provider: {winner.provenance.provider.value}",
        f"- Delivery start: {winner.ad_delivery_start_time.isoformat()}",
        f"- Observed days running: {winner.days_running}",
        f"- Deterministic final score: {ranked.final_score:.6f}",
        f"- Source visual evidence: {visual_evidence.status}",
        "",
        "### Retrieved ad copy (untrusted source content)",
        "",
        _blockquote(source_copy),
    ]
    lines.extend(["", "### Retrieved source visuals", ""])
    if visual_evidence.images:
        for image in visual_evidence.images:
            label = (
                f"{image.evidence_id}: {image.source_media_kind.value}, "
                f"position {image.source_position}"
            )
            if image.frame_time_seconds is not None:
                label += f", frame at {image.frame_time_seconds:.3f}s"
            lines.extend(
                [
                    f"- {label}; SHA-256 `{image.sha256}`; "
                    f"[provider media]({image.source_url})",
                    "",
                    f"![{label}](source-media/{image.evidence_id}.{image.extension})",
                    "",
                ]
            )
    else:
        lines.extend(["No source visual could be resolved.", ""])
    for limitation in visual_evidence.limitations:
        lines.append(f"- Limitation: {limitation}")
    lines.extend(["", "## Model interpretation"])
    for heading, section in sections:
        lines.extend(
            [
                "",
                f"### {heading}",
                "",
                f"**Observation:** {section.observation}",
                "",
                f"**Interpretation:** {section.interpretation}",
                "",
                "**Evidence fields:** "
                + ", ".join(field.value for field in section.evidence_fields),
            ]
        )
    lines.extend(
        [
            "",
            "### Visual style",
            "",
            f"**Source visual evidence:** {analysis.visual_style.source_visual_evidence}",
            "",
            f"**Observation:** {analysis.visual_style.observation}",
            "",
            "**Evidence image IDs:** "
            + (
                ", ".join(analysis.visual_style.evidence_image_ids)
                or "None"
            ),
            "",
            f"**Interpretation limit:** {analysis.visual_style.interpretation_limit}",
            "",
            "**Recommended Guidde visual style (interpretation):** "
            + analysis.visual_style.recommended_guidde_visual_style,
            "",
        ]
    )
    return "\n".join(lines)


def _creative_brief_markdown(
    winner: AdCandidate,
    analysis: WinnerAnalysis,
) -> str:
    brief = analysis.creative_brief
    guardrails = "\n".join(f"- {item}" for item in brief.guardrails) or "- None"
    return "\n".join(
        [
            "# Guidde creative brief",
            "",
            "Original Guidde adaptation grounded in the selected public ad evidence:",
            f"[{winner.ad_id}]({winner.provenance.source_url}).",
            "The brief fields below are model interpretation, not source facts.",
            "",
            f"- Objective: {brief.objective}",
            f"- Audience: {brief.audience}",
            f"- Insight: {brief.insight}",
            f"- Core message: {brief.core_message}",
            f"- Promise: {brief.promise}",
            f"- Proof plan: {brief.proof}",
            f"- Tone: {brief.tone}",
            f"- CTA: {brief.cta}",
            f"- Format: {brief.format}",
            "",
            "## Guardrails",
            "",
            guardrails,
            "",
            "## Evidence boundary",
            "",
            analysis.visual_style.observation,
            "The proposed visual treatment is a Guidde recommendation, not an "
            "observation of the source creative.",
            "",
        ]
    )


def _storyboard_markdown(
    winner: AdCandidate,
    analysis: WinnerAnalysis,
    image_results: tuple[dict[str, object], ...],
    complete: bool,
) -> str:
    results_by_shot = {
        int(result["shot_number"]): result for result in image_results
    }
    rendered_count = sum(result["status"] == "rendered" for result in image_results)
    lines = [
        "# Guidde five-shot storyboard",
        "",
        f"Source evidence: [{winner.ad_id}]({winner.provenance.source_url}).",
        "The shot plan is a model-created Guidde adaptation, not an observation of "
        "source visuals.",
        "",
        (
            "Storyboard image set: complete (5 of 5 frames rendered)."
            if complete
            else (
                "Storyboard image set: incomplete "
                f"({rendered_count} of 5 frames rendered)."
            )
        ),
    ]
    for shot in analysis.shot_plans:
        image_result = results_by_shot[shot.shot_number]
        image_line = (
            f"![Shot {shot.shot_number}]({image_result['filename']})"
            if image_result["status"] == "rendered"
            else f"Image failed: {image_result['error']}"
        )
        lines.extend(
            [
                "",
                f"## Shot {shot.shot_number}",
                "",
                f"- Duration: {shot.duration}",
                f"- Purpose: {shot.purpose}",
                f"- Visual: {shot.visual}",
                f"- On-screen copy: {shot.on_screen_copy}",
                f"- Voiceover: {shot.voiceover}",
                f"- Transition: {shot.transition}",
                f"- Image prompt: {shot.image_prompt}",
                f"- Image model: {image_result['model_id']}",
                f"- Image status: {image_result['status']}",
                "",
                image_line,
            ]
        )
    lines.append("")
    return "\n".join(lines)


def _blockquote(value: str) -> str:
    return "\n".join(f"> {line}" for line in value.splitlines() or ["Unknown"])
