import hashlib
import subprocess
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

import httpx
import imageio_ffmpeg

from guidde_creative_analyzer.creative import _winner_human_message
from guidde_creative_analyzer.media import (
    WinnerVisualEvidence,
    extract_video_frames,
    load_winner_visual_evidence,
)
from guidde_creative_analyzer.registry import Competitor, resolve_page
from guidde_creative_analyzer.retrieval import (
    AdCandidate,
    CandidateProvenance,
    CreativeFormat,
    MediaAsset,
    MediaKind,
)

RETRIEVED_AT = datetime(2026, 8, 13, 12, tzinfo=UTC)
JPEG = b"\xff\xd8\xffmock-jpeg"
PNG = b"\x89PNG\r\n\x1a\nmock-png"


def candidate_with_media(*assets: MediaAsset) -> AdCandidate:
    page = resolve_page(Competitor.SCRIBE)
    return AdCandidate(
        ad_id="visual-ad",
        competitor=Competitor.SCRIBE,
        page_id=page.advertiser_page_ids[0],
        page_name="Scribe",
        creative_format=(
            CreativeFormat.VIDEO
            if assets and assets[0].kind is MediaKind.VIDEO
            else CreativeFormat.IMAGE
        ),
        ad_delivery_start_time=RETRIEVED_AT,
        ad_delivery_stop_time=None,
        days_running=0,
        bodies=("Source ad",),
        link_captions=(),
        link_descriptions=(),
        link_titles=(),
        publisher_platforms=("FACEBOOK",),
        media_assets=assets,
        provenance=CandidateProvenance(
            provider="firecrawl",
            api_version="v2",
            source_url="https://www.facebook.com/ads/library/?id=visual-ad",
            retrieved_at=RETRIEVED_AT,
            country="US",
            lookback_days=30,
        ),
    )


class WinnerMediaTests(unittest.TestCase):
    def test_actual_meta_cdn_image_is_hashed_and_available(self) -> None:
        asset = MediaAsset(
            kind="image",
            source_url="https://scontent-lax3-1.xx.fbcdn.net/ad.jpg",
            position=1,
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=JPEG, request=request)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = load_winner_visual_evidence(
                candidate_with_media(asset),
                client=client,
            )

        self.assertEqual(result.status, "available")
        self.assertEqual(len(result.images), 1)
        self.assertEqual(result.images[0].content, JPEG)
        self.assertEqual(result.images[0].mime_type, "image/jpeg")
        self.assertEqual(result.images[0].sha256, hashlib.sha256(JPEG).hexdigest())

    def test_unapproved_media_host_is_not_downloaded(self) -> None:
        requests: list[httpx.Request] = []
        asset = MediaAsset(
            kind="image",
            source_url="https://example.com/ad.jpg",
            position=1,
        )

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, content=JPEG, request=request)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = load_winner_visual_evidence(
                candidate_with_media(asset),
                client=client,
            )

        self.assertEqual(result.status, "unavailable")
        self.assertEqual(requests, [])
        self.assertIn("approved Meta CDN", result.limitations[0])

    def test_video_is_supplied_as_representative_frames(self) -> None:
        asset = MediaAsset(
            kind="video",
            source_url="https://video-lax3-1.xx.fbcdn.net/ad.mp4",
            preview_url="https://scontent-lax3-1.xx.fbcdn.net/preview.jpg",
            position=1,
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"mock-video", request=request)

        with (
            httpx.Client(transport=httpx.MockTransport(handler)) as client,
            patch(
                "guidde_creative_analyzer.media.extract_video_frames",
                return_value=((1.0, PNG), (5.0, PNG), (9.0, PNG)),
            ),
        ):
            result = load_winner_visual_evidence(
                candidate_with_media(asset),
                client=client,
            )

        self.assertEqual(result.status, "partial")
        self.assertEqual(
            [image.frame_time_seconds for image in result.images],
            [1.0, 5.0, 9.0],
        )
        self.assertTrue(
            all(image.source_media_kind is MediaKind.VIDEO for image in result.images)
        )
        self.assertIn("audio, full motion", result.limitations[0])

    def test_multimodal_message_labels_and_embeds_visual_evidence(self) -> None:
        asset = MediaAsset(
            kind="image",
            source_url="https://scontent-lax3-1.xx.fbcdn.net/ad.jpg",
            position=1,
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=JPEG, request=request)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            evidence = load_winner_visual_evidence(
                candidate_with_media(asset),
                client=client,
            )

        message = _winner_human_message({"source": "test"}, evidence)
        self.assertEqual(len(message.content), 3)
        self.assertIn("visual-01", message.content[1]["text"])
        image_url = message.content[2]["image_url"]["url"]
        self.assertTrue(image_url.startswith("data:image/jpeg;base64,"))

    def test_bundled_ffmpeg_extracts_three_png_frames(self) -> None:
        executable = imageio_ffmpeg.get_ffmpeg_exe()
        generated = subprocess.run(
            [
                executable,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=64x64:d=2",
                "-c:v",
                "mpeg4",
                "-movflags",
                "frag_keyframe+empty_moov",
                "-f",
                "mp4",
                "pipe:1",
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )

        frames = extract_video_frames(generated.stdout)

        self.assertEqual(len(frames), 3)
        self.assertTrue(all(content.startswith(b"\x89PNG") for _, content in frames))


if __name__ == "__main__":
    unittest.main()
