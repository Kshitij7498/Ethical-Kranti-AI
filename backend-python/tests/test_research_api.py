
"""
Ethical Kranti AI - Research API Regression Tests

Purpose:
Verify the /api/research endpoint's request validation,
response structure, evidence handling, and failure responses.

External LLM calls are mocked so these tests do not consume
API credits or depend on external provider availability.
"""

import httpx

from fastapi.testclient import TestClient

from app.main import app
from app.api.routes import research as research_route


# Disable propagation of unexpected server exceptions so that
# tests can inspect the actual HTTP 500 response.
client = TestClient(
    app,
    raise_server_exceptions=False,
)


def sample_retrieved_chunk():
    """
    Return a predictable example of a retrieved constitutional chunk.

    This is test data, not a claim that the chunk was retrieved
    from the live Constitution database.
    """
    return {
        "id": "test_article_21_chunk",
        "text": "No person shall be deprived of his life or personal liberty except according to procedure established by law.",
        "metadata": {
            "article_number": "21",
            "title": "Protection of life and personal liberty",
            "structural_path": "Part III > Article 21",
            "pdf_pages": [42],
            "source": "Constitution of India",
            "source_authority": "Government of India - India Code",
            "source_url": "https://indiacode.gov.in/",
            "document_version": "As on 10th September, 2026",
        },
        "similarity": 0.89,
        "distance": 0.11,
    }


