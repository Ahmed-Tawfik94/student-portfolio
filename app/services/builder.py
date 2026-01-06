import os
from jinja2 import Environment, FileSystemLoader, select_autoescape
from app.config import settings

class BuilderService:
    def __init__(self):
        self.env = Environment(
            loader=FileSystemLoader("app/templates"),
            autoescape=select_autoescape(['html', 'xml'])
        )

    async def build_portfolio(self, student_id: str, student_data: dict) -> str:
        # Determine template
        template_name = student_data.get("template", "dd").lower()
        if "bb" in template_name:
            template_file = "template_bb.html"
        else:
            template_file = "template_dd.html"

        template = self.env.get_template(template_file)
        
        # Render HTML
        # Pass data as 'portfolio_data' for dd.html to serialize
        html_content = template.render(portfolio_data=student_data, student=student_data.get("student"))
        
        # Ensure output directory exists
        student_output_dir = os.path.join(settings.OUTPUT_DIR, student_id)
        os.makedirs(student_output_dir, exist_ok=True)
        
        # Write index.html
        output_path = os.path.join(student_output_dir, "index.html")
        with open(output_path, "w") as f:
            f.write(html_content)
            
        return output_path

builder_service = BuilderService()
