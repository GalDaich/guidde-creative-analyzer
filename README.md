# Guidde Creative Analyzer

[![CI](https://github.com/GalDaich/guidde-creative-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/GalDaich/guidde-creative-analyzer/actions/workflows/ci.yml)

A local LangGraph workflow for the Guidde AI Builder take-home. It retrieves public Facebook ads for Scribe, Loom, Camtasia, and WalkMe; ranks eligible ads with a documented observed-success proxy; analyzes the selected ad; and creates an original Guidde brief plus a five-shot storyboard with GPT Image 2 frames.

The model boundaries use three task-specific prompts rather than one generic marketing prompt. Candidate annotation uses a shared absolute rubric; winner synthesis separates observed evidence from strategy and commits to one audience, tension, Guidde mechanism, promise, proof demonstration, and CTA; image generation receives a structured, text-free visual-plate brief. Deterministic code still owns validation, scoring, selection, provenance, and artifact completeness.

It is deliberately a local, fixed workflow rather than a UI or autonomous marketing platform: the take-home needs a reviewer to see where retrieval evidence ends, where model judgment begins, and how the winner and artifacts are produced. The narrow boundary keeps the real run reproducible and the trade-offs inspectable.

The implementation, 53 focused tests, live Firecrawl retrieval, prompt-revised generation, and optional tracing are verified. The reviewed full run `20260813T172454Z-c0199f2a` used a 90-day US window on August 13, 2026. It completed all four competitor requests, retained 29 eligible ads after deterministic filtering (Scribe 9, Loom 0, Camtasia 10, WalkMe 10), reviewed the selected WalkMe ad's source image, and generated all five storyboard frames. Its LangSmith trace captured the fixed graph, both text calls, and five overlapping GPT Image 2 spans under `render_and_write`. Generated run artifacts are local and ignored by default; the reviewed run is deliberately committed under `artifacts/20260813T172454Z-c0199f2a/` as the real-output submission evidence.

## Prerequisites

- Python 3.12 or newer
- [`uv`](https://docs.astral.sh/uv/)
- A Firecrawl API key
- An OpenAI API key with access to `gpt-5.6-terra` and `gpt-image-2`
- Optional: a LangSmith API key for tracing

## Clean-clone setup

From a clean clone:

```bash
cd guidde-creative-analyzer
uv sync --locked
cp .env.example .env
```

Open `.env` in your editor and populate the required values. The application reads `.env` automatically; do not source it in the shell. `.env` and new generated artifacts are ignored by Git by default; the reviewed submission run is the deliberate exception.

### Environment variables

| Variable | Requirement | Value |
| --- | --- | --- |
| `FIRECRAWL_API_KEY` | Required | Firecrawl key used to render the public Meta Ad Library UI. |
| `OPENAI_API_KEY` | Required for `validate-config` and `run` | OpenAI API key for text analysis and image generation; not required by `retrieve-ads`. |
| `OPENAI_TEXT_MODEL` | Required for `validate-config` and `run` | Keep the configured value `gpt-5.6-terra`. There is no model fallback. |
| `LANGSMITH_TRACING` | Optional | `false` by default; set to `true` to enable tracing. |
| `LANGSMITH_API_KEY` | Required only when tracing is `true` | LangSmith API key. |
| `LANGSMITH_PROJECT` | Optional | Trace project name; the example uses `guidde-creative-analyzer`. |
| `LANGSMITH_ENDPOINT` | Required for non-US LangSmith regions | LangSmith API URL. Defaults to the GCP US endpoint. |

Provider credentials stay outside graph state, artifacts, and trace metadata. Public ad content—including the selected winner's resolved images or representative video frames—and model inputs/outputs are sent to OpenAI; when tracing is enabled, graph and model activity plus that public content may also be sent to LangSmith.

## External providers and services

| Provider or external surface | Required? | Use in this prototype | Credential |
| --- | --- | --- | --- |
| Firecrawl | Required | Renders the public Meta Ad Library UI and returns the page content used for ad retrieval. | `FIRECRAWL_API_KEY` |
| Meta Ad Library and Meta CDN | Required source surface | Meta is the public Facebook ad source. Selected winner media is resolved only from approved Meta CDN hosts; there is no direct Meta API path. | No separate Meta credential |
| OpenAI | Required for a full run | `gpt-5.6-terra` annotates/ranks copy and synthesizes the winner; `gpt-image-2` renders the five storyboard frames. | `OPENAI_API_KEY` and `OPENAI_TEXT_MODEL` |
| LangSmith | Optional | Traces graph and model activity for diagnostics and cost/latency inspection. Disabled tracing does not affect execution. | `LANGSMITH_API_KEY` when `LANGSMITH_TRACING=true` |
| Guidde first-party website snapshot | No runtime call | Supplies the reviewed product, voice, palette, and visual guardrails used for adaptation. It is versioned in the repository and is not crawled during a run. | No credential |

The only runtime retrieval provider is Firecrawl. There is no provider selector, direct Meta API fallback, fixture substitution, or automatic model fallback.

Use this minimal Firecrawl configuration for an untraced run:

```dotenv
FIRECRAWL_API_KEY=your-firecrawl-api-key
OPENAI_API_KEY=your-openai-api-key
OPENAI_TEXT_MODEL=gpt-5.6-terra
LANGSMITH_TRACING=false
```

## Test the process

Run these checks in order. The first command makes no external calls, the second calls only Firecrawl, and the third executes the complete workflow.

### 1. Validate configuration

This validates the Firecrawl credential, OpenAI configuration, optional LangSmith configuration, and run inputs without calling Firecrawl, Meta, OpenAI, or LangSmith:

```bash
uv run guidde-creative-analyzer validate-config \
  --lookback-days 30
```

Expected output includes:

```text
Configuration valid; no provider calls were made.
competitors: Scribe, Loom, Camtasia, WalkMe
country: US
max_ads_per_competitor: 10
lookback_days: 30
provider: firecrawl
text_model: gpt-5.6-terra
langsmith_tracing: disabled
```

Omitting `--competitor` selects all four supported competitors. Firecrawl is the only retrieval service. Invalid or missing configuration prints a redacted `Configuration invalid:` message to stderr and exits `2`.

### 2. Test Firecrawl retrieval only

Start with one competitor. This uses one Firecrawl scrape credit in the observed configuration, prints normalized retrieval JSON, does not call OpenAI, and does not create a run artifact directory:

```bash
uv run guidde-creative-analyzer retrieve-ads \
  --competitor Scribe \
  --lookback-days 90
```

Then verify the full competitor cohort. The verified configuration performs one bounded scrape per competitor. Requested competitors are scraped concurrently and results are restored to deterministic input order:

```bash
uv run guidde-creative-analyzer retrieve-ads \
  --lookback-days 90
```

The reviewed 90-day run completed every competitor request and retained Scribe 9, Loom 0, Camtasia 10, and WalkMe 10 eligible ads. Loom's zero is an explicit retrieval-time evidence gap after identity, delivery, lookback, deduplication, and cap rules—not a claim that Loom runs no ads. Counts may change on any later run.

### 3. Run the complete workflow

A full run makes one concurrent Firecrawl request per competitor, one batched candidate-annotation call, one winner-analysis call, and five concurrent GPT Image 2 calls. It therefore costs more than `retrieve-ads`, although the independent image requests overlap to reduce wall-clock time.

While the graph runs, the CLI shows a small animated spinner for the active node and replaces it with a completion mark when that node finishes. The five-image rendering step is labeled explicitly because it is normally the longest step. Progress is driven by LangGraph task events rather than estimated timing; redirected output uses stable lines instead of animation.

For the final four-competitor test:

```bash
uv run guidde-creative-analyzer run \
  --lookback-days 90
```

To test the full graph with a smaller text-model candidate set first, use one competitor. Image generation still renders five frames:

```bash
uv run guidde-creative-analyzer run \
  --competitor Scribe \
  --lookback-days 90
```

`--lookback-days` must be a positive integer. If it is omitted, no local start-date boundary is applied. Changing the window changes the candidate pool and may change the winner.

## Outputs and exit behavior

A successful full run shows five graph steps, prints its new directory and `Storyboard images: complete (5/5)`, exits `0`, and writes:

```text
artifacts/<run-id>/
├── run.json
├── ranking.json
├── winning-ad.md
├── creative-brief.md
├── storyboard.md
├── source-media/              # when winner media is available
│   └── visual-<NN>.<ext>
└── images/
    ├── shot-01.png
    ├── shot-02.png
    ├── shot-03.png
    ├── shot-04.png
    └── shot-05.png
```

`run.json` is the run-level record: scope, retrieval provenance, model IDs, selected ad, winner visual-evidence status and hashes, node history, and image status. `ranking.json` contains every scored candidate, its preserved media references, deterministic score components, model annotations, confidence limitations, and tie-break outcome. The Markdown files separate source facts from model interpretation. `source-media/` preserves exactly the winner images or sampled video frames reviewed by the model; it is absent when no usable source visual was available.

Provider, structured-output, empty-candidate, or workflow failures print `Workflow failed:` and exit `1`; failures before the write node do not create a completed artifact directory. Each image is attempted independently. If any frame fails, the text storyboard and successful images are preserved, `run.json` records `status: partial`, the CLI prints `Storyboard images: incomplete`, and exits `1`. CLI syntax and configuration failures exit `2`.

## At 10x volume

This is intentionally a bounded local prototype, not a horizontally scalable service. At the demonstrated scope, retrieval caps each competitor at ten ads and ranking accepts at most 40 candidates (`MAX_CANDIDATES`), so ten times as many retrieved ads would either be excluded by the retrieval cap or fail ranking if the cap were lifted without changing the batch contract. The current ranker sends all candidates in one structured text-model call; at 10x volume, prompt and structured-output size, model context limits, latency, and token cost become the immediate bottlenecks.

Ten times as many simultaneous runs would also expose the lack of a queue, persistence, rate limiting, resumability, and shared budget controls. Each local process would independently consume Firecrawl/OpenAI capacity and write its own artifact directory. The five storyboard images remain winner-only, but five concurrent image requests per run would still amplify provider throttling and spend.

The next scaling step would be paginated retrieval with explicit request budgets, batched or map/reduce candidate annotation followed by a global deterministic aggregation, bounded worker queues, persistent run state, resumable failures, and provider rate-limit handling. Those capabilities are deliberately outside this take-home's scope.

## Local verification

Run the same checks the CI workflow runs. They make no Firecrawl, Meta, OpenAI, or LangSmith calls.

```bash
uv lock --check
uv sync --frozen
uv run --frozen python -m unittest discover -s tests
uv run --frozen python -m compileall -q src tests
```

The reviewed state passes all 53 tests.

## Optional LangSmith tracing

The normal untraced configuration is:

```dotenv
LANGSMITH_TRACING=false
```

To trace one run, set:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-langsmith-api-key
LANGSMITH_PROJECT=guidde-creative-analyzer
LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com
```

The endpoint above is for GCP EU accounts. US accounts may omit it and use the default `https://api.smith.langchain.com`. Do not add a trailing slash.

After saving `.env`, verify that tracing is recognized without making a provider call:

```bash
uv run guidde-creative-analyzer validate-config \
  --lookback-days 90
```

The output must contain `langsmith_tracing: enabled` and `langsmith_endpoint: https://eu.api.smith.langchain.com`. Then run the same complete-workflow command. The LangSmith project should contain one `guidde-creative-analyzer` trace with the fixed graph and nested model activity. Under `render_and_write`, expect five overlapping `GPT Image 2` child `llm` spans. Each records the shot prompt, model, latency, response metadata, token usage, and directly calculated input/output cost. The dated pricing snapshot uses [OpenAI's standard GPT Image 2 rates](https://developers.openai.com/api/docs/pricing) verified on August 13, 2026: $5 per million text-input tokens, $8 per million image-input tokens, and $30 per million image-output tokens. Refresh both the constants and this sentence if the official rates change.

The reviewed full-run trace ID is `019ffc27-cc8f-72e1-9ad6-88b03c6a75e4`. It completed in 172.76 seconds with a traced total cost of `$0.192356`; `render_and_write` took 46.76 seconds, and its five image spans began within 2 milliseconds of one another. These are historical observations from that run, not future latency or price guarantees.

Public ad content and model prompts/outputs are traceable. Provider credentials, generated base64 image bodies, and downloaded source-media bytes are excluded; image spans retain only output byte counts and hashes.

Tracing is scoped to workflow execution and does not change canonical local artifacts. `retrieve-ads` does not create a LangSmith workflow trace. To recover from a LangSmith credential or service problem, set `LANGSMITH_TRACING=false`, validate again, and rerun without tracing.

## Troubleshooting and recovery

- `Configuration invalid:`: populate `FIRECRAWL_API_KEY`, keep `OPENAI_TEXT_MODEL=gpt-5.6-terra`, and add `LANGSMITH_API_KEY` only when tracing is enabled. Rerun `validate-config`; rejected values and secrets are not printed.
- Firecrawl failure: verify `FIRECRAWL_API_KEY`, account credits, and that Meta did not return a login/challenge surface. A missing structured-ad connection is reported as possible Meta page-shape drift. Firecrawl HTTP 408 means its remote page render exceeded the configured deadline; this prototype intentionally has no automatic retry, so rerun the same command once if the failure is transient.
- LangSmith `403 Forbidden`: verify that `LANGSMITH_ENDPOINT` matches the API key's region. EU accounts use `https://eu.api.smith.langchain.com` with no trailing slash.
- Missing GPT Image 2 spans: confirm tracing is enabled and inspect `render_and_write` in the trace tree. The Images endpoint requires explicit child spans; `wrap_openai` alone does not instrument `client.images.generate` in the pinned environment.
- No eligible ads: retry with a wider lookback or omit the window. Treat an empty result as an evidence gap, not proof that a competitor has no ads or does not use an angle.
- OpenAI failure: verify API key and model access, then rerun. There is no alternate text or image model and no resume point for a failed pre-artifact run.
- Winner visuals unavailable or partial: inspect `run.json.winner_visual_evidence` and `winning-ad.md`. The workflow accepts only bounded HTTPS media from approved Meta CDN hosts; expired links, unsupported formats, download limits, or frame-extraction failures remain explicit and do not become invented visual observations.
- Incomplete storyboard: inspect `run.json` and `storyboard.md` for the failed shots. Keep the partial directory as honest evidence, resolve the provider issue, and rerun the workflow to create a new run directory.
- Lock/setup failure: run `uv lock --check` to confirm `pyproject.toml` and `uv.lock` agree, then retry `uv sync --locked` from an unchanged clean checkout.

## Evidence and limitations

- The selected ad is the **highest-scoring observed proxy within the configured competitors, country, and lookback window**. It is not the best-performing ad.
- The proxy is 55% observed longevity, 25% cross-competitor angle recurrence, and 20% model-assessed creative strength. Meta does not provide the spend, impressions, reach, clicks, conversions, CTR, or ROAS needed for actual performance attribution here.
- Retrieval is a US, Facebook-delivery snapshot of up to ten eligible ads per competitor at one time. Firecrawl currently searches active ads, so its lookback means active ads that started within the window. Meta's public commercial-ad coverage is not a complete inactive archive.
- Advertiser IDs are maintained in one deterministic registry. Firecrawl records are admitted only when the advertiser identity matches; Loom also requires explicit product evidence because Atlassian publishes ads for multiple products. A stale mapping or changed page shape fails visibly; the model never guesses a replacement.
- Firecrawl media references are preserved for each candidate. After ranking, only the selected winner's images, carousel cards, or three representative video frames are resolved and passed to winner analysis, with at most five visual inputs. Those inputs are hashed and saved under `source-media/`; unavailable or partial media remains explicit. Sampled frames support visual observations but not claims about audio, pacing, or every transition.
- Creative generation receives a dated, first-party Guidde product and brand snapshot reviewed on August 13, 2026. Its context ID and source URLs are written to `run.json`; refresh it deliberately when Guidde's public product or visual system changes.
- Storyboard frames are original generated concept images, not recovered competitor visuals or production-ready Guidde assets. Critical copy lives in `storyboard.md` because image models may render text inaccurately.
- Model annotations and creative recommendations are qualitative judgments. Missing evidence remains unknown, lowers confidence where relevant, and is never replaced with invented facts.

## Next steps

If this prototype were extended beyond the assignment, the first product steps would be to connect ranking to actual performance evidence where permitted, maintain historical snapshots rather than relying on the active-ad library view, add durable run storage and resumability, and add a review surface for evidence, cost, and partial failures. A production version would also need explicit rate-limit/budget controls and a tested strategy for larger candidate cohorts.

## Project documentation

- `docs/REQUIREMENTS.md` — requirement-to-evidence matrix
- `docs/DESIGN.md` — scoring method and marketing assumptions
- `docs/GUIDDE-BRAND.md` — reviewed Guidde product, voice, palette, and visual context
- `docs/ARCHITECTURE.md` — fixed graph, state, and external boundaries
- `docs/DECISIONS.md` — accepted implementation decisions
- `docs/PLAN.md` — phase status and definition of done
- `GLOSSARY.md` — project marketing terminology
