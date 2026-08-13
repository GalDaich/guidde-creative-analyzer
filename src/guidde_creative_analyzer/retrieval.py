from __future__ import annotations

import json
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from html.parser import HTMLParser
from typing import Any, Literal
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, ConfigDict, Field

from guidde_creative_analyzer.config import RetrievalProvider, RunInput
from guidde_creative_analyzer.registry import Competitor, CompetitorPage, resolve_page

META_API_VERSION = "v25.0"
META_ADS_ENDPOINT = f"https://graph.facebook.com/{META_API_VERSION}/ads_archive"
FIRECRAWL_API_VERSION = "v2"
FIRECRAWL_SCRAPE_ENDPOINT = (
    f"https://api.firecrawl.dev/{FIRECRAWL_API_VERSION}/scrape"
)
META_AD_LIBRARY_URL = "https://www.facebook.com/ads/library/"
META_FIELDS = (
    "id",
    "page_id",
    "page_name",
    "ad_creation_time",
    "ad_delivery_start_time",
    "ad_delivery_stop_time",
    "ad_creative_bodies",
    "ad_creative_link_captions",
    "ad_creative_link_descriptions",
    "ad_creative_link_titles",
    "ad_snapshot_url",
    "publisher_platforms",
)


class CreativeFormat(StrEnum):
    IMAGE = "image"
    VIDEO = "video"
    CAROUSEL = "carousel"
    UNKNOWN = "unknown"


class MediaKind(StrEnum):
    IMAGE = "image"
    VIDEO = "video"


class MediaAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: MediaKind
    source_url: str
    preview_url: str | None = None
    position: int


class PageResolution(BaseModel):
    model_config = ConfigDict(frozen=True)

    competitor: Competitor
    page_id: str
    public_url: str
    accepted_page_ids: tuple[str, ...] = ()


class RequestProvenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    competitor: Competitor
    page_id: str
    endpoint: str
    country: Literal["US"]
    platform: Literal["FACEBOOK"]
    requested_limit: Literal[10]
    pages_fetched: int
    raw_items_received: int
    provider: RetrievalProvider = RetrievalProvider.META_AD_LIBRARY
    search_url: str | None = None
    scrape_id: str | None = None
    credits_used: int | None = None


class CandidateProvenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: RetrievalProvider = RetrievalProvider.META_AD_LIBRARY
    api_version: str = META_API_VERSION
    source_url: str
    retrieved_at: datetime
    country: Literal["US"]
    lookback_days: int | None


class AdCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_id: str
    competitor: Competitor
    page_id: str
    page_name: str
    creative_format: CreativeFormat
    ad_delivery_start_time: datetime
    ad_delivery_stop_time: datetime | None
    days_running: int
    bodies: tuple[str, ...]
    link_captions: tuple[str, ...]
    link_descriptions: tuple[str, ...]
    link_titles: tuple[str, ...]
    publisher_platforms: tuple[str, ...]
    cta_texts: tuple[str, ...] = ()
    destination_urls: tuple[str, ...] = ()
    media_assets: tuple[MediaAsset, ...] = ()
    provenance: CandidateProvenance


class ExcludedItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    competitor: Competitor
    ad_id: str | None
    reason: str


class RetrievalResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    retrieved_at: datetime
    country: Literal["US"]
    lookback_days: int | None
    max_ads_per_competitor: Literal[10]
    page_resolutions: tuple[PageResolution, ...]
    requests: tuple[RequestProvenance, ...]
    candidates: tuple[AdCandidate, ...]
    exclusions: tuple[ExcludedItem, ...]
    provider: RetrievalProvider = RetrievalProvider.META_AD_LIBRARY


class AdRetrievalError(RuntimeError):
    """A safe provider failure that never contains a credential."""


class MetaRetrievalError(AdRetrievalError):
    """A safe, actionable provider failure that never contains the access token."""


class FirecrawlRetrievalError(AdRetrievalError):
    """A safe Firecrawl or rendered-Meta failure without the API key."""


