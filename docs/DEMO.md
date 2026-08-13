# Demo walkthrough

This is a 3–10 minute recording outline. The reviewed local run is `20260813T172454Z-c0199f2a`, created from a 90-day US Firecrawl comparison on August 13, 2026. Recheck that the directory still exists before recording; generated artifacts are ignored by Git until deliberately packaged.

## 1. Problem and boundary — 30–45 seconds

Explain that the workflow compares public Facebook ads for Scribe, Loom, Camtasia, and WalkMe, then adapts one selected strategy into an original Guidde creative brief and five-shot storyboard. The goal is bounded creative research, not autonomous marketing or actual performance attribution.

## 2. Observed-success proxy — 30–60 seconds

Open `docs/DESIGN.md`. Show the deterministic formula: 55% longevity, 25% cross-competitor angle recurrence, and 20% model-assessed creative strength. Use the exact result language: “highest-scoring observed proxy within the configured competitors, country, and lookback window.” Emphasize that Meta does not expose the performance metrics needed to identify a true best performer.

## 3. Fixed LangGraph — 45–60 seconds

Open `docs/ARCHITECTURE.md` and trace the exact five nodes: `validate_input`, `fetch_ads`, `annotate_and_rank`, `analyze_winner`, and `render_and_write`. Explain that retrieval normalization happens inside `fetch_ads`, while model annotation and deterministic scoring share `annotate_and_rank`. Deterministic code owns provider routing, advertiser identity, scope, dates, scoring, tie-breaking, provenance, and artifact paths; models own bounded interpretation and image rendering.

## 4. Real run — 60–90 seconds

Show `.env.example`, never `.env` or terminal history containing secrets. Validate without provider calls, then run the full cohort with the reviewed window:

```bash
uv run guidde-creative-analyzer validate-config --provider firecrawl --lookback-days 90
uv run guidde-creative-analyzer run --provider firecrawl --lookback-days 90
```

Point out that the minimal CLI spinner follows real LangGraph task events, including the longer five-image rendering step, and becomes stable lines when output is redirected. For a prerecorded walkthrough, use the reviewed artifact rather than paying for another run unless fresh execution is required. Show the `Artifacts written: artifacts/20260813T172454Z-c0199f2a` result and `Storyboard images: complete (5/5)`. If a fresh run is partial or failed, describe it honestly and do not replace the reviewed evidence silently.

## 5. Inspect artifacts — 90–150 seconds

Open `artifacts/20260813T172454Z-c0199f2a/run.json` first to establish country, 90-day lookback, retrieval time, page IDs, model IDs, winner, workflow nodes, and complete status. Point out that all four competitor requests succeeded but deterministic filtering retained 29 candidates: Scribe 9, Loom 0, Camtasia 10, and WalkMe 10. Loom's empty eligible set is an evidence gap, not a no-ads claim. Then show:

1. `ranking.json` for candidate provenance, score components, confidence limits, and the tie-break outcome;
2. `winning-ad.md` and `source-media/` for source facts, the exact winner visuals reviewed by the model, hashes, and any media limitations;
3. `creative-brief.md` for the original Guidde adaptation and guardrails;
4. `storyboard.md` plus `images/` for the five-shot plan and rendered frame status.

Keep the evidence chain visible: source ad ID and URL → model annotation → deterministic score → selected ad → Guidde adaptation.

Point out that the model does not rank directly. It applies one fixed angle vocabulary and shared 0/25/50/75/100 anchors to text-only hook, problem/promise, proof, and CTA quality. Deterministic code then calculates the documented score. Explain the creative decision sequence: one audience and job, one human tension, one transferable competitor principle, one Guidde mechanism, one supported promise, one visible proof plan, and one CTA. Show that each frame advances the same causal story and that exact copy remains outside generated images for post-production control.

## 6. Optional LangSmith trace — 30–60 seconds

Open reviewed trace `019ffc27-cc8f-72e1-9ad6-88b03c6a75e4` and show the fixed graph, node order, model calls, and non-secret run metadata. Expand `render_and_write` and show the five overlapping nested `GPT Image 2` spans with per-shot latency, usage, and cost plus the parent trace's aggregate. The reviewed trace took 172.76 seconds and `$0.192356`; rendering took 46.76 seconds, with all five image spans beginning within 2 milliseconds. Treat these as one-run observations, not guarantees. Confirm that prompts are visible while credentials and image bytes are absent. For the EU project, confirm that `LANGSMITH_ENDPOINT` is configured as documented without revealing `.env`. Explain that tracing is optional, receives public ad/model content when enabled, and does not replace the local artifacts.

## 7. Limitations and close — 45–75 seconds

Close with the boundaries that affect interpretation: US/Facebook scope, explicit provider selection, up to ten eligible ads per competitor, incomplete public inactive-ad history, no spend/impressions/conversions, and qualitative model judgments. Winner images or representative video frames are reviewed when Firecrawl exposes valid Meta CDN media, but sampled frames cannot establish audio, pacing, or every transition; missing media remains explicit. Generated frames are concept art rather than competitor evidence or production assets.
