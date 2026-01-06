from app.config import settings

class HostingService:
    def __init__(self):
        # In production (S3), we would initialize boto3 client here
        pass

    async def publish(self, student_id: str) -> str:
        """
        Publishes the static site. 
        For local dev: returns the URL to the mounted static files.
        For Prod (S3): would upload files and return CloudFront URL.
        """
        # In local dev, we assume files are already in OUTPUT_DIR.
        # We will mount '/output' -> '/student' in main.py
        
        # Determine base URL (hardcoded localhost for dev, config for prod)
        base_url = "http://localhost:8000" 
        
        # Return the public URL
        return f"{base_url}/student/{student_id}/index.html"

hosting_service = HostingService()
