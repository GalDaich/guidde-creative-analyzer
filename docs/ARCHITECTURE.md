# Architecture

## Overview

The application is a single local CLI backed by one fixed five-node LangGraph. Provider adapters normalize public Meta Ad Library evidence at the retrieval boundary; deterministic code handles validation, measurement, scoring, and persistence; models handle qualitative interpretation and image rendering.

```mermaid
flowchart LR
    A[CLI and configuration validation] --> B[validate_input]
    B --> C[fetch_ads: route, retrieve, normalize, filter]
    C --> D[annotate_and_rank: one text call plus deterministic scoring]
    D --> E[analyze_winner: analysis, brief, storyboard plan]
    E --> F[render_and_write: five image calls plus artifacts]
    C -. optional trace .-> G[LangSmith]
    D -. optional trace .-> G
    E -. optional trace .-> G
    F -. optional trace .-> G
```

## Graph nodes

Configuration validation occurs in the CLI before graph invocation. The graph itself contains exactly the following nodes.

### `validate_input`

Revalidates the typed run input, run ID, and fixed model configuration. The CLI has already validated provider credentials and optional LangSmith configuration, so invalid configuration fails before external calls.

### `fetch_ads`

Resolves each canonical competitor through the shared advertiser registry and routes to the explicitly selected retrieval adapter. The Meta adapter paginates until it has at most ten identity-accepted ads per competitor. The Firecrawl adapter performs one bounded exact-phrase scrape per competitor concurrently, then restores requested-competitor order and parses Meta's embedded structured records. Both adapters apply the same advertiser allowlist and Loom product-evidence rule, normalize formats, enforce the authoritative lookback, deduplicate ad IDs, compute `days_running`, cap eligible candidates, and record exclusions plus request provenance. Any provider request failure fails the node visibly; concurrency does not introduce partial retrieval or fallback behavior.

### `annotate_and_rank`

Sends the bounded candidate set to the configured text model in one structured call for angle classification, creative-strength dimensions, and grounded rationales. Deterministic code then calculates longevity, angle recurrence, creative strength, and the final weighted score; selects one winner with the documented tie-breaker; and records confidence limitations.

### `analyze_winner`

Within this node, resolves only the selected ad's preserved Meta media references. Images and carousel cards become bounded multimodal inputs; video files are sampled locally into representative frames. It then sends the selected ad, visual evidence, and fixed reviewed Guidde brand context to the text model. The structured result contains the winner analysis, Guidde creative brief, and five-shot storyboard plan. Competitor facts, competitor visuals, and Guidde product/brand evidence remain separate, and unavailable or partial visual evidence is explicit.

### `render_and_write`

Submits the five independent GPT Image 2 storyboard requests concurrently with the reviewed Guidde palette and visual rules, restores shot-number order, then writes the run directory. Each worker receives its own copy of the active tracing context, so every Images API request creates a redacted `llm` span nested directly under this node with model, shot, prompt, response metadata, token usage, and dated calculated cost; image bytes and credentials never enter the trace. Partial image failures are recorded explicitly; the run cannot be described as having a complete storyboard unless all required frames exist.

## State shape

The graph state is an in-memory typed object containing:

```text
run_id
input configuration
normalized retrieval result and provenance
ranking result and winner
winner visual-evidence status, hashes, source references, and bounded image bytes
combined winner analysis, creative brief, and storyboard plan
image results and failures
artifact paths
```

No checkpointer, database, queue, or server is needed for the take-home.

## External boundaries

| Boundary | Responsibility | Failure behavior |
| --- | --- | --- |
| Firecrawl / Meta Ad Library UI | Default public ad retrieval while direct API access is pending | Fail visibly; never switch to Meta automatically. |
| Meta Ad Library API | Optional direct public ad retrieval | Fail visibly; never switch to Firecrawl automatically. |
| OpenAI text model | Qualitative annotation and synthesis | Fail on missing/invalid structured output; no fallback model. |
| Meta CDN winner media | Bounded image download and video-frame source | Accept only HTTPS Meta CDN hosts; record partial/unavailable evidence; never switch provider. |
| GPT Image 2 | Storyboard frame rendering | Record per-shot failure; do not claim complete images. |
| LangSmith | Optional tracing and diagnostics | Disabled tracing must not affect execution. |

## Provenance

Every candidate and output run records the selected provider, source ad ID, page ID/name, source URL when available, delivery dates, retrieval timestamp, country, lookback value, media references when supplied, and model IDs. Winner visual inputs additionally record media kind, source URL, frame position where relevant, MIME type, byte size, and SHA-256 hash. Model-derived fields are labeled as analysis rather than source facts.

Every output run also records the Guidde brand-context ID, review date, and first-party source URLs. The context itself contains no secrets and is distinct from live competitor-ad provenance.
