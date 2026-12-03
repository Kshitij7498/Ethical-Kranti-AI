@echo off
cd /d "%~dp0"
if not exist .venv py -3.12 -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist .env (
  copy .env.example .env
  echo Created .env. Add your Gemini or Groq API key, then run run.bat again.
  pause
  exit /b 0
)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
