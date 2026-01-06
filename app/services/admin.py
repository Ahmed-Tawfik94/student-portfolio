import json
import os
import datetime

CONFIG_FILE = "config_data.json"
AUDIT_FILE = "audit.json"

class AdminService:
    def __init__(self):
        # Ensure files exist
        if not os.path.exists(CONFIG_FILE):
            self.save_config({
                "categories": ["Electronics", "Coding", "Art"],
                "media_types": ["image", "video"],
                "templates": [{"id": "dd", "name": "Default"}]
            })
        if not os.path.exists(AUDIT_FILE):
            self._write_audit([])

    def get_config(self):
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)

    def save_config(self, data):
        with open(CONFIG_FILE, 'w') as f:
            json.dump(data, f, indent=4)
        return True

    def log_generation(self, student_name, build_id, url, source="form"):
        entry = {
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "student": student_name,
            "build_id": build_id,
            "url": url,
            "source": source
        }
        
        try:
            with open(AUDIT_FILE, 'r') as f:
                logs = json.load(f)
        except:
            logs = []
            
        logs.insert(0, entry) # Prepend
        self._write_audit(logs[:100]) # Keep last 100
        
    def get_audit_log(self):
        try:
            with open(AUDIT_FILE, 'r') as f:
                return json.load(f)
        except:
            return []

    def _write_audit(self, data):
        with open(AUDIT_FILE, 'w') as f:
            json.dump(data, f, indent=4)

admin_service = AdminService()
