# Decision Log

Accepted decisions for the Guidde take-home. New design changes should be added here before implementation changes are made.

## D-001 — Use Python with `uv`

**Status:** Accepted

**Decision:** Implement the workflow in Python and manage the project with `uv`.

**Rationale:** The deliverable is a local CLI with API calls, typed structured data, Markdown, and image files. Python keeps that path short and avoids frontend or Node build configuration. LangGraph supports both Python and TypeScript; this choice is about the smallest implementation for this task.

**Consequence:** The repository will use a Python package layout and Python dependency commands.

## D-002 — Use LangGraph as a fixed workflow

**Status:** Accepted

**Decision:** Use LangGraph for explicit nodes and state, without an autonomous agent loop, tool-using agent, or subagents.

**Rationale:** The task describes a predictable sequence. LangGraph gives us visible state transitions and optional LangSmith tracing while allowing deterministic code to remain in control.

**Consequence:** The graph topology is fixed and small. No agent prompt decides which tools or steps to invoke.

## D-003 — Use only the Meta Ad Library API

**Status:** Superseded by D-012

**Decision:** Use the Meta Ad Library API as the only live ad source.

**Rationale:** It is the source required by the brief and provides public competitor-ad evidence. Scraping or adding another provider would increase scope and weaken the evidence boundary.

**Consequence:** API limitations are documented rather than hidden with a fallback source.

## D-004 — Resolve advertiser identities through a static registry

**Status:** Accepted

**Decision:** Users provide competitor names; the application maps those names to known public advertiser page IDs internally. The allowlist is authoritative for Firecrawl records.

**Rationale:** The supported competitor set is small. A deterministic registry is simpler and more reliable than fuzzy matching, live page search, or an LLM guess.

**Consequence:** Unknown names fail clearly, returned ads must pass the shared identity policy, and advertiser page IDs must be maintained as project configuration.

## D-005 — Compare within the US market

**Status:** Accepted

**Decision:** Use US delivery as the default country scope.

**Rationale:** A single geography keeps the four competitors comparable and avoids mixing localized language, offers, and positioning. This is a controlled take-home scope, not a claim about global performance.

**Consequence:** Every run reports `country=US`, and the country remains a configuration boundary for future reruns.

## D-006 — Cap retrieval at ten ads per competitor and include all formats

**Status:** Accepted

**Decision:** Retrieve at most ten ads per supported competitor and include image, video, and carousel formats.

**Rationale:** The cap controls model context, image costs, and demo duration while still producing a useful comparison. Filtering by format would bias the creative analysis.

**Consequence:** The default run has at most 40 ranking candidates. Ranking is batched; image generation happens only for the winner.

## D-007 — Define “best” as an observed-success proxy

**Status:** Accepted

**Decision:** Rank with 55% longevity, 25% cross-competitor angle recurrence, and 20% creative strength.

**Rationale:** Actual spend and performance are not available. Longevity provides an observable persistence signal; recurrence identifies repeated market positioning; creative strength captures qualitative execution.

**Consequence:** The final score is explicitly not a performance metric. The model annotates; deterministic code calculates and explains the score.

## D-008 — Use one OpenAI text model and one image model

**Status:** Accepted

**Decision:** Use `gpt-5.6-terra` for text and GPT Image 2 for storyboard frames.

**Rationale:** One text model keeps prompts and outputs consistent. GPT Image 2 has a separate rendering responsibility. A second text “creative specialist” is unnecessary for this scope.

**Consequence:** `OPENAI_TEXT_MODEL` is the only text-model switch. There is no hardcoded fallback model.

## D-009 — Generate a five-shot concept storyboard, not a video

**Status:** Accepted

**Decision:** Produce five storyboard frames with structured shot metadata. Do not generate an actual video.

**Rationale:** The brief asks for a storyboard with images. Five shots cover hook, problem, mechanism, proof/outcome, and CTA while keeping image cost and review effort bounded.

**Consequence:** The output is a creative concept for Guidde, not a production-ready ad asset.

## D-010 — Make LangSmith optional

**Status:** Accepted

**Decision:** Implement LangSmith tracing behind environment configuration, but do not require it to run.

**Rationale:** Traces improve the demo and learning value, but observability is not the core deliverable and must not create an access blocker.

**Consequence:** Artifacts remain the canonical output. Missing LangSmith credentials do not change workflow behavior.

## D-011 — Use local, addressable run artifacts

**Status:** Accepted

**Decision:** Write one self-contained artifact directory per run.

**Rationale:** A reviewer can inspect the ranking, evidence, brief, storyboard, and images without a database or UI.

**Consequence:** Generated runs are local by default. A reviewed real-run output can be committed intentionally for the final submission.

## D-012 — Select Firecrawl or Meta explicitly at the retrieval boundary

**Status:** Superseded by D-019

**Decision:** Add a CLI provider selector for `firecrawl` and `meta_ad_library`. Firecrawl scrapes the public Meta Ad Library UI and is the default while direct Meta API access is pending. The selected provider must return the same normalized retrieval contract; there is no automatic fallback.

**Rationale:** The brief explicitly permits external services and scrapers. Firecrawl currently provides reproducible access to the underlying public Meta evidence, while direct Meta API access is blocked by account review. Explicit selection keeps failures and provenance honest without changing the fixed graph or adding a generalized provider framework.

**Consequence:** Firecrawl parses structured Meta records embedded in rendered HTML. Firecrawl and Meta share the same deterministic advertiser-identity allowlist and Loom product-evidence rule. Each run records its provider, requires only that provider's credential, and fails visibly rather than switching sources.

