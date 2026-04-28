from django.urls import path
from . import views
from . import auth_views
from . import watermark_views
from . import stream_views

urlpatterns = [
    # Video endpoints
    path('upload/', views.upload_video, name='upload_video'),
    path('', views.list_videos, name='list_videos'),
    path('<int:video_id>/', views.get_video, name='get_video'),
    path('<int:video_id>/update/', views.update_video, name='update_video'),
    path('<int:video_id>/delete/', views.delete_video, name='delete_video'),
    path('<int:video_id>/refresh/', views.refresh_video_status, name='refresh_video_status'),

    # Auth endpoints
    path('auth/register/', auth_views.register_user, name='auth_register'),
    path('auth/login/', auth_views.login_user, name='auth_login'),
    path('auth/me/', auth_views.get_me, name='auth_me'),

    # Invisible server-side watermarked stream (MP4 only)
    path('<int:video_id>/stream/', stream_views.stream_watermarked, name='stream_watermarked'),

    # Watermark / forensic tracking endpoints
    path('watermark/session/start/', watermark_views.start_session, name='wm_session_start'),
    path('watermark/session/<int:session_id>/end/', watermark_views.end_session, name='wm_session_end'),
    path('watermark/session/<int:session_id>/screen-record/', watermark_views.report_screen_record, name='wm_screen_record'),
    path('watermark/detect/', watermark_views.detect_watermark, name='wm_detect'),
    path('watermark/sessions/', watermark_views.list_sessions, name='wm_sessions_list'),
]