def fetch_ads(
    run_input: RunInput,
    provider_credential: str,
    *,
    client: httpx.Client | None = None,
    retrieved_at: datetime | None = None,
) -> RetrievalResult:
    """Route one explicit provider to the shared normalized retrieval contract."""

    if run_input.provider is RetrievalProvider.FIRECRAWL:
        return fetch_firecrawl_ads(
            run_input,
            provider_credential,
            client=client,
            retrieved_at=retrieved_at,
        )
    return fetch_meta_ads(
        run_input,
        provider_credential,
        client=client,
        retrieved_at=retrieved_at,
    )


def build_firecrawl_search_url(
    competitor: Competitor,
    *,
    country: str = "US",
) -> str:
    query = urlencode(
        {
            "active_status": "active",
            "ad_type": "all",
            "country": country,
            "is_targeted_country": "false",
            "media_type": "all",
            "q": competitor.value,
            "search_type": "keyword_exact_phrase",
        }
    )
    return f"{META_AD_LIBRARY_URL}?{query}"


def build_firecrawl_payload(search_url: str) -> dict[str, object]:
    """Build one bounded browser-rendered scrape with no generated extraction."""

    return {
        "url": search_url,
        "formats": ["markdown", "rawHtml"],
        "onlyMainContent": False,
        "maxAge": 0,
        "waitFor": 4_000,
        "timeout": 90_000,
        "actions": [
            {"type": "wait", "milliseconds": 2_000},
            {"type": "scroll", "direction": "down"},
            {"type": "wait", "milliseconds": 1_500},
            {"type": "scroll", "direction": "down"},
            {"type": "wait", "milliseconds": 1_500},
            {"type": "scroll", "direction": "down"},
            {"type": "wait", "milliseconds": 1_500},
        ],
        "location": {"country": "US", "languages": ["en-US"]},
        "removeBase64Images": True,
        "blockAds": False,
        "proxy": "auto",
        "storeInCache": False,
    }


def fetch_firecrawl_ads(
    run_input: RunInput,
    api_key: str,
    *,
    client: httpx.Client | None = None,
    retrieved_at: datetime | None = None,
) -> RetrievalResult:
    timestamp = _as_utc(retrieved_at or datetime.now(UTC))
    owns_client = client is None
    http_client = client or httpx.Client(timeout=100.0)
    raw_by_competitor: list[tuple[Competitor, list[Mapping[str, Any]]]] = []
    requests: list[RequestProvenance] = []
    pages = tuple(
        (competitor, resolve_page(competitor))
        for competitor in run_input.competitors
    )
    resolutions = [
        PageResolution(
            competitor=competitor,
            page_id=page.advertiser_page_ids[0],
            public_url=page.advertiser_public_url,
            accepted_page_ids=page.advertiser_page_ids,
        )
        for competitor, page in pages
    ]

    def retrieve_competitor(
        competitor: Competitor,
        page: CompetitorPage,
    ) -> tuple[list[Mapping[str, Any]], RequestProvenance]:
        search_url = build_firecrawl_search_url(
            competitor,
            country=run_input.country,
        )
        payload = _fetch_firecrawl_response(
            http_client,
            competitor,
            api_key,
            search_url,
        )
        data = payload["data"]
        assert isinstance(data, Mapping)
        raw_html = data["rawHtml"]
        assert isinstance(raw_html, str)
        records, connection_found = extract_firecrawl_records(raw_html)
        if not connection_found:
            raise FirecrawlRetrievalError(
                f"Firecrawl rendered Meta for {competitor.value}, but the "
                "structured ad connection was missing. Meta's page shape may "
                "have changed."
            )

        metadata = data.get("metadata")
        metadata = metadata if isinstance(metadata, Mapping) else {}
        request = RequestProvenance(
            competitor=competitor,
            page_id=page.advertiser_page_ids[0],
            endpoint=FIRECRAWL_SCRAPE_ENDPOINT,
            country=run_input.country,
            platform="FACEBOOK",
            requested_limit=run_input.max_ads_per_competitor,
            pages_fetched=1,
            raw_items_received=len(records),
            provider=RetrievalProvider.FIRECRAWL,
            search_url=search_url,
            scrape_id=_optional_string(metadata.get("scrapeId")),
            credits_used=_optional_int(metadata.get("creditsUsed")),
        )
        return [_firecrawl_record_to_raw(record) for record in records], request

    try:
        with ThreadPoolExecutor(max_workers=len(pages)) as executor:
            futures = [
                executor.submit(retrieve_competitor, competitor, page)
                for competitor, page in pages
            ]
            # Resolve in requested-competitor order so artifacts remain deterministic.
            for (competitor, _), future in zip(pages, futures, strict=True):
                raw_items, request = future.result()
                raw_by_competitor.append((competitor, raw_items))
                requests.append(request)
    finally:
        if owns_client:
            http_client.close()

    candidates, exclusions = normalize_candidates(
        raw_by_competitor,
        retrieved_at=timestamp,
        country=run_input.country,
        lookback_days=run_input.lookback_days,
        provider=RetrievalProvider.FIRECRAWL,
        api_version=FIRECRAWL_API_VERSION,
    )
    candidates, cap_exclusions = _cap_candidates(
        candidates,
        run_input.max_ads_per_competitor,
    )
    return RetrievalResult(
        retrieved_at=timestamp,
        country=run_input.country,
        lookback_days=run_input.lookback_days,
        max_ads_per_competitor=run_input.max_ads_per_competitor,
        page_resolutions=tuple(resolutions),
        requests=tuple(requests),
        candidates=tuple(candidates),
        exclusions=tuple((*exclusions, *cap_exclusions)),
        provider=RetrievalProvider.FIRECRAWL,
    )


