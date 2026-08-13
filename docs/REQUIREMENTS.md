# Requirements and Evidence

This document translates the Guidde AI Builder take-home brief into a small implementation contract. The source brief is kept outside the repository; this matrix records the requirements that the implementation must satisfy and the evidence that will demonstrate them.

## In-scope requirements

| ID | Requirement | Planned evidence |
| --- | --- | --- |
| R1 | Accept one or more competitor names as input. | CLI input schema and a documented example. |
| R2 | Support Scribe, Loom, Camtasia, and WalkMe. | Deterministic page registry and a run covering the configured competitors. |
| R3 | Resolve advertiser page IDs internally. | Provider-specific registry lookup, alias handling, and returned-page verification. |
| R4 | Support an optional `lookback_days` value. | Input metadata and deterministic filtering by `ad_delivery_start_time`. |
| R5 | Search public Meta Ad Library evidence using an allowed retrieval service. | Explicit provider input plus source metadata, request scope, ad IDs, page IDs, and source URLs in the run output. |
| R6 | Restrict the default research market to the US. | `country=US` in configuration and run metadata, with rationale in the design documentation. |
| R7 | Retrieve up to ten ads per competitor. | Per-competitor cap, total candidate count, and pagination stop condition. |
| R8 | Include image, video, and carousel ads. | Format normalization and format visible in ranking output. |
| R9 | Define and apply “best” without claiming actual performance. | Documented proxy formula and deterministic final score. |
| R10 | Rank retrieved ads and select one winner. | `ranking.json`, ordered candidates, score components, and tie-break rule. |
| R11 | Analyze the winner’s hook, angle, structure, and visual style. | Structured analysis and `winning-ad.md`. |
| R12 | Produce a Guidde creative brief. | `creative-brief.md` containing the agreed brief fields and source evidence. |
| R13 | Produce a shot-by-shot storyboard with images. | `storyboard.md` and one generated image per planned shot. |
| R14 | Use a text model and an image model. | Model IDs recorded in run metadata and visible LangSmith traces when enabled. |
| R15 | Make LangSmith tracing optional. | Run succeeds without LangSmith variables; traced run is available for the demo. |
| R16 | Provide a clean reviewer handoff. | README, architecture diagram, decision log, setup instructions, and real output. |
| R17 | Demonstrate a real run. | Selected reviewed artifact directory and a 3–10 minute demo video. |

## Evidence boundaries

The workflow can observe public ad-library fields such as ad IDs, page IDs, copy, format, media references, and delivery dates. It cannot observe spend, impressions, reach, conversions, click-through rate, or return on ad spend through this analysis. Those values must not appear as if they were measured.

The ranking result is therefore phrased as:

> Highest-scoring observed proxy within the configured competitors, country, formats, and lookback window at retrieval time.

If a competitor returns no usable ads, the run records that gap. It does not treat the absence as evidence that the competitor does not use a particular angle.

## Explicit non-goals

The following are intentionally excluded because the brief does not evaluate them:

- user authentication or authorization;
- a web UI or dashboard;
- database persistence or multi-user state;
- deployment, CI/CD, or production infrastructure;
- an autonomous agent, tool-using loop, or multi-agent system;
- automatic provider fallback or a generalized scraping platform;
- actual ad-performance attribution;
- actual video generation or video editing;
- production-grade retries, queues, caching, and rate-limit management;
- a comprehensive automated test suite.

Lightweight validation and one real end-to-end run are still required to establish that the take-home deliverable works.

## Definition of done

The requirements are satisfied when a clean clone can be configured with the documented credentials, explicitly select a retrieval provider, execute the fixed graph for the supported competitors, produce traceable ranking and creative artifacts from real Meta Ad Library evidence, optionally emit LangSmith traces, and reproduce the selected output used in the demo.
