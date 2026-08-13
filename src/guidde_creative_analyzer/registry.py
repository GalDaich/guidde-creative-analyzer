from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Competitor(StrEnum):
    SCRIBE = "Scribe"
    LOOM = "Loom"
    CAMTASIA = "Camtasia"
    WALKME = "WalkMe"


class CompetitorPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    competitor: Competitor
    aliases: tuple[str, ...]
    advertiser_page_ids: tuple[str, ...]
    advertiser_public_url: str
    requires_product_evidence: bool = False


COMPETITOR_PAGES = {
    Competitor.SCRIBE: CompetitorPage(
        competitor=Competitor.SCRIBE,
        aliases=("scribe", "scribe how", "scribehow"),
        advertiser_page_ids=("110376044484488",),
        advertiser_public_url="https://www.facebook.com/ScribeHow",
    ),
    Competitor.LOOM: CompetitorPage(
        competitor=Competitor.LOOM,
        aliases=("loom", "use loom", "useloom"),
        advertiser_page_ids=("115407078489594",),
        advertiser_public_url="https://www.facebook.com/Atlassian",
        requires_product_evidence=True,
    ),
    Competitor.CAMTASIA: CompetitorPage(
        competitor=Competitor.CAMTASIA,
        aliases=("camtasia", "techsmith", "techsmith camtasia"),
        advertiser_page_ids=("14531695471",),
        advertiser_public_url="https://www.facebook.com/TechSmithCamtasia",
    ),
    Competitor.WALKME: CompetitorPage(
        competitor=Competitor.WALKME,
        aliases=("walk me", "walkme", "walkme inc"),
        advertiser_page_ids=("180728395378883", "652803181257722"),
        advertiser_public_url="https://www.facebook.com/WalkMe",
    ),
}

DEFAULT_COMPETITORS = tuple(Competitor)

_ALIASES = {
    alias.casefold(): page.competitor
    for page in COMPETITOR_PAGES.values()
    for alias in (page.competitor.value, *page.aliases)
}


def resolve_competitor(value: str) -> Competitor:
    try:
        return _ALIASES[value.strip().casefold()]
    except KeyError as error:
        supported = ", ".join(item.value for item in Competitor)
        raise ValueError(
            f"unsupported competitor {value!r}; choose one of: {supported}"
        ) from error


def resolve_page(competitor: Competitor) -> CompetitorPage:
    return COMPETITOR_PAGES[competitor]
