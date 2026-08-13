from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from guidde_creative_analyzer.config import RunInput
from guidde_creative_analyzer.registry import Competitor, CompetitorPage, resolve_page

META_API_VERSION = "v25.0"
META_ADS_ENDPOINT = f"https://graph.facebook.com/{META_API_VERSION}/ads_archive"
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


class PageResolution(BaseModel):
    model_config = ConfigDict(frozen=True)

    competitor: Competitor
    page_id: str
    public_url: str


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


class CandidateProvenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: Literal["Meta Ad Library API"] = "Meta Ad Library API"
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


class MetaRetrievalError(RuntimeError):
    """A safe, actionable provider failure that never contains the access token."""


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
        "search_page_ids": json.dumps([page.page_id], separators=(",", ":")),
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
                    page_id=page.page_id,
                    public_url=page.public_url,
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
                    page_id=page.page_id,
                    endpoint=META_ADS_ENDPOINT,
                    country=run_input.country,
                    platform="FACEBOOK",
                    requested_limit=run_input.max_ads_per_competitor,
                    pages_fetched=pages_fetched,
                    raw_items_received=len(raw_items),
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

    while len(items) < limit:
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
            if len(items) == limit:
                break
            if isinstance(item, Mapping):
                items.append(item)
            else:
                items.append({"_invalid_item": True})

        cursor = _next_cursor(payload)
        if len(items) == limit or cursor is None:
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
        page = resolve_page(competitor)
        for raw in raw_items:
            ad_id = _optional_string(raw.get("id"))
            reason = _exclusion_reason(
                raw,
                expected_page_id=page.page_id,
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
            seen_ad_ids.add(ad_id)
            # Meta snapshot URLs can contain a credential-bearing query string.
            # Persist a stable public library URL instead of provider secrets.
            source_url = f"https://www.facebook.com/ads/library/?id={ad_id}"
            candidates.append(
                AdCandidate(
                    ad_id=ad_id,
                    competitor=competitor,
                    page_id=page.page_id,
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
                    provenance=CandidateProvenance(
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
    expected_page_id: str,
    ad_id: str | None,
    seen_ad_ids: set[str],
    retrieved_at: datetime,
    threshold: datetime | None,
) -> str | None:
    if raw.get("_invalid_item") is True:
        return "provider item is not an object"
    if ad_id is None:
        return "missing ad ID"
    if _optional_string(raw.get("page_id")) != expected_page_id:
        return f"returned page ID does not match configured page {expected_page_id}"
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


def _string_tuple(value: object, *, uppercase: bool = False) -> tuple[str, ...]:
    values = value if isinstance(value, list) else [value]
    result: list[str] = []
    for item in values:
        text = _optional_string(item)
        if text is None:
            continue
        result.append(text.upper() if uppercase else text)
    return tuple(result)
