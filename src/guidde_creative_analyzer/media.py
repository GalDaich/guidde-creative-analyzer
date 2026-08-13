from __future__ import annotations

import hashlib
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx
import imageio_ffmpeg
from pydantic import BaseModel, ConfigDict, Field

from guidde_creative_analyzer.retrieval import AdCandidate, MediaAsset, MediaKind

MAX_VISUAL_INPUTS = 5
VIDEO_FRAME_COUNT = 3
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_VIDEO_BYTES = 40 * 1024 * 1024
ALLOWED_MEDIA_HOST_SUFFIXES = (".fbcdn.net", ".fbsbx.com")


class VisualEvidenceImage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str
    source_media_kind: MediaKind
    source_url: str
    source_position: int
    frame_time_seconds: float | None = None
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]
    extension: Literal["jpg", "png", "webp"]
    byte_size: int
    sha256: str
    content: bytes = Field(exclude=True, repr=False)


class WinnerVisualEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["available", "partial", "unavailable"]
    attempted_asset_count: int
    images: tuple[VisualEvidenceImage, ...]
    limitations: tuple[str, ...]

    def metadata(self) -> dict[str, object]:
        return {
            "status": self.status,
            "attempted_asset_count": self.attempted_asset_count,
            "limitations": list(self.limitations),
            "images": [
                image.model_dump(mode="json", exclude={"content"})
                for image in self.images
            ],
        }


class MediaResolutionError(RuntimeError):
    """Safe winner-media failure with no provider credential."""


def load_winner_visual_evidence(
    candidate: AdCandidate,
    *,
    client: httpx.Client | None = None,
) -> WinnerVisualEvidence:
    """Resolve bounded visual evidence for one selected ad."""

    if not candidate.media_assets:
        return WinnerVisualEvidence(
            status="unavailable",
            attempted_asset_count=0,
            images=(),
            limitations=(
                "The selected provider returned no usable media references for the winner.",
            ),
        )

    owns_client = client is None
    http_client = client or httpx.Client(timeout=30.0, follow_redirects=True)
    images: list[VisualEvidenceImage] = []
    limitations: list[str] = []
    attempted = 0
    try:
        for asset in candidate.media_assets:
            if len(images) >= MAX_VISUAL_INPUTS:
                limitations.append(
                    f"Visual inputs were capped at {MAX_VISUAL_INPUTS}; additional winner media was not inspected."
                )
                break
            attempted += 1
            try:
                if asset.kind is MediaKind.IMAGE:
                    content = _download_media(
                        http_client,
                        asset.source_url,
                        max_bytes=MAX_IMAGE_BYTES,
                    )
                    mime_type, extension = _image_type(content)
                    images.append(
                        _visual_image(
                            content,
                            kind=asset.kind,
                            source_url=asset.source_url,
                            source_position=asset.position,
                            mime_type=mime_type,
                            extension=extension,
                            sequence=len(images) + 1,
                        )
                    )
                    continue

                video = _download_media(
                    http_client,
                    asset.source_url,
                    max_bytes=MAX_VIDEO_BYTES,
                )
                frames = extract_video_frames(video)
                for frame_time, content in frames:
                    if len(images) >= MAX_VISUAL_INPUTS:
                        break
                    images.append(
                        _visual_image(
                            content,
                            kind=asset.kind,
                            source_url=asset.source_url,
                            source_position=asset.position,
                            mime_type="image/png",
                            extension="png",
                            sequence=len(images) + 1,
                            frame_time_seconds=frame_time,
                        )
                    )
                limitations.append(
                    f"Video at position {asset.position} was reviewed through "
                    f"{len(frames)} representative still frames; audio, full motion, "
                    "pacing, and unseen transitions were not available."
                )
                if len(frames) < VIDEO_FRAME_COUNT:
                    limitations.append(
                        f"Video at position {asset.position} yielded only {len(frames)} representative frames."
                    )
            except Exception as error:
                preview = _load_video_preview(http_client, asset, len(images) + 1)
                if preview is not None and len(images) < MAX_VISUAL_INPUTS:
                    images.append(preview)
                    limitations.append(
                        f"Video at position {asset.position} could not be sampled; its actual preview image was used. {_safe_error(error)}"
                    )
                else:
                    limitations.append(
                        f"Media at position {asset.position} could not be resolved. {_safe_error(error)}"
                    )
    finally:
        if owns_client:
            http_client.close()

    if not images:
        status: Literal["available", "partial", "unavailable"] = "unavailable"
    elif limitations:
        status = "partial"
    else:
        status = "available"
    return WinnerVisualEvidence(
        status=status,
        attempted_asset_count=attempted,
        images=tuple(images),
        limitations=tuple(limitations),
    )


