from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # Google API
    GOOGLE_SHEETS_ID: str = ""
    GOOGLE_SERVICE_ACCOUNT_FILE: str = "service_account.json"
    
    # Telegram
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    
    # Build
    OUTPUT_DIR: str = "output"
    API_BASE_URL: str = "http://localhost:8000"
    
    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()
