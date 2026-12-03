
import logging
import os

import httpx
from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.schemas.translation import TranslationRequest
from app.services.llm_service import (
    translate_with_groq,
    LLMConfigurationError,
)

router = APIRouter(prefix="/api", tags=["translation"])

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = {
    "en", "hi", "mr", "te", "ta", "kn"
}

TRANSLATION_URL = os.getenv(
    "TRANSLATION_URL",
    "http://127.0.0.1:5000/translate"
)

TRANSLATION_API_KEY = os.getenv(
    "TRANSLATION_API_KEY", ""
).strip()


async def translate_with_libretranslate(
    text: str,
    source: str,
    target: str,
) -> str:

    payload = {
        "q": text,
        "source": source,
        "target": target,
        "format": "text",
    }

    if TRANSLATION_API_KEY:
        payload["api_key"] = TRANSLATION_API_KEY

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(60.0),
        follow_redirects=True,
    ) as client:

        response = await client.post(
            TRANSLATION_URL,
            json=payload,
        )

    if response.is_error:
        logger.error(
            "LibreTranslate error | Status: %s | Body: %s",
            response.status_code,
            response.text[:1000],
        )

        raise RuntimeError(
            f"LibreTranslate returned HTTP {response.status_code}."
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            "LibreTranslate returned an invalid response."
        ) from exc

    translated = data.get("translatedText")

    if not isinstance(translated, str) or not translated.strip():
        raise RuntimeError(
            "LibreTranslate returned an empty translation."
        )

    return translated.strip()


@router.post("/translate")
async def translate(request: TranslationRequest):

    source = request.source.strip().lower()
    target = request.target.strip().lower()

    if (
        source not in SUPPORTED_LANGUAGES
        or target not in SUPPORTED_LANGUAGES
    ):
        raise HTTPException(
            status_code=400,
            detail="Unsupported translation language.",
        )

    if source == target:
        return {
            "translatedText": request.text,
            "provider": "none",
        }

    settings = get_settings()

    try:

        # Use local LibreTranslate for English <-> Hindi.
        if {source, target} == {"en", "hi"}:

            translated = await translate_with_libretranslate(
                request.text,
                source,
                target,
            )

            provider = "LibreTranslate"

        else:

            # Use Groq for other supported language combinations.
            translated, model = await translate_with_groq(
                request.text,
                source,
                target,
                settings,
            )

            provider = f"Groq ({model})"

        logger.info(
            "Translation successful | %s -> %s | Provider: %s",
            source,
            target,
            provider,
        )

        return {
            "translatedText": translated,
            "provider": provider,
        }

    except LLMConfigurationError as exc:
        logger.error("Translation configuration error: %s", exc)

        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except httpx.TimeoutException as exc:
        logger.exception("Translation provider timed out.")

        raise HTTPException(
            status_code=504,
            detail="Translation provider timed out.",
        ) from exc

    except httpx.RequestError as exc:
        logger.exception("Translation provider connection error.")

        raise HTTPException(
            status_code=502,
            detail="Could not connect to the translation provider.",
        ) from exc

    except RuntimeError as exc:
        logger.exception("Translation provider error.")

        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected translation error.")

        raise HTTPException(
            status_code=500,
            detail="An unexpected translation error occurred.",
        ) from exc
