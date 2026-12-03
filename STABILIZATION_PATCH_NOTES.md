# Ethical Kranti AI — Stabilization Patch

This package preserves the existing React + FastAPI project and applies the following fixes:

- Removed the stale `public/script.js` reference that caused the browser to parse an HTML fallback as JavaScript.
- Fixed Markdown rendering by removing the invalid paragraph wrapper.
- Removed fabricated sample legal statistics/charts from FullAnalysis; only the generated research response is presented.
- Routed translation through FastAPI (`POST /api/translate`) to avoid browser-side CORS preflight failures. The translation service remains dependent on the availability of the configured LibreTranslate public instance.
- Removed all `.env` files, virtual environments, and `node_modules` from this ZIP. No API credentials are included.

## Setup

1. Copy `backend-python/.env.example` to `backend-python/.env`. Add your newly generated Groq API key locally. Do not commit or share this file.
2. In a terminal, `cd backend-python`, activate your virtual environment, install dependencies with `pip install -r requirements.txt`, then run `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`.
3. In a second terminal at the project root, run `npm install` and `npm start`.
4. Open `http://localhost:5000` and test search. Test translation by selecting Hindi or Marathi on a result.

## Notes

- This patch was inspected statically. Live Groq and LibreTranslate requests require your own credentials and network access, so they have not been claimed as live-tested.
- React Router, Recharts defaultProps, and CRA WebSocket warnings are not changed in this patch; they are generally development/deprecation warnings and should be investigated separately if they persist after a clean restart.
