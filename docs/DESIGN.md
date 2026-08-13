# Design

## Product intent

The workflow is a compact competitive-creative research assistant for a marketer. It turns a bounded set of public competitor ads into:

1. a transparent ranking;
2. an explanation of why the selected ad appears strong;
3. a Guidde-oriented creative brief; and
4. a visual storyboard that adapts the observed idea into a new concept.

The workflow supports marketing analysis, not claims about the competitors’ actual campaign performance.

## User contract

The user provides:

```text
competitors: one or more names from the supported registry
lookback_days: optional positive integer
provider: firecrawl or meta_ad_library
```

The application applies these fixed scope values:

```text
country: US
max_ads_per_competitor: 10
formats: image, video, carousel
```

The default run should use all four supported competitors. The implementation may accept a subset for focused experiments, but the task submission will demonstrate the full set.

## Retrieval semantics

The CLI requires an explicit retrieval provider. `firecrawl` renders the public Meta Ad Library UI and reads its embedded structured ad records; `meta_ad_library` calls the direct Meta API. Firecrawl is the default while direct API permission is pending. A run never falls back from one provider to the other.

Advertiser identities are resolved by one small static registry shared by both adapters. Firecrawl uses exact-phrase product search, and both routes accept only configured advertiser page IDs. Both also require explicit Loom product evidence for ads published by parent company Atlassian. Unknown competitor names and unapproved advertiser identities fail or are excluded deterministically; the model is never asked to resolve identity.

If `lookback_days` is provided, an ad is eligible when its delivery start time is within the last N days. The local date filter is authoritative even if an upstream API parameter is also used. If the value is omitted, no start-date restriction is applied.

The result is a snapshot of what the public library returns at retrieval time. The Firecrawl route currently searches active ads, so its lookback means active ads that started within the requested period. A lookback window does not imply that either route contains a complete archive of every inactive commercial ad that ran during that period.

Each Firecrawl competitor scrape is independent, so the selected cohort is requested concurrently. Results are assembled in the user's requested competitor order before shared normalization, filtering, deduplication, and capping. One failed competitor still fails the retrieval visibly; concurrency does not create partial or fallback semantics.

## What “best” means here

Actual performance is unavailable, so “best” is defined as an observed-success proxy built from three signals:

```text
final_score =
    0.55 * longevity_score
  + 0.25 * angle_recurrence_score
  + 0.20 * creative_strength_score
```

All component scores are normalized to `[0, 1]`. Deterministic code calculates the final score after the text model annotates the candidates.

### Longevity

`days_running` is calculated from the ad delivery start time to the retrieval timestamp. It is treated as a proxy for sustained use, not proof of success.

- With a lookback window, `longevity_score = days_running / lookback_days`, capped at `1`.
- Without a lookback window, it is normalized against the maximum known `days_running` among eligible candidates.
- Missing or invalid delivery dates are recorded and excluded from the scored set rather than invented.

### Cross-competitor angle recurrence

The text model assigns each ad one primary angle from a small controlled vocabulary:

```text
speed_or_efficiency
simplification_or_automation
documentation_or_knowledge_sharing
onboarding_or_product_adoption
collaboration_or_async_work
education_or_support
proof_or_standardization
other
```

The recurrence score is the number of competitors with at least one eligible ad using the winner’s angle divided by the number of competitors with usable eligible ads. This measures repeated strategic positioning, not raw ad volume.

If only one competitor has usable ads, recurrence is not meaningful. The implementation renormalizes the available weights across longevity and creative strength and marks the run’s confidence as limited.

### Creative strength

The text model scores observable creative dimensions on a 0–100 scale:

- hook clarity;
- problem/promise clarity;
- proof or credibility;
- CTA clarity.

`creative_strength_score` is their average divided by 100. The model must provide a short rationale grounded in the retrieved ad content.

### Tie-breaking

Ties are resolved deterministically by:

1. higher final score;
2. higher `days_running`;
3. lexicographically smaller ad ID.

## Winner analysis

The winner-analysis model call returns one structured object containing:

- source facts and evidence references;
- hook;
- primary angle;
- message structure;
- visual style;
- audience and pain point;
- promise and proof;
- CTA;
- what appears reusable;
- what should be changed for Guidde;
- a creative brief;
- a five-shot storyboard plan.