def _fetch_firecrawl_response(
    client: httpx.Client,
    competitor: Competitor,
    api_key: str,
    search_url: str,
) -> Mapping[str, Any]:
    try:
        response = client.post(
            FIRECRAWL_SCRAPE_ENDPOINT,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=build_firecrawl_payload(search_url),
        )
    except httpx.HTTPError as error:
        raise FirecrawlRetrievalError(
            f"Firecrawl request failed for {competitor.value}: "
            f"{error.__class__.__name__}. Check network access and retry."
        ) from error

    try:
        payload = response.json()
    except ValueError as error:
        raise FirecrawlRetrievalError(
            f"Firecrawl returned invalid JSON for {competitor.value} "
            f"(HTTP {response.status_code})."
        ) from error
    if not isinstance(payload, Mapping):
        raise FirecrawlRetrievalError(
            f"Firecrawl returned an invalid response for {competitor.value}."
        )
    if response.is_error or payload.get("success") is not True:
        provider_message = _optional_string(payload.get("error")) or "unknown error"
        provider_message = provider_message.replace(api_key, "[REDACTED]")
        raise FirecrawlRetrievalError(
            f"Firecrawl request failed for {competitor.value} "
            f"(HTTP {response.status_code}): {provider_message}. "
            "Verify FIRECRAWL_API_KEY and account credits."
        )
    data = payload.get("data")
    if not isinstance(data, Mapping) or not isinstance(data.get("rawHtml"), str):
        raise FirecrawlRetrievalError(
            f"Firecrawl returned no rendered rawHtml for {competitor.value}."
        )
    markdown = data.get("markdown")
    if isinstance(markdown, str) and any(
        marker in markdown.casefold()
        for marker in ("log in to facebook", "security check", "temporarily blocked")
    ):
        raise FirecrawlRetrievalError(
            f"Firecrawl reached a Meta login or challenge surface for "
            f"{competitor.value}; retry later."
        )
    return payload


class _JsonScriptParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._capturing = False
        self._parts: list[str] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attributes = dict(attrs)
        self._capturing = (
            tag.casefold() == "script"
            and attributes.get("type", "").casefold() == "application/json"
        )
        if self._capturing:
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._capturing:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() == "script" and self._capturing:
            self.scripts.append("".join(self._parts))
            self._capturing = False
            self._parts = []


