# Guidde Creative Analyzer

Lean LangGraph workflow for the Guidde AI Builder take-home.

The workflow searches public Facebook ads for Guidde’s four named competitors, selects the strongest candidate using an explicit observed-success proxy, analyzes the winning creative, and produces a Guidde creative brief plus a five-shot storyboard with generated images.

## Current status

The repository is currently in the pre-build documentation phase. Application code and runnable commands will be added according to `docs/PLAN.md`.

## Scope

Supported competitors:

- Scribe
- Loom
- Camtasia
- WalkMe

Default research scope:

```text
country: US
maximum ads: 10 per competitor
formats: image, video, carousel
lookback_days: optional
text model: gpt-5.6-terra
image model: gpt-image-2
```

The country is a comparison boundary, not a claim about global ad performance. The workflow will report the scope in every run.

## Method

Because the Meta Ad Library does not provide the performance data needed to identify an objectively best ad, the project uses an observed-success proxy:

```text
55% longevity
25% cross-competitor angle recurrence
20% creative strength
```

The text model annotates each ad’s hook, angle, promise, proof, CTA, and creative-strength dimensions. Deterministic code calculates the final score and selects the winner. The output describes the result as the highest-scoring observed proxy within the configured scope, never as actual performance.

## Planned stack

- Python and `uv`
- LangGraph for fixed workflow orchestration
- OpenAI Python SDK and `langchain-openai`
- Pydantic for structured model output
- `httpx` for Meta API requests
- Optional LangSmith tracing

There is no UI, database, deployment, autonomous agent loop, or production infrastructure.

## Configuration

The eventual `.env.example` will document the required values. Secrets will be kept in `.env` and excluded from Git.

The text model has one configuration control plane:

```text
OPENAI_TEXT_MODEL=gpt-5.6-terra
```

There is no hardcoded text-model fallback. A missing or invalid model configuration should fail clearly.

LangSmith will be optional through its standard environment variables. The workflow must run without them.

When tracing is enabled, LangSmith receives the fixed graph, node/model inputs and outputs, and public ad content used by the workflow. Provider credentials are kept outside graph state and trace metadata.

## Planned output

Each run will write an addressable directory similar to:

```text
artifacts/<run-id>/
├── run.json
├── ranking.json
├── winning-ad.md
├── creative-brief.md
├── storyboard.md
└── images/
    ├── shot-01.png
    ├── shot-02.png
    ├── shot-03.png
    ├── shot-04.png
    └── shot-05.png
```

The final submission will include one reviewed real-run output and a short demo walkthrough.

## Documentation

- `AGENTS.md` — project operating rules and scope guardrails.
- `docs/REQUIREMENTS.md` — requirement-to-evidence matrix.
- `docs/DESIGN.md` — workflow behavior, scoring, and marketing assumptions.
- `docs/ARCHITECTURE.md` — graph, state, providers, and failure boundaries.
- `docs/DECISIONS.md` — accepted architecture and implementation decisions.
- `docs/PLAN.md` — dependency-ordered implementation plan and definition of done.
- `GLOSSARY.md` — learning reference for the marketing terminology in the brief.