The output must distinguish observed facts from model interpretation.

The call also receives the versioned `GUIDDE_BRAND_CONTEXT`, reviewed from Guidde's first-party website. This separate evidence block supplies approved product positioning, capabilities, claims, audiences, voice, palette, visual rules, and generation guardrails. It does not change or supplement competitor-ad facts. The run records the context ID, review date, and source URLs so a reviewer can see which brand snapshot shaped the adaptation.

Before the call, `analyze_winner` resolves media only for the selected ad. Firecrawl image and carousel references are downloaded from validated Meta CDN hosts. Video files are sampled locally into three representative frames because the configured text model accepts image inputs but not raw video. At most five visual inputs enter the model call. The downloaded inputs are hashed, labeled, and written under the run's `source-media/` directory.

Visual evidence has an explicit `available`, `partial`, or `unavailable` status. The model may describe composition, color, typography, layout, depicted subjects, and visible sequence differences only from supplied images or frames. Sampled video frames do not establish audio, full motion, pacing, or unseen transitions. A download or extraction failure is recorded and never replaced by an invented visual description or another provider.

## Guidde brand adaptation

The executable brand context and the reviewer-facing analysis in `docs/GUIDDE-BRAND.md` are intentionally bounded. They make the creative specific to Guidde's current Create/Broadcast offering and capture-generate-edit-share workflow without adding a live website-retrieval node.

Text generation should be direct, outcome-first, concise, confident, practical, and lightly playful. Image generation should primarily use Guidde blue, black, white, and pale blue; warm and secondary palette colors are accents. Schematic product-window scenes are allowed, but an exact product UI or logo must not be fabricated without reviewed assets.

## Storyboard contract

The storyboard is a concept adaptation, not a final video. It contains five shots that generally follow:

1. hook;
2. problem or pain;
3. product mechanism;
4. proof or desired outcome;
5. CTA.

The model may adapt the sequence when the winning ad does not contain all five elements, but it must explain the adaptation.

Each shot contains:

```text
shot number
approximate duration
purpose
visual description
on-screen copy
voiceover or narration
transition
image prompt
```

GPT Image 2 renders one frame per shot. The five prompts are independent, so they are submitted concurrently with a maximum of five workers and restored to shot-number order before artifacts are written. Each worker receives its own copy of the active trace context. Exact copy remains in the Markdown storyboard; the image prompt should not depend on the image model rendering critical text correctly.

## Cost and scope controls

- At most 40 candidates enter ranking for the default four-competitor run.
- Ranking is one batched text-model call, not one call per ad.
- Winner analysis and storyboard planning are one text-model call.
- Image generation occurs only after selection, for five concurrent shots.
- Each Images API request is traced explicitly as a child of `render_and_write`; usage and calculated cost are recorded without image bytes or credentials.
- Source-media download and video frame extraction occur only for the winner, with fixed count and byte limits.
- The Guidde website is reviewed out of band and supplied as one fixed context snapshot; a run does not spend calls or credits crawling it.
- There is no automatic model fallback or silent retrieval-provider substitution.
- LangSmith is diagnostic and optional, not a runtime dependency.

## Prompt design

The three model boundaries have different jobs and therefore different prompts:

- Candidate annotation is a calibrated evaluator. It classifies the dominant buyer-facing outcome and scores only observable message quality with shared 0/25/50/75/100 anchors. It does not see source media and must not score implied visual execution or actual performance.
- Winner analysis is a senior performance-creative strategist. It first separates source observations from interpretation, then selects one audience, human tension, Guidde mechanism, supported promise, visible proof demonstration, and CTA before building a coherent five-beat concept.
- Storyboard rendering creates a text-free visual plate, not a finished ad. Each prompt names the deliverable, intended use, scene, composition, core Guidde palette, series style, and hard exclusions in a stable order.

Exact copy lives in the structured storyboard for post-production. On-screen copy should normally express one idea in three to eight words; voiceover should add meaning rather than repeat it. The five shots should form one causal narrative rather than five interchangeable product illustrations. Image prompts must describe genuinely empty negative space and must not ask the image model to visualize headline or CTA placeholders.

Prompt changes are evaluated first against retained live artifacts and focused contract tests. A paid full rerun follows only after the prompt text and deterministic contracts pass local review; the reviewed 90-day run used this sequence.
