# Requirements and Evidence

This document translates the Guidde AI Builder take-home brief into a small implementation contract. The source brief is kept outside the repository; this matrix records the requirements that the implementation must satisfy and the evidence that will demonstrate them.

## In-scope requirements

| ID | Requirement | Implementation evidence |
| --- | --- | --- |
| R1 | Accept one or more competitor names as input. | Typed CLI input, alias parsing tests, and README examples. |
| R2 | Support Scribe, Loom, Camtasia, and WalkMe. | Shared deterministic advertiser registry, focused tests, and verified four-competitor Firecrawl retrieval. |
| R3 | Resolve advertiser page IDs internally. | Shared registry lookup, alias handling, advertiser allowlist, and Loom parent-company product check. |
| R4 | Support an optional `lookback_days` value. | Input metadata and deterministic filtering by `ad_delivery_start_time`. |
| R5 | Search public Meta Ad Library evidence using an allowed retrieval service. | Firecrawl request provenance, search scope, ad IDs, page IDs, and source URLs in the run output. |
| R6 | Restrict the default research market to the US. | `country=US` in configuration and run metadata, with rationale in the design documentation. |
| R7 | Retrieve up to ten ads per competitor. | Per-competitor cap, total candidate count, bounded Firecrawl scrape, and exclusion records. |
| R8 | Include image, video, and carousel ads. | Format normalization tests and format in ranking output; unavailable provider metadata remains `unknown`. |
| R9 | Define and apply “best” without claiming actual performance. | Documented proxy formula and deterministic final score. |
| R10 | Rank retrieved ads and select one winner. | `ranking.json`, ordered candidates, score components, and tie-break rule. |
| R11 | Analyze the winner’s hook, angle, structure, and visual style. | Preserve Firecrawl media references, resolve only the winner's images or representative video frames, pass them to the multimodal winner-analysis call, and write the reviewed inputs under `source-media/`. Missing or partial media remains explicit. |
| R12 | Produce a Guidde creative brief. | `creative-brief.md` containing the agreed brief fields, source evidence, and reviewed Guidde product/brand context. |
| R13 | Produce a shot-by-shot storyboard with images. | `storyboard.md` and one generated image per planned shot using reviewed Guidde palette and visual direction. |
| R14 | Use a text model and an image model. | Model IDs recorded in run metadata and visible LangSmith traces when enabled. |
| R15 | Make LangSmith tracing optional. | Tracing-off behavior and regional endpoint configuration are tested; reviewed trace `019ffc27-cc8f-72e1-9ad6-88b03c6a75e4` shows the full fixed graph and nested text/image activity. |
| R16 | Provide a clean reviewer handoff. | README, architecture diagram, decision log, setup instructions, glossary, demo outline, and reviewed local run `20260813T172454Z-c0199f2a`; final video recording and deliberate submission packaging remain. |
| R17 | Demonstrate a real run. | Reviewed 90-day local run `20260813T172454Z-c0199f2a`: all four Firecrawl requests completed, 29 eligible candidates remained after filtering, winner media was inspected, and five of five storyboard images rendered. The 3–10 minute recording remains a submission step. |
| R18 | Reduce full-cohort Firecrawl latency without changing retrieval semantics. | One concurrent scrape per requested competitor, deterministic result order, visible whole-run failure, and a concurrency test. |
| R19 | Ground Guidde adaptations in first-party product and brand evidence. | Versioned `GUIDDE_BRAND_CONTEXT`, `docs/GUIDDE-BRAND.md`, prompt injection, image direction, and context provenance in `run.json`. |
| R20 | Keep winner visual evidence bounded and reproducible. | Meta-CDN host validation, byte/count limits, up to five image inputs or three representative video frames, hashes and source URLs in run metadata, and no media retrieval for losing candidates. |
| R21 | Make GPT Image 2 activity and cost visible in the workflow trace. | Five explicit redacted child `llm` spans under `render_and_write`, Images API usage metadata, dated direct cost calculation, and nesting/secret-safety tests. |
| R22 | Reduce storyboard-rendering latency without changing output semantics. | Five bounded concurrent GPT Image 2 requests, deterministic shot ordering, independent failure preservation, and worker-thread trace-parent tests. |
| R23 | Make model judgment calibrated, Guidde-specific, and creatively coherent. | Anchored annotation rubric, explicit evidence hierarchy, single-minded creative strategy, five-beat narrative rules, text-free image prompt template, and focused prompt-contract tests. |

## Evidence boundaries

The workflow can observe public ad-library fields such as ad IDs, page IDs, copy, format metadata, media references, and delivery dates. When Firecrawl exposes usable Meta-CDN media for the selected winner, the workflow passes actual images, carousel cards, or sampled video frames into winner analysis. Frame sampling does not expose audio or every moment of a video, so pacing, transitions, and sound remain limited unless visibly supported by the sampled evidence. It also cannot observe spend, impressions, reach, conversions, click-through rate, or return on ad spend. Those values must not appear as if they were measured.

The ranking result is therefore phrased as:

> Highest-scoring observed proxy within the configured competitors, country, and lookback window.

If a competitor returns no usable ads, the run records that gap. It does not treat the absence as evidence that the competitor does not use a particular angle.

## Explicit non-goals

The following are intentionally excluded because the brief does not evaluate them:

- user authentication or authorization;
- a web UI or dashboard;
- database persistence or multi-user state;
- deployment, CI/CD, or production infrastructure;
- an autonomous agent, tool-using loop, or multi-agent system;
- alternate retrieval providers, automatic fallback, or a generalized scraping platform;
- actual ad-performance attribution;
- actual video generation or video editing;
- production-grade retries, queues, caching, and rate-limit management;
- a comprehensive automated test suite.

Lightweight validation and one real end-to-end run are still required to establish that the take-home deliverable works.

## Definition of done

The implementation requirements are satisfied when a clean clone can be configured with the documented credentials, retrieve public Meta Ad Library evidence through Firecrawl, execute the fixed graph for the supported competitors, produce traceable ranking and creative artifacts, and optionally emit LangSmith traces. Submission completion additionally requires deliberately packaging the reviewed output and recording the walkthrough without exposing secrets.
