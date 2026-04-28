from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
import tempfile
import os

from .models import Video
from .serializers import VideoSerializer
from bunny_service import BunnyNetService


@api_view(['POST'])
def upload_video(request):
    """
    Upload a video to Bunny.net
    """
    if request.method == 'POST':
        try:
            title = request.data.get('title')
            description = request.data.get('description', '')
            video_file = request.FILES.get('video')
            thumbnail_file = request.FILES.get('thumbnail')
            
            if not title or not video_file:
                return Response({
                    'error': 'Title and video file are required'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Save uploaded file temporarily
            with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as temp_file:
                for chunk in video_file.chunks():
                    temp_file.write(chunk)
                temp_file_path = temp_file.name
            
            try:
                # Upload to Bunny.net
                bunny_service = BunnyNetService()
                video = bunny_service.upload_video(temp_file_path, title, description)
                
                # Save custom thumbnail if provided
                if thumbnail_file:
                    video.custom_thumbnail = thumbnail_file
                    video.save()
                
                # Serialize and return response
                serializer = VideoSerializer(video)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
                
            finally:
                # Clean up temporary file
                if os.path.exists(temp_file_path):
                    os.unlink(temp_file_path)
                    
        except Exception as e:
            return Response({
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def list_videos(request):
    """
    Get list of all videos
    """
    try:
        videos = Video.objects.all()
        serializer = VideoSerializer(videos, many=True)
        return Response(serializer.data)
    except Exception as e:
        return Response({
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def get_video(request, video_id):
    """
    Get a specific video by ID
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        # Update video status from Bunny.net
        bunny_service = BunnyNetService()
        updated_video = bunny_service.update_video_status(video.id)
        
        serializer = VideoSerializer(updated_video)
        return Response(serializer.data)
        
    except Exception as e:
        return Response({
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['PUT'])
def update_video(request, video_id):
    """
    Update video metadata (title, description, and thumbnail)
    """
    try:
        video = get_object_or_404(Video, id=video_id)
        
        title = request.data.get('title', video.title)
        description = request.data.get('description', video.description)
        thumbnail_file = request.FILES.get('thumbnail')
        
        video.title = title
        video.description = description
        
        # Update custom thumbnail if provided
        if thumbnail_file:
            video.custom_thumbnail = thumbnail_file
        
        video.save()
        
        serializer = VideoSerializer(video)
        return Response(serializer.data)
        
    except Exception as e:
        return Response({
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['DELETE'])
def delete_video(request, video_id):
    """
    Delete a video from Bunny.net and database
    """
    try:
        bunny_service = BunnyNetService()
        bunny_service.delete_video(video_id)
        
        return Response({
            'message': 'Video deleted successfully'
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        return Response({
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def refresh_video_status(request, video_id):
    """
    Refresh video status from Bunny.net
    """
    try:
        bunny_service = BunnyNetService()
        video = bunny_service.update_video_status(video_id)
        
        serializer = VideoSerializer(video)
        return Response(serializer.data)
        
    except Exception as e:
        return Response({
            'error': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
