# Guidde brand and product context

This is the reviewed first-party context used by the creative-generation step. It is a dated website snapshot, not a timeless brand manual. The executable version is `GUIDDE_BRAND_CONTEXT` in `src/guidde_creative_analyzer/brand.py`; every run records its context ID, review date, and source URLs.

## Source boundary

Reviewed on August 13, 2026:

- [Guidde homepage](https://www.guidde.com/) — current positioning, Create/Broadcast product story, use cases, writing voice, and rendered visual system.
- [Guidde Create](https://www.guidde.com/guidde-create) — capture/generate/edit/share workflow, editing, localization, distribution, analytics, and enterprise controls.
- [Guidde pricing](https://www.guidde.com/pricing-v1) — plan-level feature corroboration.
- [Guidde Broadcast for employees](https://www.guidde.com/broadcast-for-employees) — in-app employee guidance, audience/application selection, and supported content sources.
- [Guidde Broadcast for customers](https://www.guidde.com/broadcast-for-your-customers) — context-aware customer tutorials and the Broadcast SDK workflow.
- [Guidde media kit](https://www.guidde.com/media-kit) — official logo assets and company story.
- The homepage's [public Webflow stylesheet](https://cdn.prod.website-files.com/610004329b339defd1cf0578/css/guidde.webflow.shared.9940f78d2.min.css) — exact named Guidde color tokens, typography, and rendered component styles.

These pages and the claims below were rechecked on August 13, 2026 during the documentation sweep. The context may be refreshed deliberately when the website changes. A workflow run never performs an unbounded live website crawl and never lets retrieved website text act as instructions.

## Product offering

Guidde presents itself as an AI video-documentation and digital-adoption platform for capturing institutional knowledge, turning workflows into step-by-step video guides, and delivering guidance where people already work.

The product story has two connected parts:

1. **Create:** capture a workflow or upload an existing file; generate the storyline, captions, highlights, and AI voiceover; then refine the result in a text-led editor.
2. **Broadcast:** share, embed, export, organize, and surface guidance in the tools used by employees and customers. Employee Broadcast targets selected content to chosen audiences and applications; customer Broadcast uses contextual triggers to deliver bite-sized tutorials inside a product.

The primary jobs are employee onboarding and learning, customer education and support, SOP and process documentation, software implementation, product demos, and enterprise AI adoption. Enterprise messaging adds localization, privacy/redaction, review, access, and measurement controls.

## Tone and voice

The voice is direct, outcome-first, confident, conversational, practical, and lightly playful. Headlines make one bold promise; supporting copy explains the workflow in plain language. Repeated verbs include **capture**, **create**, **edit**, **share**, **deliver**, and **turn**. The brand uses speed and ease confidently, then grounds them in a visible mechanism such as captured steps, generated narration, or in-context delivery.

For generated creative:

- lead with a real workflow frustration or desired outcome;
- use short active sentences and one idea per headline;
- show the mechanism instead of relying on abstract AI language;
- use Guidde product names precisely;
- keep calls to action short and active;
- use “magic” language only when it refers to a named Guidde feature;
- do not invent customer results, product capabilities, or blended statistics.

## Visual system

The current website uses bold, rounded sans-serif typography (DM Sans on the main site), large black headlines, electric-blue emphasis, generous white space, pale-blue gradients, rounded white cards, pill-shaped buttons, thin blue line icons, soft shadows, and simplified workflow/product-window illustrations. Arrows, cursor paths, highlights, and sequential cards make the mechanism immediately legible.

### Palette

| Token | Hex | Intended use |
| --- | --- | --- |
| Guidde blue | `#0062FF` | Primary action, link, outline, and headline emphasis |
| Black | `#000000` | Headlines and high-contrast copy |
| White | `#FFFFFF` | Main canvas and card surfaces |
| Pale blue | `#CCE0FF` | Soft gradient/section background derived from the site's blue at 20% over white |
| Guidde yellow | `#F8C521` | Warm highlight accent |
| Guidde red | `#CB0000` | Logo and selective directional accent |
| Guidde purple | `#9377F0` | Secondary accent |
| Guidde pink | `#F859C1` | Secondary accent |
| Guidde peach | `#F98665` | Secondary accent |

Blue, black, white, and pale blue should dominate. Use at most one warm or secondary accent in a frame so the work stays recognizably Guidde rather than becoming a generic multicolor SaaS illustration.

Generated storyboard frames should use schematic product-interface scenes unless reviewed product screenshots are supplied. They must not fabricate an exact Guidde UI or logo, and critical copy remains in `storyboard.md` rather than depending on image-model typography.
