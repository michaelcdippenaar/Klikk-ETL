# klikk_etl

Django ETL service that ingests uploaded files (starting with **Investec CSV exports**) into **PostgreSQL** via an API.

## Quickstart

### 1) Create a virtualenv + install deps

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2) Configure environment

Copy `.env.example` to `.env` and edit values.

### 3) Run migrations + start server

```bash
python apps/investec/manage.py migrate
python apps/investec/manage.py runserver
```

## Workflow

**Step 1: Upload files** (stores files, doesn't process them)
- **POST** `/api/v1/investec/uploads/holdings/`
- **POST** `/api/v1/investec/uploads/monthly-share-values/`
- **POST** `/api/v1/investec/uploads/transaction-history/`
  - Content-Type: `multipart/form-data`
  - Form field: `file` (CSV)
  - Response: Returns `upload_id` and `status: "pending"`

**Step 2: Process uploaded files** (runs separately)

Using management command:
```bash
# Process all pending uploads
python apps/investec/manage.py process_uploads

# Process specific upload
python apps/investec/manage.py process_uploads --upload-id <uuid>

# Process by file type
python apps/investec/manage.py process_uploads --file-type holdings

# Limit number of files
python apps/investec/manage.py process_uploads --limit 5
```

Or via API:
```bash
# Process pending uploads (up to 10 by default)
curl -X POST http://127.0.0.1:8000/api/v1/investec/process/
```

## Console UI

Open: `http://127.0.0.1:8000/investec/console/` to upload files and view processing status.