def test_research_api_success_response(monkeypatch):
    """
    Purpose:
    Verify the successful /api/research response structure.

    The test checks that the API preserves the existing React
    response contract: candidates, provider, model and sources.
    """

    async def fake_generate_research(
        query,
        settings,
        provider,
        context,
    ):
        return (
            "Article 21 protects life and personal liberty.",
            "test-model",
            "groq",
        )

    monkeypatch.setattr(
        research_route,
        "query_similar_chunks",
        lambda query, n_results: [sample_retrieved_chunk()],
    )

    monkeypatch.setattr(
        research_route,
        "generate_research",
        fake_generate_research,
    )

    response = client.post(
        "/api/research",
        json={
            "searchQuery": "Explain Article 21",
            "provider": "groq",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "candidates" in data
    assert "provider" in data
    assert "model" in data
    assert "sources" in data

    assert data["provider"] == "groq"
    assert data["model"] == "test-model"

    assert len(data["candidates"]) == 1
    assert data["candidates"][0]["content"]["role"] == "model"

    assert len(data["sources"]) == 1
    assert data["sources"][0]["article_number"] == "21"


def test_research_api_rejects_empty_query():
    """
    Purpose:
    Pydantic validates the request before the research route runs.

    An empty searchQuery violates the schema's min_length=1 rule
    and should therefore return HTTP 422.
    """

    response = client.post(
        "/api/research",
        json={"searchQuery": ""},
    )

    assert response.status_code == 422


def test_research_api_rejects_whitespace_only_query():
    """
    Purpose:
    A string containing spaces passes the basic minimum-length
    schema check, but the route strips whitespace.

    The route should then reject the empty result with HTTP 400.
    """

    response = client.post(
        "/api/research",
        json={"searchQuery": "     "},
    )

    assert response.status_code == 400
    assert "legal research question" in response.json()["detail"]


def test_research_api_rejects_query_exceeding_schema_limit():
    """
    Purpose:
    ResearchRequest has a maximum length of 12,000 characters.

    Requests exceeding that schema limit should be rejected
    before retrieval or LLM generation begins.
    """

    response = client.post(
        "/api/research",
        json={"searchQuery": "A" * 12001},
    )

    assert response.status_code == 422


def test_research_api_rejects_invalid_provider():
    """
    Purpose:
    The request schema only accepts 'gemini' or 'groq'.

    Invalid provider names should be rejected with HTTP 422.
    """

    response = client.post(
        "/api/research",
        json={
            "searchQuery": "Explain Article 21",
            "provider": "invalid-provider",
        },
    )

    assert response.status_code == 422


def test_research_api_rejects_missing_search_query():
    """
    Purpose:
    searchQuery is a required request field.

    This verifies that the API does not silently process
    requests that omit the legal research question.
    """

    response = client.post(
        "/api/research",
        json={"provider": "groq"},
    )

    assert response.status_code == 422


def test_research_api_passes_empty_retrieval_context_to_llm(monkeypatch):
    """
    Purpose:
    Verify that the route passes an empty retrieval result
    to the LLM service instead of inventing source records.

    The mocked LLM response represents an abstention.
    This test verifies context handling, not the real LLM's
    ability to follow the legal evidence prompt.
    """

    captured_context = {}

    async def fake_generate_research(
        query,
        settings,
        provider,
        context,
    ):
        captured_context["value"] = context

        return (
            "I could not retrieve supporting constitutional evidence.",
            "test-model",
            "groq",
        )

    monkeypatch.setattr(
        research_route,
        "query_similar_chunks",
        lambda query, n_results: [],
    )

    monkeypatch.setattr(
        research_route,
        "generate_research",
        fake_generate_research,
    )

    response = client.post(
        "/api/research",
        json={"searchQuery": "Explain an unsupported legal topic"},
    )

    assert response.status_code == 200
    assert captured_context["value"] == []
    assert response.json()["sources"] == []


def test_research_api_returns_504_on_provider_timeout(monkeypatch):
    """
    Purpose:
    Simulate an external LLM provider timeout.

    The API should return HTTP 504 Gateway Timeout rather
    than exposing an unhandled exception to the frontend.
    """

    async def fake_generate_research(
        query,
        settings,
        provider,
        context,
    ):
        raise httpx.TimeoutException("Simulated provider timeout")

    monkeypatch.setattr(
        research_route,
        "query_similar_chunks",
        lambda query, n_results: [sample_retrieved_chunk()],
    )

    monkeypatch.setattr(
        research_route,
        "generate_research",
        fake_generate_research,
    )

    response = client.post(
        "/api/research",
        json={"searchQuery": "Explain Article 21"},
    )

    assert response.status_code == 504
    assert "timed out" in response.json()["detail"]


def test_research_api_returns_502_on_runtime_provider_error(monkeypatch):
    """
    Purpose:
    Simulate a runtime failure returned by the LLM service.

    The route maps RuntimeError to HTTP 502 Bad Gateway.
    This protects the API's provider-failure handling.
    """

    async def fake_generate_research(
        query,
        settings,
        provider,
        context,
    ):
        raise RuntimeError("Simulated provider failure")

    monkeypatch.setattr(
        research_route,
        "query_similar_chunks",
        lambda query, n_results: [sample_retrieved_chunk()],
    )

    monkeypatch.setattr(
        research_route,
        "generate_research",
        fake_generate_research,
    )

    response = client.post(
        "/api/research",
        json={"searchQuery": "Explain Article 21"},
    )

    assert response.status_code == 502
    assert "Simulated provider failure" in response.json()["detail"]


def test_research_api_returns_safe_500_on_unexpected_error(monkeypatch):
    """
    Purpose:
    Simulate an unexpected internal research-service failure.

    The API should return a generic error message rather than
    exposing internal exception details to the frontend.
    """

    async def fake_generate_research(
        query,
        settings,
        provider,
        context,
    ):
        raise ValueError("Internal test exception")

    monkeypatch.setattr(
        research_route,
        "query_similar_chunks",
        lambda query, n_results: [sample_retrieved_chunk()],
    )

    monkeypatch.setattr(
        research_route,
        "generate_research",
        fake_generate_research,
    )

    response = client.post(
        "/api/research",
        json={"searchQuery": "Explain Article 21"},
    )

    assert response.status_code == 500
    assert "Unexpected research service error" in response.json()["detail"]

    # Internal exception details should not leak to the client.
    assert "Internal test exception" not in response.text




def test_research_api_returns_413_when_route_query_limit_is_exceeded(
    monkeypatch,
):
    """
    Purpose:
    Test the route-level query length validation independently
    of the Pydantic request schema.

    The request schema permits up to 12,000 characters.
    We mock get_settings() with a smaller limit so that a
    schema-valid request reaches the route's HTTP 413 branch.

    This verifies that:
    - The route reads its configuration through get_settings().
    - The route enforces max_query_chars.
    - An oversized query returns HTTP 413.
    """

    from types import SimpleNamespace

    # Provide test-specific settings without modifying real configuration.
    test_settings = SimpleNamespace(
        max_query_chars=10,
    )

    monkeypatch.setattr(
        research_route,
        "get_settings",
        lambda: test_settings,
    )

    response = client.post(
        "/api/research",
        json={
            "searchQuery": "A" * 11,
            "provider": "groq",
        },
    )

    assert response.status_code == 413
    assert "10-character limit" in response.json()["detail"]



def test_research_api_returns_503_on_llm_configuration_error(
    monkeypatch,
):
    """
    Purpose:
    Simulate an LLM configuration failure, such as missing provider
    credentials or incomplete provider configuration.

    The API should return HTTP 503 Service Unavailable and preserve
    the configuration error message.
    """

    async def fake_generate_research(
        query,
        settings,
        provider,
        context,
    ):
        raise research_route.LLMConfigurationError(
            "Simulated missing provider configuration"
        )

    monkeypatch.setattr(
        research_route,
        "query_similar_chunks",
        lambda query, n_results: [sample_retrieved_chunk()],
    )

    monkeypatch.setattr(
        research_route,
        "generate_research",
        fake_generate_research,
    )

    response = client.post(
        "/api/research",
        json={
            "searchQuery": "Explain Article 21",
            "provider": "groq",
        },
    )

    assert response.status_code == 503
    assert "Simulated missing provider configuration" in (
        response.json()["detail"]
    )
