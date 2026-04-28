from rest_framework import serializers
from django.conf import settings
from .models import Video


class VideoSerializer(serializers.ModelSerializer):
    custom_thumbnail_url = serializers.SerializerMethodField()
    
    class Meta:
        model = Video
        fields = [
            'id', 'title', 'description', 'bunny_video_id', 
            'bunny_library_id', 'bunny_collection_id', 'video_url',
            'thumbnail_url', 'custom_thumbnail', 'custom_thumbnail_url', 'duration', 'file_size', 'status',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'bunny_video_id', 'bunny_library_id', 'bunny_collection_id',
            'video_url', 'thumbnail_url', 'duration', 'file_size', 'status',
            'created_at', 'updated_at'
        ]
    
    def get_custom_thumbnail_url(self, obj):
        if obj.custom_thumbnail:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.custom_thumbnail.url)
            return f"{settings.MEDIA_URL}{obj.custom_thumbnail}"
        return None
