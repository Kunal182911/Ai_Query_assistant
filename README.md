<div align="center">

# 🧠 AI Business Intelligence Assistant

**Ask business questions in plain English. Get SQL, charts, forecasts, and PDF reports — automatically.**

`Python 3.10+` · `Django 4.2+` · `React 19` · `PostgreSQL / SQLite` · `Groq API (Llama)` · `License: Unspecified`

</div>

---

## 📝 About This Project

Most businesses have dashboards, but dashboards only answer the questions
someone already thought to build a chart for. This project removes that gap:
upload any raw business dataset (sales, orders, inventory, whatever you have),
and ask it questions the way you'd ask a data analyst — *"Which region had
the highest profit?"*, *"Why did revenue drop last quarter?"*, *"Predict next
month's sales."*

Behind the scenes, the app cleans your messy real-world file automatically,
translates your plain-English question into SQL using an LLM (via the Groq
API), runs it safely against your data, picks an appropriate chart, forecasts
trends where relevant, and writes a grounded business insight — all in one
response, exportable as a PDF. It's built to behave like a junior analyst
sitting between you and your spreadsheet: fast, consistent, and honest about
what the data actually shows.

---

## 📋 Table of Contents
- [About This Project](#-about-this-project)
- [Features](#-features)
- [Tech Stack](#-tech-stack)
- [Architecture / Data Flow](#-architecture--data-flow)
- [Prerequisites](#-prerequisites)
- [First-Time Setup](#-first-time-setup)
- [Environment Variables](#-environment-variables)
- [API Endpoints](#-api-endpoints)
- [Usage](#-usage)
- [Running Tests](#-running-tests)
- [Known Limitations](#-known-limitations)
- [Project Structure](#-project-structure)
- [License](#-license)

---

## ✨ Features

- 💬 **Ask business questions in plain English** — type a question, get an answer
- 🔎 **Automatic NL→SQL generation** via an LLM served through the Groq API, with SELECT-only validation and retry-on-failure logic
- 🧹 **Universal file upload cleaning** — fixes inconsistent headers, currency symbols, mixed date formats, encoding issues, and junk rows through a regex-based pipeline (CSV/Excel, up to 20 MB)
- 📥 **Download cleaned dataset** — export the fully cleaned data (post-processing) as a CSV, so you can verify or reuse it outside the app
- 📊 **Auto-selected charts** — line, bar, pie, or stat card, chosen based on the question and result shape (Plotly)
- 📈 **Forecasting with confidence levels** — auto-triggered when date + numeric columns are detected (Prophet)
- 🤖 **AI-generated insights & recommendations** — grounded strictly in the queried data (via Groq)
- 📄 **Downloadable PDF report** per question (xhtml2pdf — no OS dependencies)
- ⚡ **Response caching** — SHA-256 question hash skips repeat LLM calls entirely

---

## 🛠 Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Django, Django REST Framework, django-cors-headers, django-environ |
| **Database** | PostgreSQL (production) or SQLite (dev default) via `DATABASE_URL` |
| **DB Drivers** | psycopg2-binary, SQLAlchemy (DataFrame → DB loader) |
| **LLM** | Groq API (Llama models) — NL→SQL, insights, recommendations |
| **Data Processing** | pandas, numpy, chardet, python-dateutil, openpyxl |
| **Forecasting** | Prophet |
| **Visualization** | Plotly + Kaleido (chart → PNG export) |
| **PDF Generation** | xhtml2pdf (pure Python, zero system dependencies) |
| **Frontend** | React (Create React App), native `fetch` API — no axios |
| **Testing** | pytest, pytest-django, @testing-library/react |
| **Deployment** | gunicorn |

---

## 🔄 Architecture / Data Flow

```
User uploads CSV/Excel
        │
        ▼
Cleaning engine (regex + chardet encoding detection)
        │
        ├──► cleaned file made available for download (/api/download-cleaned-dataset/)
        │
        ▼
Cleaned DataFrame → loaded to DB table (SQLAlchemy)
        │
        ▼
User asks a question ──► SHA-256 cache check (QueryLog)
        │                        │
        │                  cache hit → return stored result instantly
        ▼
  cache miss
        │
        ▼
LLM (via Groq API) generates SQL → validated (SELECT-only) → executed via
read-only DB connection → result DataFrame
        │
        ▼
Chart auto-selected & rendered (Plotly/Kaleido)
        │
        ├──► date + numeric columns detected → Prophet forecast runs
        │
        ▼
LLM (via Groq API) generates insights (grounded in result rows)
        │
        ▼
LLM (via Groq API) generates recommendations (based on insights)
        │
        ▼
Saved to QueryLog → returned to React UI → optional PDF export (xhtml2pdf)
```

> **Note:** SQLite is the dev default (`DATABASE_URL` falls back automatically). The `create_readonly_role.sql` script enforces read-only access at the database level for PostgreSQL; on SQLite, SELECT-only is enforced at the application layer instead.

---

## ✅ Prerequisites

- Python 3.10+ (Django 4.2+ requires 3.8+, but 3.10+ recommended)
- Node.js + npm (any recent LTS)
- PostgreSQL (optional — SQLite works out of the box for local dev)
- A free Groq API key: https://console.groq.com

---

## 🚀 First-Time Setup

### Backend

```bash
# 1. Clone the repo
git clone <repo-url>
cd bi

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r backend/requirements.txt

# 4. Configure environment variables
cp backend/.env.example backend/.env
# Edit backend/.env — see Environment Variables section below

# 5. Database setup
# --- Quick local dev (SQLite, no extra setup) ---
#     Set DATABASE_URL=sqlite:///db.sqlite3 in backend/.env
# --- PostgreSQL (full read-only enforcement) ---
psql -U postgres -f backend/data_engine/sql/create_readonly_role.sql

# 6. Run migrations
cd backend
python manage.py migrate

# 7. (Optional) Load a dataset from the CLI
python manage.py load_dataset --file path/to/your.csv

# 8. Start the backend
python manage.py runserver 8000
```

### Frontend

```bash
# In a separate terminal, from the repo root
cd frontend
npm install
npm start
```

Backend → `http://localhost:8000` · Frontend → `http://localhost:3000`
(CORS is pre-configured for this pairing in `settings.py`.)

---

## 🔐 Environment Variables

Set in `backend/.env` (via `django-environ`):

| Variable | Description | Required | Example |
|---|---|---|---|
| `DATABASE_URL` | DB connection string | ✅ | `postgres://<user>:<password>@localhost:5432/<dbname>` or `sqlite:///db.sqlite3` |
| `GROQ_API_KEY` | Groq API key | ✅ | — |
| `GROQ_MODEL` | Groq-hosted model name | ❌ | e.g. `llama-3.3-70b-versatile` |
| `DEBUG` | Django debug mode | ✅ | `True` (dev only — set `False` before any real deployment) |
| `DJANGO_SECRET_KEY` | Django secret key | ✅ | generate your own, never reuse the dev default |
| `ALLOWED_HOSTS` | Comma-separated allowed hosts | ❌ | `localhost,127.0.0.1` (avoid `*` outside local dev) |

---

## 🔌 API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/upload-dataset/` | Upload a CSV/Excel file — cleans, loads to DB, returns `cleaning_report` |
| `GET` | `/api/download-cleaned-dataset/<dataset_id>/` | Download the cleaned dataset as a CSV file |
| `POST` | `/api/ask/` | Ask a question — returns SQL, chart, insight, recommendations, forecast |
| `POST` | `/api/report/<query_log_id>/` | Generate a PDF report for a previously asked question |
| `GET` | `/api/dataset-info/` | Returns active dataset name, row count, cleaning summary |

---

## 📖 Usage

1. Open **http://localhost:3000**
2. **Upload a file** — CSV or Excel, up to 20 MB. The cleaning engine handles encoding, currency formats, mixed dates, and junk rows automatically.
3. **Ask a question**, or click an example chip:
   - *Total sales by category last month*
   - *Top 10 products by revenue this quarter*
   - *Average order value by region*
   - *Monthly sales trend over the last year*
   - *Count of orders by status*
4. View the generated SQL, data table, chart, AI insight, recommendations, and forecast (if time-series data is detected).
5. Click **Download PDF** to export a report.

---

## 🧪 Running Tests

```bash
cd backend
pytest
```

Run individual suites:
```bash
pytest test_api.py
pytest test_forecaster.py
pytest test_insight_generator.py
```

Test-generated charts, PDFs, and uploaded files are cleaned up automatically — `MEDIA_ROOT` is redirected to a temp directory during tests and deleted via the `conftest.py` fixture after the session ends.

---

## ⚠️ Known Limitations

- Single active dataset — no per-user isolation
- No authentication — all endpoints are open (`AllowAny`); local/internal use only
- SQL is SELECT-only, enforced at the app layer everywhere and additionally at the DB layer on PostgreSQL
- Gemini free-tier daily rate limits apply
- Forecasting needs ~60+ rows of date+value history for high-confidence results
- Uploads capped at 20 MB
- Extremely malformed files (e.g. multi-header sheets with merged cells) may need manual pre-processing

---

## 📁 Project Structure

```
bi/
├── backend/
│   ├── config/settings.py
│   ├── core/                   # models, views, pipeline orchestration, serializers, urls
│   ├── ai_engine/               # gemini_client, nl_to_sql, chart_selector, forecaster, insight_generator
│   ├── data_engine/             # cleaner, loader, db_utils, sql/, management/commands/
│   ├── reports/                 # pdf_builder, generators, templates
│   ├── conftest.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── api/client.js        # fetch-based API client
│       ├── components/          # AnswerCard, ChartCard, DataTable, FileUpload, etc.
│       ├── hooks/
│       └── App.js
├── conftest.py
└── db.sqlite3
```

---

## 📄 License

No license currently specified — treat as private/educational use unless a `LICENSE` file is added.
