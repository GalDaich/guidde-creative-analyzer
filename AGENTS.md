# Guidde Creative Analyzer

## Mission

Build a small, reproducible LangGraph workflow for the Guidde AI Builder take-home. The workflow retrieves public Facebook ads for the four competitors in the brief, ranks them with an explicit observed-success proxy, analyzes the winner, and produces a Guidde creative brief plus a five-shot storyboard with generated images.

This is a take-home prototype, not a production marketing platform.

## Read first

Before changing the project, read:

1. `README.md` for the reviewer-facing project contract.
2. `docs/REQUIREMENTS.md` for the requirement-to-evidence matrix.
3. `docs/DESIGN.md` for the marketing assumptions and scoring method.
4. `docs/GUIDDE-BRAND.md` for approved product, voice, palette, and visual context.
5. `docs/ARCHITECTURE.md` for the graph and state boundaries.
6. `docs/DECISIONS.md` for accepted design decisions.
7. `docs/PLAN.md` for the current implementation slice.
8. `GLOSSARY.md` for marketing terminology.

## Scope invariants

- Keep the implementation lean and local-first.
- Use Python, `uv`, LangGraph, OpenAI, and optional LangSmith tracing.
- Support explicit `firecrawl` and `meta_ad_library` retrieval providers. Never switch providers silently during a run.
- Support `Scribe`, `Loom`, `Camtasia`, and `WalkMe` through a deterministic advertiser-identity registry.
- Accept competitor names, not page IDs, as user-facing input.
- Use US delivery as the default comparison scope and record it in every run.
- Keep `lookback_days` optional and user-controlled.
- Retrieve up to ten ads per competitor and support image, video, and carousel formats.
- Use one configured text model: `OPENAI_TEXT_MODEL=gpt-5.6-terra`. Do not implement model fallbacks.
- Use GPT Image 2 only after a winner has been selected; do not generate images for every candidate.
- Do not build an autonomous agent, tool loop, UI, database, deployment, CI/CD, or production infrastructure.

## Workflow boundary

The graph is a fixed five-node workflow:

```text
validate input
  -> fetch ads with the selected provider
     (including normalize, filter, deduplicate, and measure)
  -> annotate and rank candidates
  -> analyze winner and create brief/storyboard plan
  -> generate storyboard images and write artifacts
```

Deterministic code owns input validation, page lookup, date filtering, deduplication, `days_running`, score calculation, tie-breaking, provenance, and artifact paths. The text model owns qualitative ad annotation and creative synthesis. The image model owns storyboard frame rendering.

## Evidence and honesty rules

- Never describe the winner as the ad with the best actual performance. Meta Ad Library data does not provide the required performance evidence for this workflow.
- Use the phrase “highest-scoring observed proxy within the configured competitors, country, and lookback window.”
- Preserve the selected provider, ad IDs, page IDs, source URLs, retrieval time, country, lookback, and model IDs in run metadata.
- Keep model-derived judgments separate from source facts.
- Do not invent missing copy, media, dates, proof, or performance metrics. Mark unavailable fields as unknown and lower confidence where appropriate.
- If a live provider request fails, report the failure. Do not silently substitute fixture data or another provider.
- If an image generation step fails, do not claim that the storyboard is complete. Preserve the text storyboard and record the failed shot.

## Secrets and observability

- Store secrets only in `.env`; commit `.env.example`, never `.env`.
- Never log, write, or trace Firecrawl, Meta, or OpenAI secrets.
- LangSmith is optional. The workflow must run without LangSmith credentials.
- Public ad content may be sent to the configured model and, when enabled, LangSmith. Make that boundary clear in the README.

## Change discipline

- Do not add an abstraction unless it removes real duplication in this task.
- Prefer one clear function per graph node and small typed data models.
- Keep provider-specific code at the edges of the graph.
- If a design choice changes, update `docs/DECISIONS.md` and the affected design/architecture document before changing code.
- Do not expand scope because a production system might eventually need the capability.
- Generated run artifacts are local by default. A selected, reviewed real-run output may be committed deliberately for submission.

## Completion criteria

The project is complete when a clean clone can, with documented credentials:

1. run the workflow for the supported competitors;
2. retrieve and preserve real Meta Ad Library evidence through the explicitly selected provider;
3. rank candidates with the documented deterministic proxy;
4. produce the winner analysis, brief, storyboard, and images;
5. run with LangSmith disabled and optionally with tracing enabled; and
6. reproduce a reviewed real output suitable for the demo video.
