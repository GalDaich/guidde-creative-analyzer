# Marketing Glossary

This is a living learning document for the Guidde take-home. Definitions are written in the context of competitor Facebook ad intelligence and creative planning. New terms should be added as the project develops.

## The ad and its evidence

### Ad

A paid promotional message delivered to an audience through an advertising platform. In this project, an ad means a commercial ad found in the public Meta Ad Library through the explicitly selected retrieval provider.

### Ad creative

The actual content people see: copy, images, video, headline, description, and call to action. Two ads can use the same creative idea but have different copy or media variations.

### Ad Library

A platform's public collection of ads and related transparency information. The Meta Ad Library is the source boundary for this project.

### Ad snapshot

A viewable link or representation of an ad from the Ad Library. It is useful evidence for reviewing what the ad looked like, but it is not the same thing as a raw media file.

### Ad delivery

The period during which Meta is serving an ad and it can receive impressions. The delivery start date is the basis for our observed longevity calculation.

### Active ad

An ad that Meta currently reports as delivering. An active ad may have started recently or may have been running for a long time.

### Inactive ad

An ad that is no longer currently delivering. Availability of inactive commercial ads in the public library is limited, so this project should not claim to have a complete historical archive.

### Competitor cohort

The set of competitor brands included in one analysis run. For example, Scribe, Loom, and Camtasia may form a cohort.

### Placement

Where an ad appears within Meta's products, such as Facebook Feed, Instagram Feed, or Stories. Placement is different from creative format. This project filters to ads with verifiable Facebook delivery evidence in the selected provider's structured records.

### Creative format

The medium or structure used to present the ad. The task names image, video, and carousel as examples.

- Image: one primary still visual.
- Video: a moving-image creative, often with sound, voiceover, or on-screen text.
- Carousel: multiple cards that a viewer can browse.

## Messaging and creative strategy

### Hook

The first attention-grabbing idea or line that makes someone want to keep reading or watching. A hook answers, “Why should I pay attention right now?”

Example: “Still recreating the same product demo every week?”

### Messaging angle

The strategic way an ad frames a product, problem, or benefit. The angle answers, “What larger idea are we using to persuade this audience?”

Example: positioning Guidde as a way to eliminate repetitive documentation work is an efficiency angle.

### Pain point

A problem, frustration, cost, or risk experienced by the target audience.

Example: customer-facing teams spend hours turning product knowledge into usable documentation.

### Audience

The group of people the ad is intended to reach. A creative brief should describe the relevant audience rather than assuming that every potential user has the same problem.

### Insight

A useful observation about the audience's behavior, motivation, or frustration that helps shape the creative idea. An insight is deeper than simply listing a feature.

Example: people often know a process is worth documenting but postpone it because documenting the process takes almost as long as performing it.

### Value proposition

The concise reason an audience should choose or try the product. It connects a problem to a meaningful benefit.

### Promise

The specific benefit the ad commits to delivering. A promise should be understandable and credible.

Example: “Turn a process into a shareable guide in minutes.”

### Proof

Evidence that supports the promise, such as a product demonstration, customer result, statistic, testimonial, or visible before-and-after comparison.

### Call to action (CTA)

The action the ad asks the viewer to take next.

Examples: “Learn more,” “Start creating,” “Watch the demo,” or “Try Guidde.”

### Tone

The emotional character of the communication, such as practical, confident, playful, urgent, or reassuring.

### Brand voice

The consistent personality and style a company uses in its communication. Tone can change by situation; brand voice should remain recognizable.

### Positioning

The place a product is intended to occupy in the audience's mind relative to alternatives. Positioning answers, “Why this product, for this audience, instead of the alternatives?”

## Performance proxies and analysis

### Actual ad performance

Measured business outcomes such as spend, impressions, reach, clicks, conversions, revenue, or return on ad spend. This project does not have reliable access to the full performance picture for competitors' commercial ads.

### Performance proxy

An observable signal used as an imperfect substitute for unavailable performance data. A proxy must be described honestly and should not be presented as verified performance.

### Observed success proxy

Our project-specific definition of “best.” The implemented score combines:

