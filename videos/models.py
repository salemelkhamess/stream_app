import secrets
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

_WM_CHARS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'


def _generate_watermark_code():
    return ''.join(secrets.choice(_WM_CHARS) for _ in range(6))


class WatermarkSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='watermark_sessions')
    video_id = models.CharField(max_length=100)
    watermark_code = models.CharField(max_length=10, default=_generate_watermark_code)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    screen_recorded = models.BooleanField(default=False)
    device_info = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-started_at']

    @property
    def watermark_text(self):
        return f'WM:U{self.user.id}-{self.watermark_code}'

    def __str__(self):
        return f'{self.user.username} | {self.watermark_text} | {self.started_at:%Y-%m-%d %H:%M}'


class Video(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    bunny_video_id = models.CharField(max_length=100, unique=True)
    bunny_library_id = models.CharField(max_length=100)
    bunny_collection_id = models.CharField(max_length=100, blank=True, null=True)
    video_url = models.URLField()
    thumbnail_url = models.URLField(blank=True, null=True)
    custom_thumbnail = models.ImageField(upload_to='thumbnails/', blank=True, null=True, help_text="Custom thumbnail image")
    duration = models.IntegerField(help_text="Duration in seconds", blank=True, null=True)
    file_size = models.BigIntegerField(help_text="File size in bytes", blank=True, null=True)
    status = models.CharField(max_length=20, choices=[
        ('uploading', 'Uploading'),
        ('processing', 'Processing'),
        ('ready', 'Ready'),
        ('error', 'Error')
    ], default='uploading')
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['-created_at']
