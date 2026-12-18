
import json

import httpx
from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.schemas.research import ResearchRequest
from app.services.llm_service import (
    LLMConfigurationError,
    generate_research,
)
from app.services.rag.vector_store import query_similar_chunks


router = APIRouter(prefix="/api", tags=["research"])

RAG_TOP_K = 5


def normalize_pdf_pages(value) -> list[int]:
    """
    Normalize PDF page metadata into a list of page numbers.
    ChromaDB may return serialized JSON strings.
    """
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return []

    if not isinstance(value, list):
        return []

    normalized_pages = []

    for page in value:
        try:
            normalized_pages.append(int(page))
        except (TypeError, ValueError):
            continue

    return normalized_pages


def build_source_references(retrieved_chunks: list[dict]) -> list[dict]:
    """
    Build frontend-friendly references from retrieved chunks.

    These are retrieved references, not necessarily sources
    explicitly cited or relied upon in the generated answer.
    """
    sources = []
    seen = set()

    for chunk in retrieved_chunks:
        metadata = chunk.get("metadata", {})

        article_number = metadata.get("article_number")
        title = metadata.get("title")
        pdf_pages = normalize_pdf_pages(
            metadata.get("pdf_pages", [])
        )

        source_key = (
            article_number,
            title,
            tuple(pdf_pages),
        )

        if source_key in seen:
            continue

        seen.add(source_key)

        sources.append({
            "article_number": article_number,
            "title": title,
            "structural_path": metadata.get("structural_path"),
            "pdf_pages": pdf_pages,
            "source": metadata.get("source"),
            "source_authority": metadata.get("source_authority"),
            "source_url": metadata.get("source_url"),
            "document_version": metadata.get("document_version"),
            "similarity": round(
                float(chunk.get("similarity", 0.0)), 4
            ),
            "reference_status": "retrieved_not_verified_as_cited",
        })

    return sources


@router.post("/research")
async def research(request: ResearchRequest):
    settings = get_settings()
    query = request.searchQuery.strip()

    if not query:
        raise HTTPException(
            status_code=400,
            detail="Please enter a legal research question.",
        )

    if len(query) > settings.max_query_chars:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Query exceeds the {settings.max_query_chars}-character limit."
            ),
        )

    try:
        # Retrieve relevant constitutional provisions.
        retrieved_chunks = query_similar_chunks(
            query,
            n_results=RAG_TOP_K,
        )

        # Pass retrieved material to the selected LLM.
        answer, model, provider = await generate_research(
            query,
            settings,
            request.provider,
            context=retrieved_chunks,
        )

        sources = build_source_references(retrieved_chunks)

    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail="The AI provider timed out. Please try again.",
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                "Unexpected research service error. "
                "Check the backend terminal."
            ),
        ) from exc

    # Preserve the existing React response contract.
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
        "sources": sources,
    }