## D-013 — Retrieve Firecrawl competitors concurrently

**Status:** Accepted

**Decision:** Run the one bounded Firecrawl scrape for each requested competitor concurrently, then assemble results in requested-competitor order before normalization.

**Rationale:** Competitor scrapes are independent network requests and dominated the verified run's retrieval time when serialized. Bounded concurrency reduces wall-clock latency without adding a new provider, queue, retry system, or graph node.

**Consequence:** A four-competitor run uses at most four concurrent Firecrawl calls. One failed request still fails the retrieval visibly, no partial cohort is analyzed, and deterministic artifact ordering is preserved.

## D-014 — Supply reviewed Guidde website context to creative generation

**Status:** Accepted

**Decision:** Maintain one versioned, first-party Guidde product and brand snapshot in code and pass it to winner analysis and storyboard image generation. Record its ID, review date, and source URLs in every run.

**Rationale:** A confident Guidde adaptation requires approved product facts, voice, palette, and visual rules. Without this context, the model either stays generic and overly cautious or risks inventing capabilities and brand treatments.

**Consequence:** `docs/GUIDDE-BRAND.md` explains the reviewed evidence, while `GUIDDE_BRAND_CONTEXT` is the executable form. The context is separate from competitor evidence, is treated as a dated snapshot, and does not add a live website-crawl node.

## D-015 — Resolve visual evidence only for the winner

**Status:** Accepted

**Decision:** Preserve Firecrawl media references during normalization, then download and inspect media only after deterministic winner selection. Supply up to five actual images/carousel cards or three locally sampled video frames to the existing winner-analysis model call.

**Rationale:** The assignment requires visual-style analysis, but downloading or analyzing media for every candidate would increase latency, context, and risk without improving deterministic ranking. The configured text model accepts images rather than raw video, so bounded local frame extraction is the smallest honest video-analysis bridge.

**Consequence:** The graph remains five nodes. Only HTTPS Meta CDN media hosts are accepted, downloads and input counts are bounded, visual inputs are hashed and saved under `source-media/`, and partial/unavailable evidence remains visible. Video frames do not support claims about audio or every transition.

## D-016 — Trace Images API calls explicitly

**Status:** Accepted

**Decision:** Wrap each GPT Image 2 request in an explicit LangSmith `llm` span inside `render_and_write` instead of relying on `wrap_openai`. Attach the Images API token usage and a dated calculation of input/output cost to each child span.

**Rationale:** The installed LangSmith OpenAI wrapper instruments Chat Completions, Completions, and Responses, but not `client.images.generate`. Explicit instrumentation makes all five image calls, their latency, failures, token usage, and cost visible within the same graph trace.

**Consequence:** Trace inputs include only the model, shot number, and final prompt. Trace outputs include response metadata, byte size, and SHA-256—not API credentials or base64 image bytes. Cost uses the official GPT Image 2 pricing snapshot recorded in span metadata and must be refreshed deliberately if OpenAI pricing changes.

## D-017 — Render storyboard frames concurrently

**Status:** Accepted

**Decision:** Submit the five independent GPT Image 2 requests concurrently inside `render_and_write`, with at most five worker threads. Propagate a separate copy of the active tracing context into each worker and assemble results in shot-number order.

**Rationale:** The five storyboard prompts are fully determined before rendering and do not depend on one another. Images API latency therefore adds unnecessary wall-clock time when requests are serialized.

**Consequence:** `render_and_write` approaches the latency of the slowest image request rather than the sum of all five. Per-shot validation, failure recording, artifact names, result order, costs, and direct LangSmith parentage remain unchanged; concurrency does not introduce retries or hide provider failures.

## D-018 — Treat prompts as versioned product behavior

**Status:** Accepted

**Decision:** Keep one task-specific prompt at each model boundary: calibrated message annotation, evidence-led creative strategy, and text-free storyboard rendering. Structure each prompt around its goal, evidence hierarchy, decision rubric, output requirements, and a short final quality check. Change prompts deliberately and cover their non-negotiable contracts with focused tests.

**Rationale:** The deterministic harness can validate shape and provenance, but it cannot create strong marketing judgment. Consistent angle definitions, anchored scoring, a single-minded Guidde strategy, economical copy, visual continuity, and explicit image constraints improve the model's useful decision space without adding another model call or autonomous loop.

**Consequence:** Candidate scores remain qualitative inputs to deterministic ranking rather than performance claims. Winner synthesis must select one audience, tension, mechanism, promise, proof demonstration, and CTA. Image prompts use the core Guidde palette, one yellow accent, a clear composition, and genuinely empty negative space; generated typography, placeholder bars, logos, and fabricated UI remain out of scope.

## D-019 — Keep Firecrawl as the only retrieval service

**Status:** Accepted

**Decision:** Remove the direct Meta Ad Library API route, its CLI option, credential, implementation, and tests. Firecrawl is the only supported retrieval service and remains recorded explicitly in run provenance.

**Rationale:** The Firecrawl path has been exercised successfully end to end against all four competitors and produced the reviewed submission artifact. Direct Meta API access remains blocked by external account review, so presenting that route would expose an unverified capability in a submission intended to be green from setup through output.

**Consequence:** The CLI has no provider selector, `.env.example` requires no Meta token, and typed run input rejects any provider other than Firecrawl. A Firecrawl or rendered-Meta failure remains visible; the workflow does not substitute fixtures or another provider.
