#!/usr/bin/env python3
"""Run one bounded Firecrawl scrape against a competitor's Meta Ad Library page."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import httpx
from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from guidde_creative_analyzer.registry import (
    Competitor,
    resolve_competitor,
    resolve_page,
)


FIRECRAWL_SCRAPE_URL = "https://api.firecrawl.dev/v2/scrape"
DIAGNOSTIC_DIR = Path("artifacts/firecrawl-diagnostics")
CHALLENGE_MARKERS = (
    "captcha",
    "checkpoint",
    "log in to facebook",
    "login to facebook",
    "security check",
    "temporarily blocked",
)
NO_ADS_MARKERS = (
    "no ads match your search criteria",
    "no ads found",
)
AD_ID_PATTERNS = (
    re.compile(r"Library ID\s*:?\s*(\d{6,})", re.IGNORECASE),
    re.compile(r"[?&]id=(\d{6,})"),
    re.compile(r'"adArchiveID"\s*:\s*"(\d{6,})"'),
    re.compile(r'"ad_archive_id"\s*:\s*"?(\d{6,})"?'),
)


class FirecrawlSettings(BaseSettings):
    firecrawl_api_key: SecretStr = Field(min_length=1)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


def build_ad_library_url(
    competitor: Competitor,
    *,
    keyword_search: bool = False,
    exact_phrase: bool = False,
) -> str:
    page = resolve_page(competitor)
    parameters = {
        "active_status": "active",
        "ad_type": "all",
        "country": "US",
        "is_targeted_country": "false",
        "media_type": "all",
    }
    if keyword_search:
        parameters.update(
            {
                "q": competitor.value,
                "search_type": (
                    "keyword_exact_phrase"
                    if exact_phrase
                    else "keyword_unordered"
                ),
            }
        )
    else:
        parameters.update(
            {"search_type": "page", "view_all_page_id": page.page_id}
        )
    query = urlencode(parameters)
    return f"https://www.facebook.com/ads/library/?{query}"


def build_payload(
    competitor: Competitor,
    *,
    keyword_search: bool = False,
    exact_phrase: bool = False,
) -> dict[str, object]:
    return {
        "url": build_ad_library_url(
            competitor,
            keyword_search=keyword_search,
            exact_phrase=exact_phrase,
        ),
        "formats": [
            "markdown",
            "rawHtml",
            "links",
            "images",
            {"type": "screenshot", "fullPage": True},
        ],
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


def find_ad_ids(payload: object) -> list[str]:
    text = json.dumps(payload, ensure_ascii=False)
    found = {match for pattern in AD_ID_PATTERNS for match in pattern.findall(text)}
    return sorted(found)


def find_challenge_markers(payload: object) -> list[str]:
    text = visible_text(payload).casefold()
    return [marker for marker in CHALLENGE_MARKERS if marker in text]


def visible_text(payload: object) -> str:
    if not isinstance(payload, dict):
        return str(payload)
    data = payload.get("data")
    if not isinstance(data, dict):
        return str(payload.get("error", ""))
    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    values = (
        payload.get("error"),
        data.get("markdown"),
        metadata.get("title"),
        metadata.get("description"),
        metadata.get("error"),
    )
    return "\n".join(value for value in values if isinstance(value, str))


def redact_secret(payload: object, secret: str) -> object:
    if isinstance(payload, str):
        return payload.replace(secret, "[REDACTED]")
    if isinstance(payload, list):
        return [redact_secret(item, secret) for item in payload]
    if isinstance(payload, dict):
        return {
            str(key): redact_secret(value, secret)
            for key, value in payload.items()
        }
    return payload


def write_result(
    competitor: Competitor,
    payload: object,
    *,
    keyword_search: bool,
    exact_phrase: bool,
) -> Path:
    DIAGNOSTIC_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    mode = (
        "keyword-exact"
        if exact_phrase
        else "keyword"
        if keyword_search
        else "page"
    )
    path = DIAGNOSTIC_DIR / (
        f"{timestamp}-{competitor.value.casefold()}-{mode}.json"
    )
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Test Firecrawl against one supported Meta Ad Library page."
    )
    parser.add_argument(
        "--competitor",
        default=Competitor.SCRIBE.value,
        help="Scribe, Loom, Camtasia, or WalkMe (default: Scribe)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the credential-free request payload without calling Firecrawl",
    )
    parser.add_argument(
        "--keyword-search",
        action="store_true",
        help="search by competitor name instead of the configured page ID",
    )
    parser.add_argument(
        "--exact-phrase",
        action="store_true",
        help="use exact-phrase matching with --keyword-search",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.exact_phrase and not args.keyword_search:
        print("Invalid input: --exact-phrase requires --keyword-search", file=sys.stderr)
        return 2
    try:
        competitor = resolve_competitor(args.competitor)
    except ValueError as error:
        print(f"Invalid competitor: {error}", file=sys.stderr)
        return 2

    request_payload = build_payload(
        competitor,
        keyword_search=args.keyword_search,
        exact_phrase=args.exact_phrase,
    )
    if args.dry_run:
        print(json.dumps(request_payload, indent=2))
        return 0

    try:
        settings = FirecrawlSettings()
    except ValidationError:
        print("Configuration invalid: set FIRECRAWL_API_KEY in .env", file=sys.stderr)
        return 2

    try:
        response = httpx.post(
            FIRECRAWL_SCRAPE_URL,
            headers={
                "Authorization": (
                    f"Bearer {settings.firecrawl_api_key.get_secret_value()}"
                ),
                "Content-Type": "application/json",
            },
            json=request_payload,
            timeout=100,
        )
        response_payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        print(f"Firecrawl request failed: {type(error).__name__}", file=sys.stderr)
        return 1

    safe_response_payload = redact_secret(
        response_payload,
        settings.firecrawl_api_key.get_secret_value(),
    )
    result_path = write_result(
        competitor,
        safe_response_payload,
        keyword_search=args.keyword_search,
        exact_phrase=args.exact_phrase,
    )
    ad_ids = find_ad_ids(safe_response_payload)
    challenges = find_challenge_markers(safe_response_payload)
    rendered_text = visible_text(safe_response_payload).casefold()
    no_ads_match = any(marker in rendered_text for marker in NO_ADS_MARKERS)
    provider_success = (
        response.is_success
        and isinstance(safe_response_payload, dict)
        and safe_response_payload.get("success") is True
    )

    print(f"competitor: {competitor.value}")
    search_mode = (
        "keyword-exact"
        if args.exact_phrase
        else "keyword"
        if args.keyword_search
        else "page"
    )
    print(f"search_mode: {search_mode}")
    print(f"http_status: {response.status_code}")
    print(f"provider_success: {str(provider_success).lower()}")
    print(f"unique_ad_ids_detected: {len(ad_ids)}")
    print(f"first_10_ad_ids: {', '.join(ad_ids[:10]) or 'none'}")
    print(f"challenge_markers: {', '.join(challenges) or 'none'}")
    print(f"no_ads_match: {str(no_ads_match).lower()}")
    print(f"saved_response: {result_path.resolve()}")

    if not provider_success:
        error = (
            safe_response_payload.get("error", "unknown provider error")
            if isinstance(safe_response_payload, dict)
            else "unexpected provider response"
        )
        print(f"Diagnostic failed: {error}", file=sys.stderr)
        return 1
    if challenges:
        print("Diagnostic failed: Meta returned a login/challenge surface", file=sys.stderr)
        return 1
    if not ad_ids:
        reason = "Meta reported no matching ads" if no_ads_match else "no ad IDs detected"
        print(f"Diagnostic inconclusive: {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