def extract_firecrawl_records(
    raw_html: str,
) -> tuple[list[Mapping[str, Any]], bool]:
    """Read Meta records from rendered JSON scripts without model extraction."""

    parser = _JsonScriptParser()
    parser.feed(raw_html)
    records: list[Mapping[str, Any]] = []
    connection_found = False
    for script in parser.scripts:
        try:
            payload = json.loads(script)
        except (TypeError, ValueError):
            continue
        for connection in _find_search_connections(payload):
            connection_found = True
            edges = connection.get("edges")
            if not isinstance(edges, list):
                continue
            for edge in edges:
                if not isinstance(edge, Mapping):
                    continue
                node = edge.get("node")
                if not isinstance(node, Mapping):
                    continue
                collated = node.get("collated_results")
                if not isinstance(collated, list):
                    continue
                records.extend(item for item in collated if isinstance(item, Mapping))
    return records, connection_found


def _find_search_connections(value: object):
    if isinstance(value, Mapping):
        main = value.get("ad_library_main")
        if isinstance(main, Mapping):
            connection = main.get("search_results_connection")
            if isinstance(connection, Mapping):
                yield connection
        for child in value.values():
            yield from _find_search_connections(child)
    elif isinstance(value, list):
        for child in value:
            yield from _find_search_connections(child)


def _identity_exclusion(
    competitor: Competitor,
    raw: Mapping[str, Any],
) -> str | None:
    page = resolve_page(competitor)
    page_id = _optional_string(raw.get("page_id"))
    if page_id not in page.advertiser_page_ids:
        accepted = ", ".join(page.advertiser_page_ids)
        return f"advertiser page ID is not in the configured allowlist: {accepted}"
    if not page.requires_product_evidence:
        return None

    product_evidence = " ".join(
        value
        for field in (
            "ad_creative_bodies",
            "ad_creative_link_captions",
            "ad_creative_link_descriptions",
            "ad_creative_link_titles",
            "destination_urls",
        )
        for value in _string_tuple(raw.get(field))
    ).casefold()
    if competitor.value.casefold() not in product_evidence:
        return "parent-company ad has no explicit Loom product evidence"
    return None


def _firecrawl_record_to_raw(record: Mapping[str, Any]) -> Mapping[str, Any]:
    snapshot = record.get("snapshot")
    snapshot = snapshot if isinstance(snapshot, Mapping) else {}
    body = snapshot.get("body")
    body_text = body.get("text") if isinstance(body, Mapping) else None
    return {
        "id": record.get("ad_archive_id"),
        "page_id": record.get("page_id"),
        "page_name": snapshot.get("page_name") or record.get("page_name"),
        "ad_delivery_start_time": _epoch_datetime_string(record.get("start_date")),
        "ad_delivery_stop_time": _epoch_datetime_string(record.get("end_date")),
        "ad_creative_bodies": _snapshot_values(snapshot, body_text, "body"),
        "ad_creative_link_captions": _snapshot_values(
            snapshot,
            snapshot.get("caption"),
            "caption",
        ),
        "ad_creative_link_descriptions": _snapshot_values(
            snapshot,
            snapshot.get("link_description"),
            "link_description",
        ),
        "ad_creative_link_titles": _snapshot_values(
            snapshot,
            snapshot.get("title"),
            "title",
        ),
        "publisher_platforms": record.get("publisher_platform"),
        "media_type": _firecrawl_media_type(snapshot),
        "cta_texts": _snapshot_values(
            snapshot,
            snapshot.get("cta_text"),
            "cta_text",
        ),
        "destination_urls": _snapshot_values(
            snapshot,
            snapshot.get("link_url"),
            "link_url",
        ),
        "media_assets": [
            asset.model_dump(mode="json")
            for asset in _firecrawl_media_assets(snapshot)
        ],
    }


def _firecrawl_media_type(snapshot: Mapping[str, Any]) -> object:
    cards = snapshot.get("cards")
    if isinstance(cards, list) and cards:
        return "carousel"
    if any(
        isinstance(snapshot.get(field), list) and bool(snapshot.get(field))
        for field in ("videos", "extra_videos")
    ):
        return "video"
    if any(
        isinstance(snapshot.get(field), list) and bool(snapshot.get(field))
        for field in ("images", "extra_images")
    ):
        return "image"
    return snapshot.get("display_format")


