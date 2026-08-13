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
    page_id: str
    aliases: tuple[str, ...]
    public_url: str


COMPETITOR_PAGES = {
    Competitor.SCRIBE: CompetitorPage(
        competitor=Competitor.SCRIBE,
        page_id="100069391503275",
        aliases=("scribe", "scribe how", "scribehow"),
        public_url="https://www.facebook.com/ScribeHow",
    ),
    Competitor.LOOM: CompetitorPage(
        competitor=Competitor.LOOM,
        page_id="100063467743674",
        aliases=("loom", "use loom", "useloom"),
        public_url="https://www.facebook.com/useloom",
    ),
    Competitor.CAMTASIA: CompetitorPage(
        competitor=Competitor.CAMTASIA,
        page_id="100064902063505",
        aliases=("camtasia", "techsmith", "techsmith camtasia"),
        public_url="https://www.facebook.com/TechSmithCamtasia",
    ),
    Competitor.WALKME: CompetitorPage(
        competitor=Competitor.WALKME,
        page_id="100069778609104",
        aliases=("walk me", "walkme", "walkme inc"),
        public_url="https://www.facebook.com/WalkMe",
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
