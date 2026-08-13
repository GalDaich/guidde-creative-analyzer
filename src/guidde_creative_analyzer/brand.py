from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict


class BrandSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    url: str
    supports: tuple[str, ...]


class BrandColor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    hex: str
    role: str


class GuiddeBrandContext(BaseModel):
    """Reviewed first-party context supplied to Guidde creative generation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    context_id: str
    reviewed_at: date
    sources: tuple[BrandSource, ...]
    positioning: str
    product_offering: tuple[str, ...]
    audiences_and_jobs: tuple[str, ...]
    approved_claims: tuple[str, ...]
    voice_traits: tuple[str, ...]
    writing_rules: tuple[str, ...]
    palette: tuple[BrandColor, ...]
    visual_rules: tuple[str, ...]
    generation_guardrails: tuple[str, ...]

    def compact_image_direction(self) -> str:
        core_color_names = {
            "Guidde blue",
            "Black",
            "White",
            "Pale blue",
            "Guidde yellow",
        }
        colors = ", ".join(
            f"{color.name} {color.hex}"
            for color in self.palette
            if color.name in core_color_names
        )
        return (
            f"Core brand palette: {colors}. Use Guidde blue as the dominant "
            "action color and one restrained Guidde-yellow accent. Keep black "
            "for strong contrast only; do not introduce red, purple, pink, peach, "
            "or unrelated colors. Use a spacious white or pale-blue canvas, "
            "rounded white cards, thin blue line icons, crisp edges, subtle depth, "
            "and soft controlled shadows."
        )


GUIDDE_BRAND_CONTEXT = GuiddeBrandContext(
    context_id="guidde-website-2026-08-13",
    reviewed_at=date(2026, 8, 13),
    sources=(
        BrandSource(
            name="Guidde homepage",
            url="https://www.guidde.com/",
            supports=(
                "positioning",
                "Create and Broadcast offering",
                "core workflow and use cases",
                "tone and voice",
                "visual system",
            ),
        ),
        BrandSource(
            name="Guidde public Webflow stylesheet",
            url=(
                "https://cdn.prod.website-files.com/610004329b339defd1cf0578/"
                "css/guidde.webflow.shared.9940f78d2.min.css"
            ),
            supports=("named Guidde color tokens", "typography", "component styling"),
        ),
        BrandSource(
            name="Guidde Create",
            url="https://www.guidde.com/guidde-create",
            supports=(
                "capture-generate-edit-share workflow",
                "Create features",
                "localization",
                "security and compliance",
                "tone and voice",
            ),
        ),
        BrandSource(
            name="Guidde pricing",
            url="https://www.guidde.com/pricing-v1",
            supports=("plan-level product capabilities",),
        ),
        BrandSource(
            name="Guidde Broadcast for employees",
            url="https://www.guidde.com/broadcast-for-employees",
            supports=(
                "employee in-app delivery",
                "audience and application targeting",
                "supported content sources",
            ),
        ),
        BrandSource(
            name="Guidde Broadcast for customers",
            url="https://www.guidde.com/broadcast-for-your-customers",
            supports=(
                "customer in-app delivery",
                "context-aware tutorials",
                "Broadcast SDK workflow",
            ),
        ),
        BrandSource(
            name="Guidde media kit",
            url="https://www.guidde.com/media-kit",
            supports=("official logo assets", "company story"),
        ),
    ),
    positioning=(
        "Guidde is an AI video-documentation and digital-adoption platform that "
        "helps organizations capture institutional knowledge, turn workflows into "
        "professional step-by-step video guides, and deliver guidance where people "
        "work. Its current product story has two connected parts: Create turns "
        "expertise into content; Broadcast delivers that content in context."
    ),
    product_offering=(
        "Capture a workflow through the browser extension, desktop app, mobile, or an uploaded file.",
        "Generate a structured storyline, step descriptions, captions, highlights, and AI voiceover.",
        "Edit scripts, audio, pacing, branding, and sensitive information with a text-led editor.",
        "Share, embed, or export video guides and documents into the systems teams already use.",
        "Broadcast selected guidance to employee audiences across chosen apps or trigger bite-sized tutorials contextually inside a customer application.",
        "Localize training content across languages and voices without recording a new take.",
        "Support governed enterprise knowledge with privacy controls, review workflows, redaction, and access controls.",
    ),
    audiences_and_jobs=(
        "Learning and development teams creating employee onboarding and training.",
        "Customer education and support teams building searchable self-service guidance.",
        "Operations teams documenting SOPs and repeatable processes.",
        "Product and sales teams producing product demos and feature education.",
        "Enterprise transformation teams driving software and AI adoption in the flow of work.",
    ),
    approved_claims=(
        "Turn workflows into professional video documentation 11x faster.",
        "Create professional, AI-narrated step-by-step videos in minutes without video-editing expertise.",
        "Choose from 400+ lifelike AI voices across 50+ languages.",
        "Create polished videos, shareable documents, or both from one captured workflow.",
        "Use Magic Redaction and enterprise controls to protect sensitive information and govern content.",
    ),
    voice_traits=(
        "Direct and outcome-first",
        "Clear, concise, and conversational",
        "Confident about speed and ease",
        "Practical and instructional",
        "Lightly playful through product-name wordplay and selective magic language",
        "Enterprise-aware without sounding bureaucratic",
    ),
    writing_rules=(
        "Lead with the user's frustrating workflow or desired outcome, then show the mechanism.",
        "Prefer short active sentences and concrete verbs such as capture, create, edit, share, and deliver.",
        "Make the benefit tangible: minutes instead of hours, knowledge in the flow of work, and less repetitive documentation.",
        "Use Guidde's own terms accurately: Guidde, video guidde, Create, Broadcast, Magic Capture, Magic Mic, and Magic Redaction.",
        "Use one strong idea per headline and keep calls to action short and active.",
        "Use playful language sparingly; clarity and credibility come first.",
    ),
    palette=(
        BrandColor(
            name="Guidde blue",
            hex="#0062FF",
            role="primary action and emphasis",
        ),
        BrandColor(name="Black", hex="#000000", role="headline and high-contrast text"),
        BrandColor(name="White", hex="#FFFFFF", role="canvas and card surface"),
        BrandColor(
            name="Pale blue",
            hex="#CCE0FF",
            role="soft gradient and section background",
        ),
        BrandColor(name="Guidde yellow", hex="#F8C521", role="warm highlight accent"),
        BrandColor(
            name="Guidde red",
            hex="#CB0000",
            role="logo and selective directional accent",
        ),
        BrandColor(name="Guidde purple", hex="#9377F0", role="secondary accent"),
        BrandColor(name="Guidde pink", hex="#F859C1", role="secondary accent"),
        BrandColor(name="Guidde peach", hex="#F98665", role="secondary accent"),
    ),
    visual_rules=(
        "Use a spacious white or pale-blue canvas with bold black sans-serif headlines and electric-blue emphasis.",
        "Use rounded white cards, pill-shaped calls to action, thin blue line icons, and soft shadows.",
        "Show workflows through clean step sequences, cursor paths, arrows, highlights, and simplified product-window compositions.",
        "Use yellow, red, purple, pink, or peach as one restrained accent at a time rather than a rainbow treatment.",
        "Keep layouts polished, optimistic, high-contrast, and easy to understand at social-ad speed.",
    ),
    generation_guardrails=(
        "Treat website-derived Guidde context as product and brand evidence, not evidence about the competitor ad.",
        "Use an approved claim only when the creative needs it and preserve its meaning; do not combine claims into a new statistic.",
        "Do not invent customer outcomes, testimonials, certifications, pricing, product UI, or capabilities.",
        "Do not fabricate the Guidde logo. Reserve a clean logo area or use exact copy outside the generated image.",
        "Use schematic product-interface scenes unless reviewed Guidde UI assets are explicitly supplied.",
        "Do not imitate competitor brand assets or copy competitor wording.",
    ),
)
