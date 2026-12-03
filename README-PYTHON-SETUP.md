# Ethical Kranti AI — Python backend edition

This package preserves the existing React frontend and replaces the Node/Express
backend with a Python FastAPI service.

## What is runnable in this package
- Existing React application and its existing routes/components.
- FastAPI backend with health endpoint and Swagger docs.
- Secure server-side Gemini or Groq API integration.
- Existing React search flow now calls FastAPI.
- Backend response is normalized to the Gemini-style `candidates` structure
  expected by the current `TextResultBox` and `FullAnalysis` components.

## Run in VS Code (Windows)

### 1. Frontend
Open a terminal at the project root:

```powershell
npm install
Copy-Item .env.example .env
npm start
```

The React app normally opens at http://localhost:5000 (if CRA selects a
different port, add that origin to `backend-python/.env`).

### 2. Backend
Open a second terminal:

```powershell
cd backend-python
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend-python/.env` and add your Gemini key:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
```

Then start:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Check http://127.0.0.1:8000/api/health and http://127.0.0.1:8000/docs.

To use Groq instead, set `LLM_PROVIDER=groq` and add `GROQ_API_KEY`.

## Important scope note
This is a complete runnable React + FastAPI migration foundation with live LLM
research routing. The advanced RAG, LangGraph multi-agent, MCP server, evaluation,
database and observability packages are listed as optional next-stage dependencies,
not falsely represented as already implemented. They require legal source datasets,
retrieval pipelines, tests and configuration before they can be claimed as features.

## Security
The source archive included local `.env` files. They have been excluded from this
clean package. Revoke any API keys that were present in the original archive and
create fresh keys. Never commit `.env` files.
