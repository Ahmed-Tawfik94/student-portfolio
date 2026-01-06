import os
import io
import re
from typing import Optional
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload
from app.config import settings

SCOPES = ['https://www.googleapis.com/auth/drive']

class DriveService:
    def __init__(self):
        self.creds = None
        if os.path.exists(settings.GOOGLE_SERVICE_ACCOUNT_FILE):
            self.creds = service_account.Credentials.from_service_account_file(
                settings.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES)
            self.service = build('drive', 'v3', credentials=self.creds)
        else:
            print(f"Warning: Service account file '{settings.GOOGLE_SERVICE_ACCOUNT_FILE}' not found.")
            self.service = None

    def _extract_id(self, input_string: str) -> str:
        """
        Extracts the File ID from a Google Drive URL or returns the string as is.
        """
        if "drive.google.com" in input_string:
            match = re.search(r'/d/([^/]+)', input_string)
            if match:
                return match.group(1)
            match = re.search(r'id=([^&]+)', input_string)
            if match:
                return match.group(1)
        return input_string.strip()

    async def get_file_metadata(self, file_id: str) -> dict:
        """
        Fetches metadata for a file, including thumbnailLink.
        """
        if not self.service:
            return {}

        try:
            return self.service.files().get(
                fileId=file_id, 
                fields="id, name, mimeType, thumbnailLink, webViewLink"
            ).execute()
        except Exception as e:
            print(f"Drive metadata fetch failed for {file_id}: {e}")
            return {}

    async def get_file_content(self, file_id: str):
        """
        Fetches file content and mimeType from Google Drive.
        Returns: (content_bytes, mime_type) or (None, None)
        """
        if not self.service:
            return None, None

        try:
            # 1. Get Metadata (MimeType)
            metadata = self.service.files().get(fileId=file_id, fields="mimeType").execute()
            mime_type = metadata.get("mimeType", "application/octet-stream")

            # 2. Get Content
            request = self.service.files().get_media(fileId=file_id)
            content = request.execute()
            
            return content, mime_type

        except Exception as e:
            print(f"Drive fetch failed for {file_id}: {e}")
            return None, None

    async def upload_file(self, filename: str, content: bytes, mime_type: str, folder_id: str = None) -> str:
        """
        Uploads a file to Google Drive. Returns the file ID.
        """
        if not self.service:
            return None

        try:
            file_metadata = {'name': filename}
            if folder_id:
                file_metadata['parents'] = [folder_id]
            
            media = MediaIoBaseUpload(io.BytesIO(content), mimetype=mime_type, resumable=True)
            
            file = self.service.files().create(body=file_metadata, media_body=media, fields='id').execute()
            return file.get('id')
        except Exception as e:
            print(f"Drive upload failed: {e}")
            return None

    async def setup_drive(self) -> dict:
        """
        Creates a 'Student Portfolios' folder structure.
        Returns the webViewLink of the root folder.
        """
        if not self.service:
            return {"error": "Service not initialized"}

        try:
            # Check if root folder exists
            query = "name = 'Student Portfolios' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
            results = self.service.files().list(q=query, fields="files(id, webViewLink)").execute()
            files = results.get('files', [])

            if files:
                root_folder = files[0]
                print(f"Folder 'Student Portfolios' already exists: {root_folder['id']}")
            else:
                # Create it
                file_metadata = {
                    'name': 'Student Portfolios',
                    'mimeType': 'application/vnd.google-apps.folder'
                }
                root_folder = self.service.files().create(body=file_metadata, fields='id, webViewLink').execute()
                print(f"Created folder 'Student Portfolios': {root_folder['id']}")
                
                # Make it shareable (anyone with link can view - optional, or just accessible to service account)
                # For now, we assume the user added the service account to THEIR drive, so we create it there.
                # Actually, if the service account creates it, it owns it. The USER needs to be added.
                # It's tricky to share back to the user without their email.
                # We will return the link, but the user might need to "Request Access" if we don't make it public.
                # Let's make it public to anyone with link for simplicity in this "Test" phase, OR just return the ID.
                
                # permission = {'type': 'anyone', 'role': 'reader'}
                # self.service.permissions().create(fileId=root_folder['id'], body=permission).execute()

            # Create 'Assets' subfolder
            query_assets = f"name = 'Assets' and '{root_folder['id']}' in parents and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
            results_assets = self.service.files().list(q=query_assets, fields="files(id)").execute()
            
            if not results_assets.get('files'):
                file_metadata = {
                    'name': 'Assets',
                    'parents': [root_folder['id']],
                    'mimeType': 'application/vnd.google-apps.folder'
                }
                self.service.files().create(body=file_metadata, fields='id').execute()

            return {"link": root_folder.get('webViewLink'), "id": root_folder.get('id')}

        except Exception as e:
            print(f"Drive setup failed: {e}")
            return {"error": str(e)}

    async def download_file(self, file_input: str, destination_path: str) -> bool:
        """
        Downloads a file from Google Drive. Accepts File ID or full URL.
        """
        if not self.service:
            print("Error: Google Drive service not initialized.")
            return False

        file_id = self._extract_id(file_input)

        try:
            # Ensure destination directory exists
            os.makedirs(os.path.dirname(destination_path), exist_ok=True)

            request = self.service.files().get_media(fileId=file_id)
            fh = io.FileIO(destination_path, 'wb')
            downloader = MediaIoBaseDownload(fh, request)
            
            done = False
            while done is False:
                status, done = downloader.next_chunk()
                # print(f"Download {int(status.progress() * 100)}%.")

            return True

        except Exception as e:
            print(f"Google Drive API Error (File ID: {file_id}): {e}")
            # Clean up partial file if needed
            if os.path.exists(destination_path):
                try:
                    os.remove(destination_path)
                except:
                    pass
            return False

drive_service = DriveService()