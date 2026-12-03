from fastapi import APIRouter, HTTPException
import httpx

from app.core.config import get_settings
from app.schemas.research import ResearchRequest
from app.services.llm_service import (
    LLMConfigurationError,
    generate_research,
)

router = APIRouter(prefix="/api", tags=["research"])


@router.post("/research")
async def research(request: ResearchRequest):
    settings = get_settings()
    query = request.searchQuery.strip()

    if not query:
        raise HTTPException(status_code=400, detail="Please enter a legal research question.")
    if len(query) > settings.max_query_chars:
        raise HTTPException(
            status_code=413,
            detail=f"Query exceeds the {settings.max_query_chars}-character limit.",
        )

    try:
        answer, model, provider = await generate_research(
            query, settings, request.provider
        )
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail="The AI provider timed out. Please try again.",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unexpected research service error. Check the backend terminal.",
        ) from exc

    # Preserve the Gemini response shape expected by the existing React result pages.
    return {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": answer}],
                    "role": "model",
                },
                "finishReason": "STOP",
            }
        ],
        "provider": provider,
        "model": model,
    }
