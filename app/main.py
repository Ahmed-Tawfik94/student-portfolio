from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.api import routes
from app.config import settings
import os

app = FastAPI(title="Student Profile Builder")

# Ensure output directory exists before mounting
os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

# Mount static files for local hosting
app.mount("/student", StaticFiles(directory=settings.OUTPUT_DIR), name="student")

app.include_router(routes.router)

@app.get("/health")
def health_check():
    return {"status": "ok"}
