from fastapi import APIRouter, HTTPException, Response, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
import os
import json
import uuid
from app.config import settings
from app.services.sheets import sheets_service
from app.services.builder import builder_service
from app.services.drive import drive_service
from app.services.hosting import hosting_service

router = APIRouter()

@router.post("/generate-from-form")
async def generate_from_form(request: Request):
    form = await request.form()
    structure_json = form.get("structure")
    if not structure_json:
        raise HTTPException(status_code=400, detail="Missing structure data")
    
    try:
        data = json.loads(structure_json)
    except:
        raise HTTPException(status_code=400, detail="Invalid JSON structure")

    try:
        student_info = data.get("student", {})
        projects = data.get("projects", [])
        
        # 1. Setup Drive Folder (Ensure exists)
        # We need the Assets folder ID. setup_drive creates it if missing.
        # We'll rely on setup_drive to return info, or just find it.
        # For speed, let's just find "Assets" inside "Student Portfolios"
        
        # Quick hack: call setup_drive to ensure it exists
        drive_setup = await drive_service.setup_drive()
        # Ideally setup_drive should return the assets folder ID.
        # Let's assume we upload to the root 'Student Portfolios' for now or update setup_drive later.
        # We will upload to the root returned by setup_drive['id'] which is 'Student Portfolios'
        target_folder_id = drive_setup.get('id')

        # 2. Process Files
        for project in projects:
            # Add Icon
            # We need the icon helper from sheets.py. It's internal there.
            # Let's duplicate basic logic or just default.
            cat = project.get("category", "").lower()
            if "electr" in cat: project["icon"] = "cpu"
            elif "robot" in cat: project["icon"] = "bot"
            elif "game" in cat: project["icon"] = "gamepad-2"
            elif "art" in cat: project["icon"] = "palette"
            else: project["icon"] = "folder"
            
            project["slug"] = cat.replace(" ", "-")
            project["summary"] = f"Projects in {project.get('category')}"

            for item in project.get("items", []):
                file_key = item.get("fileKey")
                upload_file = form.get(file_key)
                
                if upload_file and isinstance(upload_file, UploadFile):
                    # Upload to Drive
                    content = await upload_file.read()
                    filename = f"{student_info.get('name')}_{upload_file.filename}"
                    
                    drive_id = await drive_service.upload_file(
                        filename, 
                        content, 
                        upload_file.content_type, 
                        folder_id=target_folder_id
                    )
                    
                    if drive_id:
                        item["drive_id"] = drive_id
                        item["asset"] = f"{settings.API_BASE_URL}/assets/{drive_id}"
                        item["type"] = item.get("type", "image")
                        
                        # Thumbnail for video
                        if item["type"] == "video":
                            meta = await drive_service.get_file_metadata(drive_id)
                            thumb = meta.get("thumbnailLink")
                            if thumb:
                                item["thumbnail"] = thumb.replace("=s220", "=s1024")
                    
                    item["title"] = project.get("category")
                    item["subtitle"] = item.get("description")
                    item["date"] = "2026-01-01"

        # 3. Avatar
        seed = student_info.get("name", "Student")
        student_info["avatar_url"] = f"https://api.dicebear.com/9.x/avataaars/svg?seed={seed}"
        
        # 4. Construct Final Data
        portfolio_data = {
            "student": student_info,
            "projects": projects,
            "template": student_info.get("template", "dd")
        }
        
        # 5. Build
        build_hash = uuid.uuid4().hex[:6]
        # We assume student ID is Name for this flow, or random
        safe_id = "".join(x for x in student_info.get("name") if x.isalnum())
        build_id = f"{safe_id}_{build_hash}"
        
        await builder_service.build_portfolio(build_id, portfolio_data)
        
        public_url = f"{settings.API_BASE_URL}/p/{build_id}"
        
        return {"status": "success", "url": public_url}

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Internal Error: {str(e)}")

@router.get("/assets/{file_id}")
async def proxy_drive_asset(file_id: str):
    content, mime_type = await drive_service.get_file_content(file_id)
    if not content:
        raise HTTPException(status_code=404, detail="Asset not found on Drive")
    
    return Response(content=content, media_type=mime_type)

