import logging
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import WatermarkSession

logger = logging.getLogger('watermark')


def _get_client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def start_session(request):
    """Create a new watermark session when a user starts watching a video."""
    video_id = str(request.data.get('video_id', ''))
    device_info = request.data.get('device_info', '')

    if not video_id:
        return Response({'error': 'video_id is required'}, status=status.HTTP_400_BAD_REQUEST)

    session = WatermarkSession.objects.create(
        user=request.user,
        video_id=video_id,
        device_info=device_info,
        ip_address=_get_client_ip(request),
    )

    logger.info(
        '[SESSION START] user=%s (ID=%s) | watermark=%s | video=%s | ip=%s',
        request.user.username, request.user.id,
        session.watermark_text, video_id, session.ip_address,
    )

    return Response({
        'session_id': session.id,
        'watermark_code': session.watermark_code,
        'watermark_text': session.watermark_text,
        'user_id': request.user.id,
        'username': request.user.username,
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def end_session(request, session_id):
    """Mark a watermark session as ended."""
    session = get_object_or_404(WatermarkSession, id=session_id, user=request.user)
    session.ended_at = timezone.now()
    session.save(update_fields=['ended_at'])
    return Response({'status': 'ended', 'session_id': session.id})


@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def report_screen_record(request, session_id):
    """Flag a session as screen-recorded."""
    session = get_object_or_404(WatermarkSession, id=session_id, user=request.user)
    session.screen_recorded = True
    session.save(update_fields=['screen_recorded'])

    logger.warning(
        '[SCREEN RECORD DETECTED] user=%s (ID=%s) | watermark=%s | video=%s | ip=%s',
        request.user.username, request.user.id,
        session.watermark_text, session.video_id, session.ip_address,
    )

    return Response({
        'status': 'flagged',
        'user_id': request.user.id,
        'username': request.user.username,
        'watermark': session.watermark_text,
    })


@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def detect_watermark(request):
    """
    Upload a screenshot or video frame.
    Returns the user who filmed it based on the embedded watermark.
    """
    image_file = request.FILES.get('image')
    if not image_file:
        return Response({'error': 'image file is required (field name: image)'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        from watermark_detect import extract_watermark
        result = extract_watermark(image_file.read())
    except RuntimeError as e:
        return Response({'error': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as e:
        return Response({'error': f'Detection failed: {e}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if result is None:
        return Response({'found': False, 'message': 'No watermark detected in the image'})

    user_id, session_code = result

    session = WatermarkSession.objects.filter(
        user_id=user_id,
        watermark_code=session_code,
    ).select_related('user').first()

    if session:
        logger.warning(
            '[WATERMARK DETECTED] Filmed by user=%s (ID=%s) email=%s | '
            'watermark=%s | video=%s | session_id=%s | watched_at=%s | ip=%s',
            session.user.username, session.user.id, session.user.email,
            session.watermark_text, session.video_id, session.id,
            session.started_at, session.ip_address,
        )
        return Response({
            'found': True,
            'user_id': session.user.id,
            'username': session.user.username,
            'email': session.user.email,
            'video_id': session.video_id,
            'session_id': session.id,
            'watched_at': session.started_at,
            'watermark_text': session.watermark_text,
        })

    logger.warning(
        '[WATERMARK DETECTED] watermark=%s — user introuvable en base',
        f'WM:U{user_id}-{session_code}',
    )
    return Response({
        'found': True,
        'user_id': user_id,
        'session_code': session_code,
        'message': 'Watermark detected but no matching session in database',
    })


@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def list_sessions(request):
    """Admin: list all flagged (screen-recorded) sessions."""
    flagged_only = request.query_params.get('flagged') == '1'
    qs = WatermarkSession.objects.select_related('user')
    if flagged_only:
        qs = qs.filter(screen_recorded=True)
    data = [
        {
            'session_id': s.id,
            'user_id': s.user.id,
            'username': s.user.username,
            'video_id': s.video_id,
            'watermark_text': s.watermark_text,
            'screen_recorded': s.screen_recorded,
            'started_at': s.started_at,
            'ended_at': s.ended_at,
            'device_info': s.device_info,
            'ip_address': s.ip_address,
        }
        for s in qs[:200]
    ]
    return Response(data)
