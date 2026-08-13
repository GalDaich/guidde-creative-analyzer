# Architecture

## Overview

The application is a single local CLI backed by one fixed LangGraph. The graph is intentionally small: deterministic nodes handle retrieval, normalization, measurement, and persistence; model nodes handle qualitative interpretation and creative synthesis.

```mermaid
flowchart LR
    A[CLI input] --> B[Validate config]
    B --> C[Resolve page registry]
    C --> D[Fetch from selected provider]
    D --> E[Normalize, filter, deduplicate]
    E --> F[Text model: annotate candidates]
    F --> G[Deterministic scoring and winner selection]
    G --> H[Text model: winner analysis, brief, storyboard plan]
    H --> I[GPT Image 2: five storyboard frames]
    I --> J[Write run artifacts]
    F -. optional trace .-> K[LangSmith]
    H -. optional trace .-> K
    I -. optional trace .-> K
```

## Graph nodes

### `validate_config`

Validates competitor names, `lookback_days`, country, limit, required environment variables, and model configuration. It fails before external calls when configuration is invalid.

### `resolve_pages`

Maps canonical competitor names and aliases to the static advertiser-identity registry. It verifies that every returned candidate belongs to an accepted advertiser identity for that competitor.

### `fetch_ads`

Routes to the explicitly selected retrieval adapter. The direct Meta adapter follows pagination only until the per-competitor cap is reached. The Firecrawl adapter performs one bounded exact-phrase scrape per competitor, parses Meta's embedded structured records, filters advertiser identity, and keeps at most ten eligible ads. Both record request metadata needed for provenance.

### `normalize_candidates`

Converts provider responses into the application’s typed candidate shape, normalizes formats, applies the authoritative lookback filter, removes duplicate ad IDs, computes `days_running`, and records excluded items.

### `annotate_candidates`

Sends the bounded candidate set to the configured text model in one structured call. The result includes angle classification, creative-strength dimensions, and grounded rationales. It does not calculate the final ranking score.

### `score_and_select`

Calculates longevity, angle recurrence, creative strength, and the final weighted score deterministically. It selects one winner using the documented tie-breaker and records confidence limitations.

### `analyze_winner`

Sends the selected ad and its evidence to the text model. The structured result contains the winner analysis, Guidde creative brief, and five-shot storyboard plan.

### `render_and_write`

Requests one image per storyboard shot from GPT Image 2 and writes the run directory. Partial image failures are recorded explicitly; the run cannot be described as having a complete storyboard unless all required frames exist.

## State shape

The graph state is an in-memory typed object containing:

```text
run_id
input configuration
retrieval timestamp
page resolutions
raw/normalized candidates
excluded candidates and reasons
model annotations
ranked candidates
winner
winner analysis
creative brief
storyboard plan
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
| GPT Image 2 | Storyboard frame rendering | Record per-shot failure; do not claim complete images. |
| LangSmith | Optional tracing and diagnostics | Disabled tracing must not affect execution. |

## Provenance

Every candidate and output run records the selected provider, source ad ID, page ID/name, source URL when available, delivery dates, retrieval timestamp, country, lookback value, and model IDs. Model-derived fields are labeled as analysis rather than source facts.
