# Real Time Fact Verifier

A lightweight, ML-free fact-checking web app built with **FastAPI**, **SQLite**, **httpx/asyncio**, and **Streamlit**.

Submit a news headline, viral forward, or factual claim to:
1. Clean messy text (URLs, emojis, hashtags, bracketed tags, and spam/filler phrases) with Python regex (`re`).
2. Check a local **SQLite** cache (`CACHE_TTL_HOURS`, default 6 hours) to save daily API quota.
3. Query the **Google Fact Check Tools API** and **GNews API** (or **NewsData.io**) concurrently using `httpx` + `asyncio`.
4. Normalize diverse ClaimReview publisher ratings into **`TRUE`**, **`FALSE`**, **`MISLEADING`**, or **`UNVERIFIED`** (plus recycled-claim detection for reviews older than 180 days).
5. Display the color-coded verdict, clickable fact-check sources with review dates, and related news cards highlighting trusted domains.

## Project structure

```text
Real-Time-Fact-Verifier/
├── .env.example                 # Template environment variables
├── .gitignore                   # Excludes .env, secrets.toml, *.db, .venv/
├── render.yaml                  # Render Blueprint for backend deployment
├── Procfile                     # Railway / Procfile-based start command
├── fly.toml                     # Fly.io backend deployment config
├── Dockerfile                   # Container image for Fly.io / Railway
├── backend/
│   ├── main.py                  # FastAPI app (POST /verify + GET /health)
│   ├── config.py                # python-dotenv settings loader
│   ├── schemas.py               # Strict Pydantic v2 schemas
│   ├── cleaner.py               # Regex claim cleaner & cache key builder
│   ├── verdict.py               # 4-label verdict mapper & date aging check
│   ├── cache.py                 # SQLite TTL cache
│   ├── clients.py               # Concurrent async httpx API clients
│   ├── requirements.txt         # FastAPI 0.169.0 & backend dependencies
│   └── tests/                   # pytest unit & API tests
└── frontend/
    ├── .streamlit/
    │   ├── config.toml          # Dual light/dark Streamlit theme
    │   └── secrets.toml.example # Streamlit Community Cloud secrets example
    ├── app.py                   # Thin Streamlit UI
    ├── api_client.py            # requests wrapper with graceful error handling
    ├── requirements.txt         # Streamlit 1.69.0 & frontend dependencies
    └── tests/                   # AppTest headless UI tests
```

## 1. Setup and API keys

### Create a virtual environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt -r frontend/requirements.txt
```

### Generate your free API keys

1. **Google Fact Check Tools API (Claim Search)**
   - Open Google Cloud Console → create/select a project → enable **Fact Check Tools API**.
   - Go to **APIs & Services → Credentials → Create credentials → API key**.
   - Set `GOOGLE_FACTCHECK_API_KEY` in `.env`.
2. **GNews API (default, 100 free requests/day)**
   - Sign up at https://gnews.io/ and copy your API key.
   - Set `GNEWS_API_KEY` in `.env` (keep `NEWS_PROVIDER=gnews`).
3. **Optional alternative: NewsData.io (200 free credits/day)**
   - Sign up at https://newsdata.io/ and copy your API key.
   - Set `NEWS_PROVIDER=newsdata` and `NEWSDATA_API_KEY` in `.env`.

### Configure `.env`

Copy `.env.example` to `.env` (if not already present) and paste your keys. `.env` is excluded from Git by `.gitignore`.

## 2. Run locally

Start the **FastAPI backend** on port `8000`:

```powershell
uvicorn backend.main:app --reload --port 8000
```

Interactive Swagger UI is available at: http://localhost:8000/docs

In a second terminal, start the **Streamlit frontend** on port `8501`:

```powershell
streamlit run frontend/app.py --server.port 8501
```

Open: http://localhost:8501

## 3. Test

Run the automated test suite (regex cleaner, 4-label verdict mapper, SQLite cache TTL expiry, FastAPI endpoint, and Streamlit `AppTest` checks):

```powershell
pytest
```

### Manual test matrix

Check behavior in Swagger UI (`/docs`) and Streamlit (`http://localhost:8501`) across:
- **Known true**: well-documented scientific or historical claims (e.g., NASA James Webb images).
- **Known false**: widely debunked hoaxes wrapped in noisy headline text (`BREAKING!! ... share before deleted`).
- **Misleading**: claims with `Mostly False`, `Half True`, `Missing context`, or conflicting reviews.
- **Old / recycled**: older debunked claims (verifies the `Older / recycled` warning badge when the newest review is >180 days old).
- **Brand-new unverified**: breaking/novel claims with no published `ClaimReview` yet (returns `UNVERIFIED` plus any related live news).

## 4. Deploy

### Backend (Render / Railway / Fly.io)

- **Render**: Push this repo to GitHub, select **New → Blueprint**, point to `render.yaml`, and enter your secret env vars (`GOOGLE_FACTCHECK_API_KEY`, `GNEWS_API_KEY`, etc.).
- **Railway**: Connect your GitHub repo (uses `Procfile` or `Dockerfile`), add the same environment variables in **Variables**, and expose port `8000`.
- **Fly.io**: Update `app` in `fly.toml`, run `fly secrets set GOOGLE_FACTCHECK_API_KEY=... GNEWS_API_KEY=...`, then run `fly deploy`.

Verify deployment via `https://<your-backend-url>/health` and `https://<your-backend-url>/docs`.

### Frontend (Streamlit Community Cloud)

1. Push this repo to GitHub (confirm `.env` and `frontend/.streamlit/secrets.toml` are NOT tracked).
2. In **Streamlit Community Cloud**, create a new app:
   - **Repository**: your GitHub repo
   - **Main file path**: `frontend/app.py`
3. In **App Settings → Secrets**, add:

```toml
BACKEND_URL = "https://your-backend-service.onrender.com"
```

Streamlit reads `BACKEND_URL` from `st.secrets` automatically and falls back to environment variables / `http://localhost:8000` locally.
