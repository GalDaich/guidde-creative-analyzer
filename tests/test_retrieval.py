import json
import unittest
from datetime import UTC, datetime
from threading import Barrier
from urllib.parse import parse_qs

import httpx

from guidde_creative_analyzer.config import RetrievalProvider, RunInput
from guidde_creative_analyzer.registry import Competitor, resolve_page
from guidde_creative_analyzer.retrieval import (
    META_ADS_ENDPOINT,
    FIRECRAWL_SCRAPE_ENDPOINT,
    CreativeFormat,
    FirecrawlRetrievalError,
    MetaRetrievalError,
    build_firecrawl_payload,
    build_firecrawl_search_url,
    build_request_params,
    fetch_ads,
    fetch_meta_ads,
    normalize_candidates,
    normalize_format,
)

RETRIEVED_AT = datetime(2026, 8, 13, 12, tzinfo=UTC)


def raw_ad(
    ad_id: str,
    *,
    start: str = "2026-08-03T12:00:00+00:00",
    page_id: str | None = None,
    platforms: list[str] | None = None,
    media_type: str | None = "IMAGE",
) -> dict[str, object]:
    item: dict[str, object] = {
        "id": ad_id,
        "page_id": (
            page_id
            or resolve_page(Competitor.SCRIBE).advertiser_page_ids[0]
        ),
        "page_name": "Scribe",
        "ad_delivery_start_time": start,
        "ad_snapshot_url": f"https://www.facebook.com/ads/library/?id={ad_id}",
        "publisher_platforms": platforms or ["facebook"],
        "ad_creative_bodies": [f"Body {ad_id}"],
    }
    if media_type is not None:
        item["media_type"] = media_type
    return item


def firecrawl_record(
    ad_id: str,
    *,
    page_id: str,
    page_name: str,
    body: str,
    start: datetime | None = None,
    media_field: str = "images",
    link_url: str = "https://www.atlassian.com/software/loom",
) -> dict[str, object]:
    media: dict[str, object] = {"images": [], "videos": [], "cards": []}
    if media_field == "videos":
        media[media_field] = [
            {
                "video_hd_url": "https://video-lax3-1.xx.fbcdn.net/ad.mp4",
                "video_preview_image_url": (
                    "https://scontent-lax3-1.xx.fbcdn.net/ad-preview.jpg"
                ),
            }
        ]
    else:
        media[media_field] = [
            {
                "original_image_url": (
                    "https://scontent-lax3-1.xx.fbcdn.net/ad-image.jpg"
                )
            }
        ]
    return {
        "ad_archive_id": ad_id,
        "page_id": page_id,
        "page_name": page_name,
        "start_date": int((start or datetime(2026, 8, 3, 12, tzinfo=UTC)).timestamp()),
        "end_date": int(RETRIEVED_AT.timestamp()),
        "publisher_platform": ["FACEBOOK", "INSTAGRAM"],
        "snapshot": {
            "page_name": page_name,
            "body": {"text": body},
            "caption": "Product caption",
            "link_description": "Product description",
            "title": "Product title",
            "link_url": link_url,
            "cta_text": "Learn More",
            **media,
        },
    }


def firecrawl_html(records: list[dict[str, object]]) -> str:
    payload = {
        "ad_library_main": {
            "search_results_connection": {
                "count": len(records),
                "edges": [{"node": {"collated_results": records}}],
            }
        }
    }
    return (
        '<html><script type="application/json" data-sjs="">'
        + json.dumps(payload)
        + "</script></html>"
    )


