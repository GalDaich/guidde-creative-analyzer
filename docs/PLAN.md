# Implementation Plan

## Guiding constraint

Deliver the smallest credible implementation that demonstrates the requirements in the take-home. Every phase must produce evidence useful to the reviewer. Features listed as non-goals must not enter the plan unless the brief or a concrete implementation blocker requires them.

## Phase 0 — Documentation baseline

**Status:** Complete

Create and review `AGENTS.md`, `README.md`, `GLOSSARY.md`, and the documents in `docs/`.

**Exit evidence:** Scope, scoring, graph, decisions, requirements, and acceptance criteria agree with one another.

## Phase 1 — Minimal project scaffold

**Status:** Complete

Create the Python/`uv` project, package entry point, environment example, Git ignore rules, and a small CLI contract.

**Acceptance:** A clean environment can install dependencies and show the CLI help. No provider call is made by the help command.

## Phase 2 — Deterministic Meta retrieval

**Status:** Complete

Implement:

- input validation;
- supported competitor registry and aliases;
- page-ID resolution;
- US country scope;
- pagination up to ten ads per competitor;
- optional `lookback_days` filtering;
- all-format normalization;
- ad-ID deduplication;
- provenance and excluded-item records.

**Acceptance:** A live preflight retrieves real ads for the configured competitors or produces a clear, actionable API failure. The response is never silently replaced with fixture data.

## Phase 2B — Explicit provider routing and Firecrawl retrieval

**Status:** Complete

Add an explicit CLI provider selector while preserving one normalized retrieval result. Implement a bounded Firecrawl adapter that retrieves requested competitors concurrently, parses structured Meta Ad Library records, verifies configured advertiser identities, applies shared lookback and deduplication rules, preserves deterministic ordering, and records provider provenance. Keep the direct Meta adapter available without automatic fallback.

**Acceptance:** Both provider routes are covered by focused tests. A credentialed Firecrawl retrieval returns normalized real ads for the supported cohort, enforces the ten-ad cap after identity filtering, and writes no credentials. The direct Meta failure remains actionable while account access is pending.

## Phase 3 — Candidate annotation and ranking

**Status:** Complete

Use one structured call to `OPENAI_TEXT_MODEL` for bounded candidate annotation. Then calculate the documented scoring formula in deterministic code and select one winner.

**Acceptance:** `ranking.json` contains every scored candidate, component scores, rationales, source IDs, final score, winner, tie-break outcome, and confidence limitations.

## Phase 4 — Winner analysis and creative outputs

**Status:** Complete

Use one structured text-model call to produce:

- hook, angle, structure, and visual-style analysis;
- Guidde creative brief;
- five-shot storyboard plan;
- one image prompt per shot.

Supply a reviewed, versioned Guidde website context containing product positioning, capabilities, tone and voice, palette, visual rules, and generation guardrails. Preserve its provenance in the run record and use its compact visual direction for every image request.

Preserve provider media references and, inside `analyze_winner`, resolve only the selected ad's actual images, carousel cards, or representative video frames. Save those bounded source inputs with hashes and make partial or unavailable media explicit.

Render the five independent frames concurrently with GPT Image 2, restore deterministic shot order, and write the run artifacts.

**Acceptance:** The text outputs cite the winning ad evidence, distinguish interpretation from source facts, and contain all required shot fields. The image directory contains five frames or explicitly records failed shots. A concurrency test proves that all five renderers can be in flight together. When LangSmith is enabled, every GPT Image 2 call appears as a redacted costed child span of `render_and_write`, including when rendering runs on worker threads.

## Phase 5 — Optional observability

**Status:** Complete

Enable LangSmith tracing when its environment variables are present. Add useful run metadata such as run ID, competitors, country, lookback, and model ID. Do not add deployment or Studio infrastructure.

**Acceptance:** The workflow runs with tracing disabled, scopes tracing to graph execution, supports regional LangSmith endpoints, and is ready to produce node/model visibility when enabled. The reviewed live trace belongs to Phase 6.

## Phase 6 — Real run and handoff

**Status:** Pending

Run the workflow against live Meta Ad Library evidence through the selected provider, inspect the generated outputs, select a reviewed real-run artifact directory, update the README with exact setup/run/recovery instructions, and record the demo walkthrough.

**Acceptance:** A clean-clone reviewer can understand the scope, configure credentials, execute the workflow, inspect the output, and see the limitations without needing undocumented context.

## Phase 7 — Prompt quality

**Status:** Complete

Calibrate candidate annotation with explicit angle definitions and score anchors. Refine winner synthesis around evidence-led creative deconstruction, one strategic idea, economical copy, visible proof, and a causal five-shot narrative. Refine the GPT Image 2 prompt into a stable text-free visual-plate specification that prioritizes the core Guidde palette and prevents placeholder typography.

**Acceptance:** Focused tests preserve the evidence boundary, score rubric, strategic decision sequence, storyboard continuity rules, image-prompt structure, copy separation, and image exclusions. The full deterministic test suite remains green before any paid evaluation run.

**Exit evidence:** A controlled replay reused the retained 90-day candidate and winner evidence without another Firecrawl request. The revised annotation restored consistent angle/proof treatment; the revised synthesis selected one L&D onboarding strategy with complementary copy and voiceover across five causal beats; and a single revised shot-5 render produced clean empty copy space without the previous black placeholder bars, generated wording, or stray red accent.

## Lightweight verification

The brief does not evaluate a comprehensive test suite. We will still perform focused checks:

- CLI/config validation;
- page-registry lookup and unknown-name failure;
- lookback and per-competitor cap behavior;
- deterministic score calculation and tie-breaking;
- structured-output validation;
- one live end-to-end run;
- one LangSmith-off and, if credentials are available, one LangSmith-on run.

These checks support the real deliverable; they are not a reason to build a test framework.

## Definition of done

The plan is complete when the project has a clean local setup, one real run, inspectable artifacts, optional traces, accurate README instructions, and a demo that explains both the marketing reasoning and the implementation boundaries.