- Longevity: how long the ad has been active.
- Cross-competitor angle recurrence: how many distinct competitors use the same strategic angle.
- Creative strength: an LLM assessment of hook clarity, problem/promise, proof, and CTA.

The result means “highest-scoring observed proxy,” not “highest-converting ad.”

### Longevity

How long an ad has been running or has been observed as active. We calculate `days_running` from the delivery start date to the retrieval timestamp.

### Lookback window

The time horizon used to limit the candidate set. In this project, `lookback_days` means that an ad's delivery start date must fall within the selected number of days before retrieval.

Changing the lookback window changes the candidate pool and can change the winner.

### Creative repetition

The reuse of a creative idea, message, or execution pattern across multiple ads. Repetition can suggest that an advertiser or category continues to invest in an idea, but it is not proof that the idea converts well.

### Creative family

A group of ads that share the same underlying idea or message while varying copy, format, visuals, or execution. One creative family might contain several video and image variants built around the same efficiency angle.

### Cross-competitor angle recurrence

The number of distinct competitors using the same messaging angle. We count competitors, not raw ad volume, so one competitor cannot dominate the signal by running many variants.

### Creative strength

The quality of an ad's observable communication, separate from verified business performance. In this project, the text model assesses whether the hook, promise, proof, and CTA are clear and coherent.

### Creative fatigue

The decline in an ad's effectiveness when an audience has seen it too many times. We cannot measure fatigue directly from the Ad Library data, but it is an important limitation when interpreting longevity.

### Evergreen creative

Creative that remains relevant over a long period rather than depending on a short-lived event, promotion, or trend. Long runtime can be evidence of evergreen usefulness, but it can also reflect factors we cannot observe.

## Production deliverables

### Creative brief

A strategic production handoff that explains what the ad should communicate and why. It typically includes the objective, audience, insight, message, promise, proof, tone, CTA, format, and guardrails.

### Storyboard

A sequential plan for how a video or visual ad unfolds. A shot-by-shot storyboard specifies the visual, voiceover or dialogue, on-screen text, approximate timing, and purpose of each shot.

### Shot

One planned visual moment in a storyboard. A shot may show a person, product interface, animation, screen recording, or transition.

### On-screen text

Words displayed visually in the ad. It should reinforce the message without simply duplicating every spoken word.

### Voiceover

Narration heard over the visuals. It can explain the problem, demonstrate the product, or deliver the CTA.

### Visual style

The visual language of the ad: composition, color, typography, pacing, lighting, illustration style, screen treatment, and use of people or product footage.

### Winning formula

The reusable combination of hook, angle, structure, proof, visual treatment, and CTA that the analysis identifies in the selected ad. We adapt the formula for Guidde; we do not copy the competitor's exact creative.

### Adaptation

Translating a useful creative strategy into a new brand, audience, product, and claim set. The Guidde storyboard should preserve the strategic logic of the winning formula while using original Guidde messaging and visuals.

## Measurement terms we may encounter

### Impression

One instance of an ad being displayed. Impressions measure delivery volume, not unique people or business success.

### Reach

The number of unique people who saw an ad. Reach is different from impressions because one person can generate multiple impressions.

### Click-through rate (CTR)

The proportion of impressions that result in a click. CTR is commonly calculated as clicks divided by impressions.

### Conversion

A desired action taken after seeing or clicking an ad, such as signing up, booking a demo, or starting a trial.

### Return on ad spend (ROAS)

Revenue attributed to advertising divided by advertising spend. It is a business-performance metric and is not available to us for competitor ads.

## Project-specific evidence terms

### Provenance

The record of where a piece of information came from. Each important claim should be traceable to a Meta ad, a model output, or a deterministic calculation.

### Evidence boundary

The rule that separates what the system can support from what it cannot. For example, the system may support an ad's delivery start date but not its conversion rate.

### Confidence

An indication of how complete and reliable the available evidence is for a conclusion. Confidence should decrease when fields are missing, the candidate set is small, or the analysis relies heavily on subjective model judgment.

### Real run

An execution using live Meta Ad Library evidence through the selected provider and live model calls, producing the actual winning ad, creative brief, storyboard, and images required by the assignment.
