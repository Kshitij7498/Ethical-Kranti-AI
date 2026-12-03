from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.research import router as research_router
from app.api.routes.translation import router as translation_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="Ethical Kranti AI API",
    description=(
        "Python FastAPI backend for the Ethical Kranti AI legal research platform. "
        "The current release includes secure Gemini/Groq provider routing."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(research_router)
app.include_router(translation_router)


@app.get("/")
async def root():
    return {
        "application": "Ethical Kranti AI",
        "backend": "Python FastAPI",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "message": "Ethical Kranti AI Python backend is running",
        "provider": settings.llm_provider,
    }