@router.post("/setup/sheet")
async def setup_sheet():
    success = await sheets_service.setup_spreadsheet()
    if success:
        return {"status": "success", "message": "Google Sheet headers and dropdowns applied!"}
    else:
        raise HTTPException(status_code=500, detail="Failed to setup Google Sheet.")

@router.post("/setup/drive")
async def setup_drive():
    result = await drive_service.setup_drive()
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return {
        "status": "success", 
        "message": "Created 'Student Portfolios' folder.",
        "link": result.get("link")
    }

@router.get("/form", response_class=HTMLResponse)
async def get_form():
    return FileResponse("app/templates/form.html")

@router.get("/", response_class=HTMLResponse)
async def landing_page():
    template = builder_service.env.get_template("landing.html")
    html_content = template.render(
        bot_username="YourBotName", # Replace with env var if needed
        api_url=settings.API_BASE_URL
    )
    return html_content

class GenerateResponse(BaseModel):
    student_id: str
    student_name: str
    url: str
    message: str

import uuid

@router.post("/generate/{student_id}", response_model=GenerateResponse)
async def generate_portfolio(student_id: str):
    print(f"--- Generating for {student_id} ---")
    
    # 1. Fetch data
    print("1. Fetching data...")
    try:
        student_data = await sheets_service.get_student_data(student_id)
    except Exception as e:
        print(f"Error fetching data: {e}")
        raise HTTPException(status_code=500, detail=f"Sheet Error: {e}")

    if not student_data:
        print("Student not found.")
        raise HTTPException(status_code=404, detail="Student not found")
    
    # 2. Process Assets (Link to Proxy & Thumbnails)
    print("2. Linking Assets (No Download)...")
    
    projects = student_data.get("projects", [])
    for project in projects:
        if not isinstance(project, dict): continue
        items = project.get("items", [])
        if not isinstance(items, list): continue

        for item in items:
            drive_id = item.get("drive_id")
            if drive_id:
                # Point to our proxy endpoint
                item["asset"] = f"{settings.API_BASE_URL}/assets/{drive_id}"
                
                # If video, fetch thumbnail
                if item.get("type") == "video":
                    print(f"Fetching thumbnail for video {drive_id}...")
                    meta = await drive_service.get_file_metadata(drive_id)
                    thumb = meta.get("thumbnailLink")
                    # Drive thumbnails are often tiny, we can try to hack it for higher res by replacing s220 with s1024
                    if thumb:
                        item["thumbnail"] = thumb.replace("=s220", "=s1024")
                    else:
                        item["thumbnail"] = "" # Template should handle empty

    avatar_url = f"https://api.dicebear.com/9.x/avataaars/svg?seed={seed}"
    student_data["student"]["avatar_url"] = avatar_url
    print(f"DEBUG: Generated Avatar URL: {avatar_url}")
    
    # 3. Build portfolio
    print("3. Building portfolio...")
    build_hash = uuid.uuid4().hex[:6]
    build_id = f"{student_id}_{build_hash}"
    
    # We hijack the builder to write to a specific build_id folder
    # We need to update builder_service to accept build_id or we pass it as 'student_id' to it.
    # Passing build_id as the 'student_id' argument to build_portfolio works if builder uses it for directory naming.
    
    try:
        # Note: builder_service.build_portfolio uses the first arg for directory creation.
        await builder_service.build_portfolio(build_id, student_data)
    except Exception as e:
        print(f"Builder Error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Builder Error: {str(e)}")
    
    # 4. Publish (Get Public URL)
    print("4. Publishing...")
    # Clean URL without .html
    public_url = f"{settings.API_BASE_URL}/p/{build_id}"

    # Extract name safely
    student_name = student_data.get("student", {}).get("name", "Student")

    print("Done.")
    return {
        "student_id": student_id,
        "student_name": student_name,
        "url": public_url,
        "message": "Portfolio generated successfully"
    }

@router.get("/p/{build_id}")
async def serve_portfolio(build_id: str):
    path = f"{settings.OUTPUT_DIR}/{build_id}/index.html"
    if os.path.exists(path):
        return FileResponse(path)
    raise HTTPException(status_code=404, detail="Portfolio not found")