def extract_video_frames(video: bytes) -> tuple[tuple[float, bytes], ...]:
    """Extract three representative PNG frames using the bundled FFmpeg binary."""

    if not video:
        raise MediaResolutionError("video response was empty")
    with tempfile.TemporaryDirectory(prefix="guidde-winner-video-") as directory:
        video_path = Path(directory) / "winner-video.mp4"
        video_path.write_bytes(video)
        reader: Iterator[object] = imageio_ffmpeg.read_frames(str(video_path))
        try:
            metadata = next(reader)
        except (OSError, StopIteration) as error:
            raise MediaResolutionError("FFmpeg could not read winner video metadata") from error
        finally:
            close = getattr(reader, "close", None)
            if close is not None:
                close()
        if not isinstance(metadata, dict):
            raise MediaResolutionError("FFmpeg returned invalid winner video metadata")
        duration_value = metadata.get("duration")
        try:
            duration = float(duration_value)
        except (TypeError, ValueError) as error:
            raise MediaResolutionError("winner video duration is unavailable") from error
        if duration <= 0:
            raise MediaResolutionError("winner video duration is unavailable")

        targets = tuple(round(duration * fraction, 3) for fraction in (0.1, 0.5, 0.9))
        executable = imageio_ffmpeg.get_ffmpeg_exe()
        frames: list[tuple[float, bytes]] = []
        for target in targets:
            process = subprocess.run(
                [
                    executable,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-ss",
                    str(target),
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "pipe:1",
                ],
                capture_output=True,
                check=False,
                timeout=30,
            )
            if process.returncode == 0 and process.stdout.startswith(b"\x89PNG"):
                frames.append((target, process.stdout))
        if not frames:
            raise MediaResolutionError("FFmpeg produced no representative video frames")
        return tuple(frames)


def _load_video_preview(
    client: httpx.Client,
    asset: MediaAsset,
    sequence: int,
) -> VisualEvidenceImage | None:
    if asset.kind is not MediaKind.VIDEO or asset.preview_url is None:
        return None
    try:
        content = _download_media(client, asset.preview_url, max_bytes=MAX_IMAGE_BYTES)
        mime_type, extension = _image_type(content)
    except Exception:
        return None
    return _visual_image(
        content,
        kind=asset.kind,
        source_url=asset.preview_url,
        source_position=asset.position,
        mime_type=mime_type,
        extension=extension,
        sequence=sequence,
    )


def _download_media(client: httpx.Client, url: str, *, max_bytes: int) -> bytes:
    _validate_media_url(url)
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            _validate_media_url(str(response.url))
            declared_size = response.headers.get("content-length")
            if declared_size is not None and int(declared_size) > max_bytes:
                raise MediaResolutionError("media exceeds the configured byte limit")
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise MediaResolutionError("media exceeds the configured byte limit")
                chunks.append(chunk)
    except (httpx.HTTPError, ValueError) as error:
        raise MediaResolutionError(
            f"media download failed: {error.__class__.__name__}"
        ) from error
    content = b"".join(chunks)
    if not content:
        raise MediaResolutionError("media response was empty")
    return content


def _validate_media_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or not any(
        host.endswith(suffix) for suffix in ALLOWED_MEDIA_HOST_SUFFIXES
    ):
        raise MediaResolutionError("media URL is not an approved Meta CDN URL")


def _image_type(
    content: bytes,
) -> tuple[
    Literal["image/jpeg", "image/png", "image/webp"],
    Literal["jpg", "png", "webp"],
]:
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise MediaResolutionError("media response is not a supported image")


def _visual_image(
    content: bytes,
    *,
    kind: MediaKind,
    source_url: str,
    source_position: int,
    mime_type: Literal["image/jpeg", "image/png", "image/webp"],
    extension: Literal["jpg", "png", "webp"],
    sequence: int,
    frame_time_seconds: float | None = None,
) -> VisualEvidenceImage:
    return VisualEvidenceImage(
        evidence_id=f"visual-{sequence:02d}",
        source_media_kind=kind,
        source_url=source_url,
        source_position=source_position,
        frame_time_seconds=frame_time_seconds,
        mime_type=mime_type,
        extension=extension,
        byte_size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        content=content,
    )


def _safe_error(error: Exception) -> str:
    message = " ".join(str(error).split())[:180]
    return f"{error.__class__.__name__}: {message}" if message else error.__class__.__name__
