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
from app.services.admin import admin_service

router = APIRouter()

# --- Admin Routes ---
@router.get("/admin", response_class=HTMLResponse)
async def admin_dashboard():
    return FileResponse("app/templates/admin.html")

@router.get("/api/config")
async def get_config():
    return admin_service.get_config()

@router.post("/api/config")
async def save_config(request: Request):
    data = await request.json()
    admin_service.save_config(data)
    return {"status": "ok"}

@router.get("/api/audit")
async def get_audit():
    return admin_service.get_audit_log()

# --- Form Generation Route ---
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
        
        # 1. Setup Drive
        drive_setup = await drive_service.setup_drive()
        target_folder_id = drive_setup.get('id')

        # 2. Process Files
        for project in projects:
            # Add Icon defaults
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
        
        # 4. Final Data
        portfolio_data = {
            "student": student_info,
            "projects": projects,
            "template": student_info.get("template", "dd")
        }
        
        # 5. Build
        build_hash = uuid.uuid4().hex[:6]
        safe_id = "".join(x for x in student_info.get("name", "student") if x.isalnum())
        build_id = f"{safe_id}_{build_hash}"
        
        await builder_service.build_portfolio(build_id, portfolio_data)
        
        public_url = f"{settings.API_BASE_URL}/p/{build_id}"
        
        # Log
        admin_service.log_generation(student_info.get("name"), build_id, public_url, "form")
        
        return {"status": "success", "url": public_url}

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Internal Error: {str(e)}")

# --- Helper Routes ---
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
        bot_username="YourBotName", 
        api_url=settings.API_BASE_URL
    )
    return html_content

class GenerateResponse(BaseModel):
    student_id: str
    student_name: str
    url: str
    message: str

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
    
    # 2. Link Assets
    print("2. Linking Assets...")
    projects = student_data.get("projects", [])
    for project in projects:
        if not isinstance(project, dict): continue
        items = project.get("items", [])
        if not isinstance(items, list): continue

        for item in items:
            drive_id = item.get("drive_id")
            if drive_id:
                item["asset"] = f"{settings.API_BASE_URL}/assets/{drive_id}"
                if item.get("type") == "video":
                    meta = await drive_service.get_file_metadata(drive_id)
                    thumb = meta.get("thumbnailLink")
                    if thumb:
                        item["thumbnail"] = thumb.replace("=s220", "=s1024")
                    else:
                        item["thumbnail"] = ""

    # 3. Avatar
    student_info = student_data.get("student", {})
    name = student_info.get("name", "Student")
    seed = name
    avatar_url = f"https://api.dicebear.com/9.x/avataaars/svg?seed={seed}"
    student_data["student"]["avatar_url"] = avatar_url
    print(f"DEBUG: Generated Avatar URL: {avatar_url}")
    
    # 4. Build
    print("3. Building portfolio...")
    build_hash = uuid.uuid4().hex[:6]
    build_id = f"{student_id}_{build_hash}"
    
    try:
        await builder_service.build_portfolio(build_id, student_data)
    except Exception as e:
        print(f"Builder Error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Builder Error: {str(e)}")
    
    # 5. Publish
    print("4. Publishing...")
    public_url = f"{settings.API_BASE_URL}/p/{build_id}"

    admin_service.log_generation(name, build_id, public_url, "telegram/api")

    print("Done.")
    return {
        "student_id": student_id,
        "student_name": name,
        "url": public_url,
        "message": "Portfolio generated successfully"
    }

@router.get("/p/{build_id}")
async def serve_portfolio(build_id: str):
    path = f"{settings.OUTPUT_DIR}/{build_id}/index.html"
    if os.path.exists(path):
        return FileResponse(path)
    raise HTTPException(status_code=404, detail="Portfolio not found")