def _firecrawl_media_assets(snapshot: Mapping[str, Any]) -> tuple[MediaAsset, ...]:
    assets: list[MediaAsset] = []
    seen: set[tuple[MediaKind, str]] = set()

    def add_asset(
        item: Mapping[str, Any],
        *,
        kind: MediaKind,
        position: int,
    ) -> None:
        source_url = _first_url(
            item,
            (
                "original_image_url",
                "resized_image_url",
                "watermarked_resized_image_url",
            )
            if kind is MediaKind.IMAGE
            else (
                "video_hd_url",
                "video_sd_url",
                "watermarked_video_hd_url",
                "watermarked_video_sd_url",
            ),
        )
        if source_url is None or (kind, source_url) in seen:
            return
        preview_url = (
            _first_url(
                item,
                (
                    "video_preview_image_url",
                    "original_image_url",
                    "resized_image_url",
                    "watermarked_resized_image_url",
                ),
            )
            if kind is MediaKind.VIDEO
            else None
        )
        seen.add((kind, source_url))
        assets.append(
            MediaAsset(
                kind=kind,
                source_url=source_url,
                preview_url=preview_url,
                position=position,
            )
        )

    position = 0
    for field, kind in (
        ("images", MediaKind.IMAGE),
        ("extra_images", MediaKind.IMAGE),
        ("videos", MediaKind.VIDEO),
        ("extra_videos", MediaKind.VIDEO),
    ):
        items = snapshot.get(field)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, Mapping):
                continue
            position += 1
            add_asset(item, kind=kind, position=position)

    cards = snapshot.get("cards")
    if isinstance(cards, list):
        for card_position, card in enumerate(cards, start=1):
            if not isinstance(card, Mapping):
                continue
            kind = (
                MediaKind.VIDEO
                if _first_url(card, ("video_hd_url", "video_sd_url")) is not None
                else MediaKind.IMAGE
            )
            add_asset(card, kind=kind, position=card_position)

    return tuple(assets[:10])


def _first_url(item: Mapping[str, Any], fields: tuple[str, ...]) -> str | None:
    for field in fields:
        value = _optional_string(item.get(field))
        if value is not None and value.startswith("https://"):
            return value
    return None


