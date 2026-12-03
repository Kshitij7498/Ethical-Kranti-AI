# Python FastAPI backend

## Requirements
- Python 3.12 recommended
- A Gemini API key or Groq API key

## Windows / VS Code setup

Open a terminal in this `backend-python` directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `GEMINI_API_KEY`. Keep the key only in this backend `.env`.
Do not use `REACT_APP_*` for secret keys.

Start the API:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open:
- http://127.0.0.1:8000/api/health
- http://127.0.0.1:8000/docs

Choose Groq instead by setting `LLM_PROVIDER=groq` and providing `GROQ_API_KEY`.
The request endpoint is `POST /api/research` with JSON `{ "searchQuery": "..." }`.

## Optional advanced dependencies

`requirements-ai.txt` lists packages intended for later RAG, MCP, evaluation,
database and observability implementation. They are intentionally not installed
by default: some are large and require additional configuration/data. Their
presence in the requirements list does not mean those features are implemented
in this initial runnable migration.
