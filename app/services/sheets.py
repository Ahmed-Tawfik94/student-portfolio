from typing import Optional, Dict, Any, List
from google.oauth2 import service_account
from googleapiclient.discovery import build
from app.config import settings
from app.services.admin import admin_service
import os

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']

class SheetsService:
    def __init__(self):
        # ... (init code same) ...
        self.creds = None
        if os.path.exists(settings.GOOGLE_SERVICE_ACCOUNT_FILE):
            self.creds = service_account.Credentials.from_service_account_file(
                settings.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPES)
            self.service = build('sheets', 'v4', credentials=self.creds)
            self.sheet = self.service.spreadsheets()
        else:
            print(f"Warning: Service account file '{settings.GOOGLE_SERVICE_ACCOUNT_FILE}' not found.")
            self.service = None

    async def setup_spreadsheet(self):
        """
        Sets up the Google Sheet with headers and data validation dropdowns.
        """
        if not self.service:
            print("Error: Sheets service not initialized.")
            return

        sheet_id = settings.GOOGLE_SHEETS_ID
        config = admin_service.get_config()
        
        # 1. Define Headers
        headers = ["student_id", "name", "bio", "template", "category", "activity", "media", "media_type", "gender"]
        
        # 2. Define Dropdown Options from Config
        categories = config.get("categories", [])
        media_types = config.get("media_types", ["image", "video"])
        templates = ["dd", "bb"]
        genders = ["male", "female"]
        
        try:
            batch_requests = []

            # A. Write Headers
            batch_requests.append({
                "updateCells": {
                    "range": {
                        "sheetId": 0, # Assumes first sheet
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": len(headers)
                    },
                    "rows": [{
                        "values": [{"userEnteredValue": {"stringValue": h}, "userEnteredFormat": {"textFormat": {"bold": True}}} for h in headers]
                    }],
                    "fields": "userEnteredValue,userEnteredFormat"
                }
            })

            # B. Add Dropdowns (Data Validation)
            
            # Helper for creating validation rule
            def create_dropdown_rule(col_index, values):
                return {
                    "setDataValidation": {
                        "range": {
                            "sheetId": 0,
                            "startRowIndex": 1, # Start from row 2
                            "endRowIndex": 1000, # Apply to 1000 rows
                            "startColumnIndex": col_index,
                            "endColumnIndex": col_index + 1
                        },
                        "rule": {
                            "condition": {
                                "type": "ONE_OF_LIST",
                                "values": [{"userEnteredValue": v} for v in values]
                            },
                            "showCustomUi": True,
                            "strict": False
                        }
                    }
                }

            # Map headers to indices
            # student_id(0), name(1), bio(2), template(3), category(4), activity(5), media(6), media_type(7), gender(8)
            
            batch_requests.append(create_dropdown_rule(3, templates))      # template
            batch_requests.append(create_dropdown_rule(4, categories))     # category
            batch_requests.append(create_dropdown_rule(7, media_types))    # media_type
            batch_requests.append(create_dropdown_rule(8, genders))        # gender

            # Execute batch update
            self.service.spreadsheets().batchUpdate(
                spreadsheetId=sheet_id,
                body={"requests": batch_requests}
            ).execute()
            
            print("Spreadsheet setup complete: Headers and Dropdowns applied.")
            return True

        except Exception as e:
            print(f"Failed to setup spreadsheet: {e}")
            return False

    async def get_student_data(self, student_id: str) -> Optional[Dict[Any, Any]]:
        if not self.service:
            print("Error: Google Sheets service not initialized.")
            return None

        try:
            # Call the Sheets API
            sheet_id = settings.GOOGLE_SHEETS_ID
            # Assume data is in the first sheet, range A:Z
            result = self.sheet.values().get(spreadsheetId=sheet_id, range="A:Z").execute()
            rows = result.get('values', [])

            if not rows:
                print("No data found in sheet.")
                return None

            headers = [h.lower().strip() for h in rows[0]]
            print(f"DEBUG: Headers found: {headers}")
            print(f"DEBUG: Searching for student_id: '{student_id}'")
            
            # Simple column mapping helper
            def get_col(row, header_name):
                try:
                    idx = headers.index(header_name)
                    return row[idx] if idx < len(row) else None
                except ValueError:
                    return None

            # Filter rows for this student
            student_rows = []
            for i, row in enumerate(rows[1:]):
                current_id = get_col(row, 'student_id')
                # print(f"DEBUG: Row {i+2} ID: '{current_id}'") # Uncomment if needed
                
                # Loose comparison (strip whitespace and ignore case)
                if current_id and str(current_id).strip().lower() == str(student_id).strip().lower():
                    student_rows.append(row)

            if not student_rows:
                print(f"DEBUG: No rows matched for '{student_id}'")
                return None

            # Base Student Info (from first row)
            first_row = student_rows[0]
            student_name = get_col(first_row, 'name') or "Student Name"
            student_bio = get_col(first_row, 'bio') or "A showcase of my work."
            template_choice = get_col(first_row, 'template') or "dd" # Default to dd
            
            # Construction of PORTFOLIO_DATA structure
            # We'll use the last available non-empty info for basic student details
            student_name = "Student Name"
            student_bio = "A showcase of my work."
            template_choice = "dd"
            student_gender = "male" # Default

            # Aggregate Projects/Activities
            projects_map = {} # insertion order preserved in Python 3.7+

            # Icon Mapping Helper
            def get_category_icon(cat_name):
                cat = cat_name.lower()
                if "electr" in cat: return "cpu"
                if "robot" in cat: return "bot"
                if "game" in cat: return "gamepad-2"
                if "art" in cat: return "palette"
                if "design" in cat: return "pen-tool"
                if "code" in cat or "program" in cat: return "code"
                if "scienc" in cat: return "flask-conical"
                if "math" in cat: return "sigma"
                return "folder"

            for i, row in enumerate(student_rows):
                try:
                    # Update student metadata if found in current row
                    r_name = get_col(row, 'name')
                    r_bio = get_col(row, 'bio')
                    r_template = get_col(row, 'template')
                    r_gender = get_col(row, 'gender')
                    
                    if r_name: student_name = r_name
                    if r_bio: student_bio = r_bio
                    if r_template: template_choice = r_template
                    if r_gender: student_gender = r_gender.lower()

                    category = get_col(row, 'category') or "General"
                    activity = get_col(row, 'activity') or "Activity"
                    media_id = get_col(row, 'media')
                    media_type = get_col(row, 'media_type') or "image"
                    
                    # Normalize media type
                    if media_type and "video" in media_type.lower():
                        media_type = "video"
                    else:
                        media_type = "image"

                    if category not in projects_map:
                        projects_map[category] = {
                            "category": category,
                            "slug": category.lower().replace(" ", "-").replace("/", "-"),
                            "icon": get_category_icon(category),
                            "summary": f"Projects in {category}",
                            "items": []
                        }

                    # Create Item
                    item = {
                        "title": category,
                        "subtitle": activity,
                        "type": media_type,
                        "asset": media_id,
                        "drive_id": media_id,
                        "date": "2026-01-01",
                        "tags": [category]
                    }
                    
                    if media_id:
                        projects_map[category]["items"].append(item)
                        
                except Exception as row_error:
                    print(f"Error processing row {i}: {row_error}")
                    continue

            portfolio_data = {
                "student": {
                    "name": student_name,
                    "bio": student_bio,
                    "gender": student_gender,
                    "studyGroup": "Discoverer", 
                    "topicAffinity": {"art": 3, "science": 3, "math": 3},
                    "interests": ["Coding", "Electronics"],
                    "traits": ["Curious", "Creative"]
                },
                "projects": list(projects_map.values()),
                "template": template_choice
            }
            
            return portfolio_data

        except Exception as e:
            print(f"Google Sheets API Error: {e}")
            return None

sheets_service = SheetsService()