def _epoch_datetime_string(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    try:
        epoch = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if epoch <= 0:
        return None
    try:
        return datetime.fromtimestamp(epoch, UTC).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _snapshot_values(
    snapshot: Mapping[str, Any],
    top_level: object,
    card_field: str,
) -> list[str]:
    values: list[object] = [top_level]
    cards = snapshot.get("cards")
    if isinstance(cards, list):
        values.extend(
            card.get(card_field)
            for card in cards
            if isinstance(card, Mapping)
        )

    result: list[str] = []
    for value in values:
        text = _optional_string(value)
        if text is None or ("{{" in text and "}}" in text) or text in result:
            continue
        result.append(text)
    return result


def build_request_params(
    page: CompetitorPage,
    *,
    country: str = "US",
    delivery_date_min: str | None = None,
    after: str | None = None,
) -> dict[str, str | int]:
    params: dict[str, str | int] = {
        "ad_reached_countries": json.dumps([country], separators=(",", ":")),
        "ad_type": "ALL",
        "fields": ",".join(META_FIELDS),
        "limit": 10,
        "publisher_platforms": json.dumps(["FACEBOOK"], separators=(",", ":")),
        "search_page_ids": json.dumps(
            list(page.advertiser_page_ids),
            separators=(",", ":"),
        ),
    }
    if delivery_date_min is not None:
        params["ad_delivery_date_min"] = delivery_date_min
    if after is not None:
        params["after"] = after
    return params


def fetch_meta_ads(
    run_input: RunInput,
    access_token: str,
    *,
    client: httpx.Client | None = None,
    retrieved_at: datetime | None = None,
) -> RetrievalResult:
    timestamp = _as_utc(retrieved_at or datetime.now(UTC))
    owns_client = client is None
    http_client = client or httpx.Client(timeout=30.0)

    raw_by_competitor: list[tuple[Competitor, list[Mapping[str, Any]]]] = []
    requests: list[RequestProvenance] = []
    resolutions: list[PageResolution] = []
    try:
        for competitor in run_input.competitors:
            page = resolve_page(competitor)
            resolutions.append(
                PageResolution(
                    competitor=competitor,
                    page_id=page.advertiser_page_ids[0],
                    public_url=page.advertiser_public_url,
                    accepted_page_ids=page.advertiser_page_ids,
                )
            )
            raw_items, pages_fetched = _fetch_competitor(
                http_client,
                page,
                access_token,
                country=run_input.country,
                limit=run_input.max_ads_per_competitor,
                delivery_date_min=(
                    (timestamp - timedelta(days=run_input.lookback_days))
                    .date()
                    .isoformat()
                    if run_input.lookback_days is not None
                    else None
                ),
            )
            raw_by_competitor.append((competitor, raw_items))
            requests.append(
                RequestProvenance(
                    competitor=competitor,
                    page_id=page.advertiser_page_ids[0],
                    endpoint=META_ADS_ENDPOINT,
                    country=run_input.country,
                    platform="FACEBOOK",
                    requested_limit=run_input.max_ads_per_competitor,
                    pages_fetched=pages_fetched,
                    raw_items_received=len(raw_items),
                    provider=RetrievalProvider.META_AD_LIBRARY,
                )
            )
    finally:
        if owns_client:
            http_client.close()

    candidates, exclusions = normalize_candidates(
        raw_by_competitor,
        retrieved_at=timestamp,
        country=run_input.country,
        lookback_days=run_input.lookback_days,
        provider=RetrievalProvider.META_AD_LIBRARY,
        api_version=META_API_VERSION,
    )
    return RetrievalResult(
        retrieved_at=timestamp,
        country=run_input.country,
        lookback_days=run_input.lookback_days,
        max_ads_per_competitor=run_input.max_ads_per_competitor,
        page_resolutions=tuple(resolutions),
        requests=tuple(requests),
        candidates=tuple(candidates),
        exclusions=tuple(exclusions),
        provider=RetrievalProvider.META_AD_LIBRARY,
    )


def _fetch_competitor(
    client: httpx.Client,
    page: CompetitorPage,
    access_token: str,
    *,
    country: str,
    limit: int,
    delivery_date_min: str | None,
) -> tuple[list[Mapping[str, Any]], int]:
    items: list[Mapping[str, Any]] = []
    after: str | None = None
    seen_cursors: set[str] = set()
    pages_fetched = 0

    accepted_count = 0
    while accepted_count < limit:
        try:
            response = client.get(
                META_ADS_ENDPOINT,
                params=build_request_params(
                    page,
                    country=country,
                    delivery_date_min=delivery_date_min,
                    after=after,
                ),
                headers={"Authorization": f"Bearer {access_token}"},
            )
        except httpx.HTTPError as error:
            raise MetaRetrievalError(
                f"Meta Ad Library request failed for {page.competitor.value}: "
                f"{error.__class__.__name__}. Check network access and retry."
            ) from error

        pages_fetched += 1
        payload = _response_payload(response, page.competitor)
        data = payload.get("data")
        if not isinstance(data, list):
            raise MetaRetrievalError(
                f"Meta Ad Library returned no data list for {page.competitor.value}; "
                "check API access and requested fields."
            )
        for item in data:
            if accepted_count == limit:
                break
            if isinstance(item, Mapping):
                items.append(item)
                if _identity_exclusion(page.competitor, item) is None:
                    accepted_count += 1
            else:
                items.append({"_invalid_item": True})

        cursor = _next_cursor(payload)
        if accepted_count == limit or cursor is None:
            break
        if cursor in seen_cursors:
            raise MetaRetrievalError(
                f"Meta Ad Library repeated a pagination cursor for "
                f"{page.competitor.value}; retry the request."
            )
        seen_cursors.add(cursor)
        after = cursor

    return items, pages_fetched


def _response_payload(
    response: httpx.Response, competitor: Competitor
) -> Mapping[str, Any]:
    try:
        payload = response.json()
    except ValueError as error:
        raise MetaRetrievalError(
            f"Meta Ad Library returned invalid JSON for {competitor.value} "
            f"(HTTP {response.status_code})."
        ) from error

    if not isinstance(payload, Mapping):
        raise MetaRetrievalError(
            f"Meta Ad Library returned an invalid response for {competitor.value}."
        )
    api_error = payload.get("error")
    if response.is_error or isinstance(api_error, Mapping):
        message = "unknown API error"
        code = None
        if isinstance(api_error, Mapping):
            if isinstance(api_error.get("message"), str):
                message = api_error["message"]
            code = api_error.get("code")
        code_text = f", API code {code}" if code is not None else ""
        raise MetaRetrievalError(
            f"Meta Ad Library request failed for {competitor.value} "
            f"(HTTP {response.status_code}{code_text}): {message}. "
            "Verify META_ACCESS_TOKEN and Meta Ad Library API access."
        )
    return payload


def _next_cursor(payload: Mapping[str, Any]) -> str | None:
    paging = payload.get("paging")
    if not isinstance(paging, Mapping) or "next" not in paging:
        return None
    cursors = paging.get("cursors")
    if not isinstance(cursors, Mapping):
        return None
    after = cursors.get("after")
    return after if isinstance(after, str) and after else None


def normalize_candidates(
    raw_by_competitor: list[tuple[Competitor, list[Mapping[str, Any]]]],
    *,
    retrieved_at: datetime,
    country: Literal["US"] = "US",
    lookback_days: int | None = None,
    provider: RetrievalProvider = RetrievalProvider.META_AD_LIBRARY,
    api_version: str = META_API_VERSION,
) -> tuple[list[AdCandidate], list[ExcludedItem]]:
    timestamp = _as_utc(retrieved_at)
    threshold = (
        timestamp - timedelta(days=lookback_days)
        if lookback_days is not None
        else None
    )
    candidates: list[AdCandidate] = []
    exclusions: list[ExcludedItem] = []
    seen_ad_ids: set[str] = set()

    for competitor, raw_items in raw_by_competitor:
        for raw in raw_items:
            ad_id = _optional_string(raw.get("id"))
            reason = _exclusion_reason(
                raw,
                competitor=competitor,
                ad_id=ad_id,
                seen_ad_ids=seen_ad_ids,
                retrieved_at=timestamp,
                threshold=threshold,
            )
            if reason is not None:
                exclusions.append(
                    ExcludedItem(competitor=competitor, ad_id=ad_id, reason=reason)
                )
                continue

            assert ad_id is not None
            start_time = _parse_datetime(raw.get("ad_delivery_start_time"))
            assert start_time is not None
            page_id = _optional_string(raw.get("page_id"))
            assert page_id is not None
            seen_ad_ids.add(ad_id)
            # Meta snapshot URLs can contain a credential-bearing query string.
            # Persist a stable public library URL instead of provider secrets.
            source_url = f"https://www.facebook.com/ads/library/?id={ad_id}"
            candidates.append(
                AdCandidate(
                    ad_id=ad_id,
                    competitor=competitor,
                    page_id=page_id,
                    page_name=_optional_string(raw.get("page_name"))
                    or competitor.value,
                    creative_format=normalize_format(raw),
                    ad_delivery_start_time=start_time,
                    ad_delivery_stop_time=_parse_datetime(
                        raw.get("ad_delivery_stop_time")
                    ),
                    days_running=(timestamp - start_time).days,
                    bodies=_string_tuple(raw.get("ad_creative_bodies")),
                    link_captions=_string_tuple(
                        raw.get("ad_creative_link_captions")
                    ),
                    link_descriptions=_string_tuple(
                        raw.get("ad_creative_link_descriptions")
                    ),
                    link_titles=_string_tuple(raw.get("ad_creative_link_titles")),
                    publisher_platforms=_string_tuple(
                        raw.get("publisher_platforms"), uppercase=True
                    ),
                    cta_texts=_string_tuple(raw.get("cta_texts")),
                    destination_urls=_string_tuple(raw.get("destination_urls")),
                    media_assets=_media_asset_tuple(raw.get("media_assets")),
                    provenance=CandidateProvenance(
                        provider=provider,
                        api_version=api_version,
                        source_url=source_url,
                        retrieved_at=timestamp,
                        country=country,
                        lookback_days=lookback_days,
                    ),
                )
            )

    return candidates, exclusions


def _exclusion_reason(
    raw: Mapping[str, Any],
    *,
    competitor: Competitor,
    ad_id: str | None,
    seen_ad_ids: set[str],
    retrieved_at: datetime,
    threshold: datetime | None,
) -> str | None:
    if raw.get("_invalid_item") is True:
        return "provider item is not an object"
    if ad_id is None:
        return "missing ad ID"
    identity_reason = _identity_exclusion(competitor, raw)
    if identity_reason is not None:
        return identity_reason
    platforms = _string_tuple(raw.get("publisher_platforms"), uppercase=True)
    if platforms and "FACEBOOK" not in platforms:
        return "ad was not delivered on Facebook"
    start_time = _parse_datetime(raw.get("ad_delivery_start_time"))
    if start_time is None:
        return "missing or invalid ad_delivery_start_time"
    if start_time > retrieved_at:
        return "ad_delivery_start_time is after retrieval timestamp"
    if threshold is not None and start_time < threshold:
        return "ad_delivery_start_time is outside the configured lookback window"
    if ad_id in seen_ad_ids:
        return "duplicate ad ID"
    return None


def normalize_format(raw: Mapping[str, Any]) -> CreativeFormat:
    values = (
        raw.get("ad_format"),
        raw.get("creative_format"),
        raw.get("media_type"),
        raw.get("ad_creative_media_type"),
    )
    for value in values:
        if not isinstance(value, str):
            continue
        normalized = value.strip().casefold().replace("-", "_").replace(" ", "_")
        if normalized in {"carousel", "multi_image", "multi_media"}:
            return CreativeFormat.CAROUSEL
        if normalized in {"video", "reel", "reels"}:
            return CreativeFormat.VIDEO
        if normalized in {"image", "photo", "single_image"}:
            return CreativeFormat.IMAGE
    return CreativeFormat.UNKNOWN


def _parse_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return _as_utc(parsed)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _optional_string(value: object) -> str | None:
    if not isinstance(value, (str, int)):
        return None
    normalized = str(value).strip()
    return normalized or None


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _cap_candidates(
    candidates: list[AdCandidate],
    limit: int,
) -> tuple[list[AdCandidate], list[ExcludedItem]]:
    kept: list[AdCandidate] = []
    exclusions: list[ExcludedItem] = []
    counts: dict[Competitor, int] = {}
    for candidate in candidates:
        count = counts.get(candidate.competitor, 0)
        if count >= limit:
            exclusions.append(
                ExcludedItem(
                    competitor=candidate.competitor,
                    ad_id=candidate.ad_id,
                    reason=f"candidate exceeds the per-competitor limit of {limit}",
                )
            )
            continue
        kept.append(candidate)
        counts[candidate.competitor] = count + 1
    return kept, exclusions


def _string_tuple(value: object, *, uppercase: bool = False) -> tuple[str, ...]:
    values = value if isinstance(value, list) else [value]
    result: list[str] = []
    for item in values:
        text = _optional_string(item)
        if text is None:
            continue
        result.append(text.upper() if uppercase else text)
    return tuple(result)


def _media_asset_tuple(value: object) -> tuple[MediaAsset, ...]:
    if not isinstance(value, list):
        return ()
    result: list[MediaAsset] = []
    for item in value:
        try:
            result.append(MediaAsset.model_validate(item))
        except (TypeError, ValueError):
            continue
    return tuple(result)
