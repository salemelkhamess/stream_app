"""
Server-side invisible video watermarking using FFmpeg.

Embeds the user ID directly in the video pixels — completely invisible on screen.
Detectable by OCR with extreme contrast boost on a photo taken from the screen.

Architecture:
    Flutter requests /api/videos/<id>/stream/?token=<auth_token>
    Django fetches MP4 from Bunny CDN
    FFmpeg embeds invisible watermark (alpha ~0.03) in the pixels
    Django streams the processed video back to Flutter
    Flutter plays a clean video — no overlay, nothing visible
"""

import os
import subprocess
import tempfile
import logging
import requests

logger = logging.getLogger('watermark')

# Opacity for the forensic watermark.
# 0.03 = invisible but destroyed by camera noise — not detectable.
# 0.25 = imperceptible on moving video content, detectable on filmed photo after OCR boost.
_ALPHA = 0.25


def _ffmpeg_cmd(input_path: str, output_path: str, watermark_text: str) -> list:
    # Escape characters that FFmpeg's drawtext treats as special
    safe = (
        watermark_text
        .replace('\\', '\\\\')
        .replace(':', r'\:')
        .replace("'", r"\'")
    )

    # 3x3 grid = 9 instances across the frame.
    # Large font (30px) + _ALPHA 0.12 = survives camera filming, imperceptible during playback.
    # 3x3 grid of 9 watermark instances covering the entire frame.
    # Each instance drawn twice: white fill + black shadow (3px offset).
    # → Readable on bright backgrounds (shadow) AND dark backgrounds (white fill).
    # → Imperceptible on moving video, detectable by OCR with contrast boost.
    positions = [
        ("w*0.04", "h*0.06"), ("w*0.36", "h*0.06"), ("w*0.68", "h*0.06"),
        ("w*0.04", "h*0.43"), ("w*0.36", "h*0.43"), ("w*0.68", "h*0.43"),
        ("w*0.04", "h*0.80"), ("w*0.36", "h*0.80"), ("w*0.68", "h*0.80"),
    ]
    tiles = []
    for xexpr, yexpr in positions:
        # Black shadow first (visible on light backgrounds like slides)
        tiles.append(
            f"drawtext=text='{safe}'"
            f":fontsize=32:fontcolor=black@{_ALPHA}"
            f":x={xexpr}+3:y={yexpr}+3"
        )
        # White text on top (visible on dark backgrounds)
        tiles.append(
            f"drawtext=text='{safe}'"
            f":fontsize=32:fontcolor=white@{_ALPHA}"
            f":x={xexpr}:y={yexpr}"
        )

    vf = ",".join(tiles)

    return [
        "ffmpeg", "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264",
        "-crf", "20",          # quality — keep it close to original
        "-preset", "veryfast",  # speed priority (streaming use case)
        "-c:a", "copy",
        "-movflags", "+faststart",  # allow progressive download
        output_path,
    ]


def watermark_video(source_url: str, watermark_text: str) -> str:
    """
    Download video from source_url, embed invisible watermark, return path to result.
    Caller is responsible for deleting the returned temp file.

    Raises:
        ValueError  — if source_url is not an MP4 (HLS/m3u8 not supported here)
        RuntimeError — if FFmpeg fails
    """
    if "playlist.m3u8" in source_url or "iframe.mediadelivery.net/embed" in source_url:
        raise ValueError(
            "HLS streams cannot be watermarked server-side with this method. "
            "Use direct MP4 URL."
        )

    logger.info("[FFmpeg] Downloading video for watermarking: %s", source_url[:60])

    # Download to temp file
    tmp_in = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
    try:
        with requests.get(source_url, stream=True, timeout=60) as r:
            r.raise_for_status()
            for chunk in r.iter_content(chunk_size=65536):
                tmp_in.write(chunk)
        tmp_in.close()

        tmp_out = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        tmp_out.close()

        cmd = _ffmpeg_cmd(tmp_in.name, tmp_out.name, watermark_text)
        logger.info("[FFmpeg] Encoding: %s", watermark_text)

        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=300,
        )

        if result.returncode != 0:
            err = result.stderr.decode(errors="replace")[-800:]
            logger.error("[FFmpeg] Failed: %s", err)
            raise RuntimeError(f"FFmpeg encoding failed: {err}")

        logger.info("[FFmpeg] Done → %s", tmp_out.name)
        return tmp_out.name

    finally:
        try:
            os.unlink(tmp_in.name)
        except OSError:
            pass
