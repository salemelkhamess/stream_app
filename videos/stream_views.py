"""
Watermarked video stream endpoint.

GET /api/videos/<id>/stream/
    Header: Authorization: Token <token>

Returns the video with an invisible pixel-level watermark (via FFmpeg).
The screen shows a perfectly clean video — no text, no overlay.
"""

import os
import logging
from django.http import FileResponse, StreamingHttpResponse
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404

from .models import Video, WatermarkSession

logger = logging.getLogger('watermark')


@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def stream_watermarked(request, video_id):
    """
    Stream a video with an invisible server-side watermark embedded by FFmpeg.
    Works only for direct MP4 URLs (not HLS/iframe).
    """
    video = get_object_or_404(Video, id=video_id)

    # Only works with direct MP4 — not Bunny HLS iframe
    video_url = video.video_url
    if "m3u8" in video_url or "iframe.mediadelivery.net/embed" in video_url:
        return Response(
            {
                "error": "HLS streams must use the Bunny iframe directly.",
                "hint": "Use the embed URL in a WebView — server-side watermarking applies to MP4 only.",
                "video_url": video_url,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Create or reuse a watermark session for this viewing
    from watermark_detect import _PATTERN
    import secrets

    _WM_CHARS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
    code = ''.join(secrets.choice(_WM_CHARS) for _ in range(6))

    def _get_ip(req):
        fwd = req.META.get('HTTP_X_FORWARDED_FOR')
        return fwd.split(',')[0].strip() if fwd else req.META.get('REMOTE_ADDR')

    session = WatermarkSession.objects.create(
        user=request.user,
        video_id=str(video.id),
        watermark_code=code,
        device_info=request.META.get('HTTP_USER_AGENT', ''),
        ip_address=_get_ip(request),
    )

    watermark_text = session.watermark_text

    logger.info(
        '[STREAM] user=%s (ID=%s) | watermark=%s | video=%s',
        request.user.username, request.user.id, watermark_text, video_id,
    )

    # Run FFmpeg watermarking
    try:
        from video_watermark_ffmpeg import watermark_video
        output_path = watermark_video(video_url, watermark_text)
    except ValueError as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except RuntimeError as e:
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # Stream the watermarked file then clean up
    def _file_iterator(path, chunk=65536):
        try:
            with open(path, 'rb') as f:
                while True:
                    data = f.read(chunk)
                    if not data:
                        break
                    yield data
        finally:
            try:
                os.unlink(path)
                logger.info('[STREAM] Temp file cleaned up: %s', path)
            except OSError:
                pass

    response = StreamingHttpResponse(
        _file_iterator(output_path),
        content_type='video/mp4',
    )
    response['Content-Disposition'] = f'inline; filename="video_{video_id}.mp4"'
    response['X-Watermark-Session'] = str(session.id)
    return response
