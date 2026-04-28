import requests
import json
from django.conf import settings
from videos.models import Video


class BunnyNetService:
    def __init__(self):
        self.api_key = settings.BUNNY_API_KEY
        self.library_id = settings.BUNNY_LIBRARY_ID
        self.base_url = "https://video.bunnycdn.com"        
    def get_headers(self):
        return {
            "AccessKey": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
    
    def upload_video(self, video_file, title, description=""):
        """
        Upload a video to Bunny.net and store metadata in database
        """
        try:
            # Step 1: Create a video object in Bunny.net
            create_video_url = f"{self.base_url}/library/{self.library_id}/videos"
            
            video_data = {
                "title": title,
                "description": description
            }
            
            response = requests.post(create_video_url, 
                                   headers=self.get_headers(), 
                                   json=video_data)
            
            if response.status_code not in [200, 201]:
                raise Exception(f"Failed to create video: {response.text}")
            
            video_response = response.json()
            bunny_video_id = video_response.get('guid')
            
            if not bunny_video_id:
                raise Exception("No video ID returned from Bunny.net")
            
            # Step 2: Get upload URL
            upload_url = f"{self.base_url}/library/{self.library_id}/videos/{bunny_video_id}"

            with open(video_file, 'rb') as f:
                upload_response = requests.put(
                    upload_url,
                    headers={
                        "AccessKey": self.api_key,
                        "Content-Type": "application/octet-stream"
                    },
                    data=f
                )

            if upload_response.status_code not in [200, 201]:
                raise Exception(f"Failed to upload video: {upload_response.text}")
            
            # Step 4: Save video metadata to database
            video = Video.objects.create(
                title=title,
                description=description,
                bunny_video_id=bunny_video_id,
                bunny_library_id=self.library_id,
                video_url=f"https://iframe.mediadelivery.net/embed/{self.library_id}/{bunny_video_id}",
                status='processing'
            )
            
            return video
            
        except Exception as e:
            raise Exception(f"Video upload failed: {str(e)}")
    
    def get_video_info(self, bunny_video_id):
        """
        Get video information from Bunny.net
        """
        try:
            url = f"{self.base_url}/library/{self.library_id}/videos/{bunny_video_id}"
            response = requests.get(url, headers=self.get_headers())
            
            if response.status_code != 200:
                raise Exception(f"Failed to get video info: {response.text}")
            
            video_info = response.json()
            print(f"Video info from Bunny.net: {video_info}")  # Debug log
            return video_info
            
        except Exception as e:
            raise Exception(f"Failed to get video info: {str(e)}")
    
    def update_video_status(self, video_id):
        """
        Update video status from Bunny.net
        """
        try:
            video = Video.objects.get(id=video_id)
            video_info = self.get_video_info(video.bunny_video_id)
            
            # Update video with latest info from Bunny.net
            # Generate thumbnail URL
            if video_info.get('thumbnailFileName'):
                video.thumbnail_url = f"https://video.bunnycdn.com/library/{self.library_id}/{video.bunny_video_id}/{video_info.get('thumbnailFileName')}"
            else:
                video.thumbnail_url = ''
            
            video.duration = video_info.get('length', 0)
            video.file_size = video_info.get('storageSize', 0)
            
            # Update status based on Bunny.net status (numeric codes)
            bunny_status_code = video_info.get('status', 0)
            if bunny_status_code == 4:  # Ready
                video.status = 'ready'
            elif bunny_status_code == 2:  # Processing
                video.status = 'processing'
            elif bunny_status_code == 5:  # Error
                video.status = 'error'
            elif bunny_status_code == 1:  # Uploading
                video.status = 'uploading'
            else:
                video.status = 'processing'  # Default
            
            video.save()
            return video
            
        except Video.DoesNotExist:
            raise Exception("Video not found in database")
        except Exception as e:
            raise Exception(f"Failed to update video status: {str(e)}")
    
    def delete_video(self, video_id):
        """
        Delete video from Bunny.net and database
        """
        try:
            video = Video.objects.get(id=video_id)
            
            # Delete from Bunny.net
            url = f"{self.base_url}/library/{self.library_id}/videos/{video.bunny_video_id}"
            response = requests.delete(url, headers=self.get_headers())
            
            if response.status_code not in [200, 204]:
                raise Exception(f"Failed to delete video from Bunny.net: {response.text}")
            
            # Delete from database
            video.delete()
            return True
            
        except Video.DoesNotExist:
            raise Exception("Video not found in database")
        except Exception as e:
            raise Exception(f"Failed to delete video: {str(e)}")