class RequestAndPaginationTests(unittest.TestCase):
    def test_request_is_scoped_to_page_us_and_facebook(self) -> None:
        page = resolve_page(Competitor.SCRIBE)
        params = build_request_params(page, delivery_date_min="2026-07-14")

        self.assertEqual(
            params["search_page_ids"],
            json.dumps(list(page.advertiser_page_ids)),
        )
        self.assertEqual(params["ad_reached_countries"], '["US"]')
        self.assertEqual(params["publisher_platforms"], '["FACEBOOK"]')
        self.assertEqual(params["ad_type"], "ALL")
        self.assertEqual(params["limit"], 10)
        self.assertEqual(params["ad_delivery_date_min"], "2026-07-14")
        self.assertNotIn("access_token", params)

    def test_walkme_request_uses_both_verified_advertiser_ids(self) -> None:
        page = resolve_page(Competitor.WALKME)
        params = build_request_params(page)

        self.assertEqual(
            json.loads(str(params["search_page_ids"])),
            ["180728395378883", "652803181257722"],
        )

    def test_cursor_pagination_stops_at_ten_for_one_competitor(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            query = parse_qs(request.url.query.decode())
            if "after" not in query:
                return httpx.Response(
                    200,
                    json={
                        "data": [raw_ad(str(index)) for index in range(1, 7)],
                        "paging": {
                            "cursors": {"after": "cursor-1"},
                            "next": "https://graph.facebook.com/next",
                        },
                    },
                )
            return httpx.Response(
                200,
                json={"data": [raw_ad(str(index)) for index in range(7, 13)]},
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_meta_ads(
                RunInput(competitors=["Scribe"]),
                "test-token",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        self.assertEqual(len(requests), 2)
        self.assertEqual(len(result.candidates), 10)
        self.assertEqual(result.requests[0].raw_items_received, 10)
        self.assertEqual(result.requests[0].pages_fetched, 2)
        self.assertEqual(
            parse_qs(requests[1].url.query.decode())["after"], ["cursor-1"]
        )
        self.assertEqual(
            requests[0].url.copy_with(query=None), httpx.URL(META_ADS_ENDPOINT)
        )
        self.assertNotIn("test-token", str(requests[0].url))
        self.assertEqual(requests[0].headers["Authorization"], "Bearer test-token")

    def test_lookback_is_sent_upstream_but_local_filter_remains_authoritative(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "data": [
                        raw_ad("inside", start="2026-08-07T12:00:00Z"),
                        raw_ad("outside", start="2026-08-06T11:59:59Z"),
                    ]
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_meta_ads(
                RunInput(competitors=["Scribe"], lookback_days=7),
                "test-token",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        query = parse_qs(requests[0].url.query.decode())
        self.assertEqual(query["ad_delivery_date_min"], ["2026-08-06"])
        self.assertEqual([item.ad_id for item in result.candidates], ["inside"])
        self.assertEqual(result.exclusions[0].ad_id, "outside")

    def test_persisted_source_url_never_uses_credential_bearing_snapshot_url(self) -> None:
        item = raw_ad("safe-source")
        item["ad_snapshot_url"] = (
            "https://www.facebook.com/ads/archive/render_ad/"
            "?id=safe-source&access_token=secret-token"
        )

        candidates, _ = normalize_candidates(
            [(Competitor.SCRIBE, [item])],
            retrieved_at=RETRIEVED_AT,
        )

        self.assertEqual(
            candidates[0].provenance.source_url,
            "https://www.facebook.com/ads/library/?id=safe-source",
        )
        self.assertNotIn("secret-token", candidates[0].model_dump_json())

    def test_api_failure_is_actionable_and_does_not_return_fixtures(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                400,
                json={"error": {"message": "Invalid OAuth access token.", "code": 190}},
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaisesRegex(
                MetaRetrievalError,
                "API code 190.*Verify META_ACCESS_TOKEN",
            ):
                fetch_meta_ads(
                    RunInput(competitors=["Scribe"]),
                    "secret-not-in-error",
                    client=client,
                    retrieved_at=RETRIEVED_AT,
                )

    def test_meta_paginates_past_unrelated_atlassian_ads_for_loom(self) -> None:
        requests: list[httpx.Request] = []
        loom_page_id = resolve_page(Competitor.LOOM).advertiser_page_ids[0]

        def loom_ad(ad_id: str, body: str) -> dict[str, object]:
            return raw_ad(ad_id, page_id=loom_page_id) | {
                "page_name": "Atlassian",
                "ad_creative_bodies": [body],
            }

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            query = parse_qs(request.url.query.decode())
            if "after" not in query:
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            loom_ad(f"jira-{index}", "Plan work with Jira.")
                            for index in range(10)
                        ],
                        "paging": {
                            "cursors": {"after": "loom-cursor"},
                            "next": "https://graph.facebook.com/next",
                        },
                    },
                )
            return httpx.Response(
                200,
                json={"data": [loom_ad("loom-ad", "Record a Loom video.")]},
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_meta_ads(
                RunInput(
                    competitors=["Loom"],
                    provider="meta_ad_library",
                ),
                "meta-token",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        self.assertEqual(len(requests), 2)
        self.assertEqual([item.ad_id for item in result.candidates], ["loom-ad"])
        self.assertEqual(len(result.exclusions), 10)
        self.assertTrue(
            all("explicit Loom" in item.reason for item in result.exclusions)
        )


class FirecrawlRetrievalTests(unittest.TestCase):
    def test_request_is_exact_phrase_bounded_and_credential_safe(self) -> None:
        search_url = build_firecrawl_search_url(Competitor.LOOM)
        query = parse_qs(httpx.URL(search_url).query.decode())
        payload = build_firecrawl_payload(search_url)

        self.assertEqual(query["q"], ["Loom"])
        self.assertEqual(query["search_type"], ["keyword_exact_phrase"])
        self.assertEqual(query["country"], ["US"])
        self.assertEqual(payload["formats"], ["markdown", "rawHtml"])
        self.assertFalse(payload["blockAds"])
        self.assertEqual(len(payload["actions"]), 7)
        self.assertNotIn("api", json.dumps(payload).casefold())

    def test_router_filters_advertiser_identity_and_maps_structured_fields(self) -> None:
        records = [
            firecrawl_record(
                "accepted",
                page_id="115407078489594",
                page_name="Atlassian",
                body="Record a Loom and share it with your team.",
                media_field="videos",
            ),
            firecrawl_record(
                "jira",
                page_id="115407078489594",
                page_name="Atlassian",
                body="Plan projects in Jira.",
                link_url="https://www.atlassian.com/software/jira",
            ),
            firecrawl_record(
                "fruit",
                page_id="999",
                page_name="Fruit of the Loom",
                body="Shop Loom products.",
            ),
        ]
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "rawHtml": firecrawl_html(records),
                        "markdown": "Meta Ad Library results",
                        "metadata": {
                            "scrapeId": "scrape-123",
                            "creditsUsed": 1,
                        },
                    },
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_ads(
                RunInput(
                    competitors=["Loom"],
                    lookback_days=30,
                    provider="firecrawl",
                ),
                "firecrawl-secret",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].url, httpx.URL(FIRECRAWL_SCRAPE_ENDPOINT))
        self.assertEqual(
            requests[0].headers["Authorization"], "Bearer firecrawl-secret"
        )
        self.assertNotIn("firecrawl-secret", str(requests[0].url))
        self.assertEqual(result.provider, RetrievalProvider.FIRECRAWL)
        self.assertEqual([item.ad_id for item in result.candidates], ["accepted"])
        candidate = result.candidates[0]
        self.assertEqual(candidate.page_name, "Atlassian")
        self.assertEqual(candidate.creative_format, CreativeFormat.VIDEO)
        self.assertEqual(len(candidate.media_assets), 1)
        self.assertEqual(candidate.media_assets[0].kind, "video")
        self.assertEqual(
            candidate.media_assets[0].preview_url,
            "https://scontent-lax3-1.xx.fbcdn.net/ad-preview.jpg",
        )
        self.assertEqual(candidate.cta_texts, ("Learn More",))
        self.assertEqual(
            candidate.destination_urls,
            ("https://www.atlassian.com/software/loom",),
        )
        self.assertEqual(candidate.provenance.provider, RetrievalProvider.FIRECRAWL)
        self.assertEqual(result.requests[0].scrape_id, "scrape-123")
        self.assertEqual(result.requests[0].credits_used, 1)
        self.assertEqual(len(result.exclusions), 2)
        self.assertIn("explicit Loom", result.exclusions[0].reason)
        self.assertIn("allowlist", result.exclusions[1].reason)
        self.assertNotIn("firecrawl-secret", result.model_dump_json())

    def test_competitor_scrapes_run_in_parallel_and_preserve_input_order(self) -> None:
        barrier = Barrier(2)
        page_by_name = {
            "Scribe": resolve_page(Competitor.SCRIBE),
            "Camtasia": resolve_page(Competitor.CAMTASIA),
        }

        def handler(request: httpx.Request) -> httpx.Response:
            request_payload = json.loads(request.content)
            search_url = str(request_payload["url"])
            competitor_name = parse_qs(httpx.URL(search_url).query.decode())["q"][0]
            barrier.wait(timeout=2)
            page = page_by_name[competitor_name]
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "rawHtml": firecrawl_html(
                            [
                                firecrawl_record(
                                    f"{competitor_name.casefold()}-ad",
                                    page_id=page.advertiser_page_ids[0],
                                    page_name=competitor_name,
                                    body=f"{competitor_name} product ad",
                                    link_url=page.advertiser_public_url,
                                )
                            ]
                        ),
                        "markdown": "Meta Ad Library results",
                        "metadata": {},
                    },
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_ads(
                RunInput(
                    competitors=["Camtasia", "Scribe"],
                    provider="firecrawl",
                ),
                "firecrawl-secret",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        self.assertEqual(
            [request.competitor for request in result.requests],
            [Competitor.CAMTASIA, Competitor.SCRIBE],
        )
        self.assertEqual(
            [candidate.competitor for candidate in result.candidates],
            [Competitor.CAMTASIA, Competitor.SCRIBE],
        )

    def test_lookback_and_deduplication_run_before_ten_ad_cap(self) -> None:
        page_id = "110376044484488"
        records = [
            firecrawl_record(
                "old",
                page_id=page_id,
                page_name="Scribe",
                body="Scribe old ad",
                start=datetime(2026, 6, 1, tzinfo=UTC),
            ),
            *[
                firecrawl_record(
                    f"current-{index}",
                    page_id=page_id,
                    page_name="Scribe",
                    body=f"Scribe current ad {index}",
                )
                for index in range(11)
            ],
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "rawHtml": firecrawl_html(records),
                        "markdown": "Meta Ad Library results",
                        "metadata": {},
                    },
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_ads(
                RunInput(
                    competitors=["Scribe"],
                    lookback_days=30,
                    provider="firecrawl",
                ),
                "firecrawl-secret",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        self.assertEqual(len(result.candidates), 10)
        reasons = [item.reason for item in result.exclusions]
        self.assertTrue(any("lookback" in reason for reason in reasons))
        self.assertTrue(any("limit of 10" in reason for reason in reasons))

    def test_dynamic_carousel_uses_card_copy_instead_of_template_tokens(self) -> None:
        record = firecrawl_record(
            "dynamic",
            page_id="110376044484488",
            page_name="Scribe",
            body="{{product.brand}}",
        )
        snapshot = record["snapshot"]
        assert isinstance(snapshot, dict)
        snapshot["images"] = []
        snapshot["title"] = "{{product.name}}"
        snapshot["cards"] = [
            {
                "body": "Record the process once and share the guide.",
                "title": "Still writing documentation by hand?",
                "link_description": "Loved by teams that document workflows.",
                "link_url": "https://scribe.com/lp/documentation-sops",
                "cta_text": "Learn More",
                "original_image_url": (
                    "https://scontent-lax3-1.xx.fbcdn.net/carousel-card.jpg"
                ),
            }
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "rawHtml": firecrawl_html([record]),
                        "markdown": "Meta Ad Library results",
                        "metadata": {},
                    },
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_ads(
                RunInput(competitors=["Scribe"], provider="firecrawl"),
                "firecrawl-secret",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        candidate = result.candidates[0]
        self.assertEqual(candidate.creative_format, CreativeFormat.CAROUSEL)
        self.assertEqual(
            candidate.bodies,
            ("Record the process once and share the guide.",),
        )
        self.assertEqual(
            candidate.link_titles,
            ("Still writing documentation by hand?",),
        )
        self.assertNotIn("{{", candidate.model_dump_json())
        self.assertEqual(len(candidate.media_assets), 1)
        self.assertEqual(candidate.media_assets[0].position, 1)

    def test_schema_drift_fails_instead_of_returning_an_empty_result(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "rawHtml": "<html>changed</html>",
                        "markdown": "Meta Ad Library",
                        "metadata": {},
                    },
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaisesRegex(
                FirecrawlRetrievalError,
                "structured ad connection was missing",
            ):
                fetch_ads(
                    RunInput(competitors=["Scribe"], provider="firecrawl"),
                    "secret-not-in-error",
                    client=client,
                    retrieved_at=RETRIEVED_AT,
                )

    def test_provider_error_cannot_echo_the_firecrawl_key(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                401,
                json={"success": False, "error": "bad secret-key"},
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(FirecrawlRetrievalError) as context:
                fetch_ads(
                    RunInput(competitors=["Scribe"], provider="firecrawl"),
                    "secret-key",
                    client=client,
                    retrieved_at=RETRIEVED_AT,
                )

        self.assertNotIn("secret-key", str(context.exception))
        self.assertIn("[REDACTED]", str(context.exception))

    def test_router_preserves_direct_meta_adapter(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": [raw_ad("meta-ad")]})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = fetch_ads(
                RunInput(
                    competitors=["Scribe"],
                    provider="meta_ad_library",
                ),
                "meta-token",
                client=client,
                retrieved_at=RETRIEVED_AT,
            )

        self.assertEqual(result.provider, RetrievalProvider.META_AD_LIBRARY)
        self.assertEqual([item.ad_id for item in result.candidates], ["meta-ad"])


class NormalizationTests(unittest.TestCase):
    def test_formats_normalize_to_supported_values_or_unknown(self) -> None:
        self.assertEqual(normalize_format({"media_type": "photo"}), CreativeFormat.IMAGE)
        self.assertEqual(normalize_format({"ad_format": "reel"}), CreativeFormat.VIDEO)
        self.assertEqual(
            normalize_format({"creative_format": "multi-image"}),
            CreativeFormat.CAROUSEL,
        )
        self.assertEqual(normalize_format({}), CreativeFormat.UNKNOWN)

    def test_lookback_is_authoritative_deduplicates_and_uses_one_timestamp(self) -> None:
        raw_items = [
            raw_ad("eligible", start="2026-08-03T12:00:00Z", media_type="video"),
            raw_ad("boundary", start="2026-07-14T12:00:00Z", media_type="carousel"),
            raw_ad("old", start="2026-07-14T11:59:59Z"),
            raw_ad("eligible", start="2026-08-12T12:00:00Z"),
            raw_ad("missing-date", start=""),
        ]

        candidates, exclusions = normalize_candidates(
            [(Competitor.SCRIBE, raw_items)],
            retrieved_at=RETRIEVED_AT,
            lookback_days=30,
        )

        self.assertEqual([item.ad_id for item in candidates], ["eligible", "boundary"])
        self.assertEqual([item.days_running for item in candidates], [10, 30])
        self.assertTrue(
            all(item.provenance.retrieved_at == RETRIEVED_AT for item in candidates)
        )
        self.assertEqual(
            [item.reason for item in exclusions],
            [
                "ad_delivery_start_time is outside the configured lookback window",
                "duplicate ad ID",
                "missing or invalid ad_delivery_start_time",
            ],
        )

    def test_page_platform_and_future_date_are_excluded_with_reasons(self) -> None:
        raw_items = [
            raw_ad("wrong-page", page_id="999"),
            raw_ad("instagram", platforms=["instagram"]),
            raw_ad("future", start="2026-08-14T12:00:00Z"),
        ]

        candidates, exclusions = normalize_candidates(
            [(Competitor.SCRIBE, raw_items)],
            retrieved_at=RETRIEVED_AT,
        )

        self.assertEqual(candidates, [])
        self.assertEqual(len(exclusions), 3)
        self.assertIn("allowlist", exclusions[0].reason)
        self.assertEqual(exclusions[1].reason, "ad was not delivered on Facebook")
        self.assertIn("after retrieval", exclusions[2].reason)


if __name__ == "__main__":
    unittest.main()
