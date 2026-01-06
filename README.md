# Student Profile Builder

Automated system to generate and host static student portfolio pages.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run the API:
   ```bash
   uvicorn app.main:app --reload
   ```

## API

- `POST /generate/{student_id}`: Trigger portfolio generation.
- `GET /health`: Health check.
