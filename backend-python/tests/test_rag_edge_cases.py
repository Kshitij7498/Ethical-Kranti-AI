
"""
Ethical Kranti AI - RAG Retrieval Edge-Case Tests

Purpose:
These tests protect retrieval behaviour that is not fully covered
by test_rag_retrieval.py.

They use the actual ChromaDB collection and embedding model.
The Constitution corpus must therefore be ingested before running them.
"""

import pytest

from app.services.rag.vector_store import query_similar_chunks


def get_article_numbers(results):
    """
    Extract article numbers from retrieved chunks.

    This helper makes assertions easier to read and avoids
    repeating metadata-access code in every test.
    """
    return [
        str(item["metadata"].get("article_number"))
        for item in results
    ]


def test_article_21_and_21a_are_retrieved_separately():
    """
    Purpose:
    Article 21 concerns life and personal liberty.
    Article 21A concerns the right to education.

    The retriever must not confuse these two provisions simply
    because their article numbers are similar.
    """

    article_21 = query_similar_chunks(
        "Explain Article 21",
        n_results=5,
    )

    article_21a = query_similar_chunks(
        "Explain Article 21A",
        n_results=5,
    )

    assert get_article_numbers(article_21) == ["21"]
    assert get_article_numbers(article_21a) == ["21A"]


def test_article_19_explicit_retrieval():
    """
    Purpose:
    Verify that an explicit Article 19 query retrieves Article 19.

    This protects retrieval of constitutional freedoms, including
    freedom of speech and expression.
    """

    results = query_similar_chunks(
        "Explain Article 19 and freedom of speech",
        n_results=5,
    )

    assert results
    assert get_article_numbers(results) == ["19"]


def test_article_32_explicit_retrieval():
    """
    Purpose:
    Article 32 concerns constitutional remedies.

    This test ensures that an explicit Article 32 request does not
    accidentally retrieve another Fundamental Rights provision.
    """

    results = query_similar_chunks(
        "Explain Article 32",
        n_results=5,
    )

    assert results
    assert get_article_numbers(results) == ["32"]


@pytest.mark.parametrize("article_number", ["31", "31D"])
def test_omitted_articles_are_not_retrieved(article_number):
    """
    Purpose:
    Articles 31 and 31D are marked as omitted in our current
    Constitution corpus.

    The retriever must not fabricate or substitute another article
    when a user explicitly asks for an omitted provision.

    This test verifies corpus retrieval behaviour, not the legal
    history or present legal status of those provisions.
    """

    results = query_similar_chunks(
        f"Explain Article {article_number}",
        n_results=5,
    )

    assert results == []


def test_focused_fundamental_rights_query_stays_in_part_three():
    """
    Purpose:
    A focused Fundamental Rights question should retrieve
    provisions from Part III.

    This protects the Part III filter and prevents unrelated
    Directive Principles or Fundamental Duties from appearing
    in focused Fundamental Rights results.
    """

    results = query_similar_chunks(
        "Freedom of speech and expression",
        n_results=5,
    )

    assert results
    assert all(
        item["metadata"].get("part") == "Part III"
        for item in results
    )


def test_retrieved_chunks_have_valid_text_and_metadata():
    """
    Purpose:
    Every retrieved chunk should contain usable text and
    identifiable constitutional metadata.

    This protects the evidence passed from ChromaDB to the LLM.
    """

    results = query_similar_chunks(
        "Right to life and personal liberty",
        n_results=5,
    )

    assert results

    for item in results:
        assert isinstance(item["id"], str)
        assert item["id"].strip()

        assert isinstance(item["text"], str)
        assert item["text"].strip()

        assert isinstance(item["metadata"], dict)
        assert item["metadata"].get("article_number") is not None

        assert isinstance(item["similarity"], float)
        assert isinstance(item["distance"], float)

        # The original source text should not be duplicated
        # inside ChromaDB metadata.
        assert "source_text" not in item["metadata"]


def test_repeated_query_returns_consistent_article_order():
    """
    Purpose:
    Run the same query twice and compare the retrieved article order.

    This is a basic repeatability regression check. It does not
    measure benchmark ranking quality or retrieval accuracy.
    """

    query = "Equality before law and prohibition of discrimination"

    first_results = query_similar_chunks(query, n_results=5)
    second_results = query_similar_chunks(query, n_results=5)

    assert first_results
    assert second_results

    assert [
        item["id"] for item in first_results
    ] == [
        item["id"] for item in second_results
    ]


@pytest.mark.parametrize(
    "invalid_query",
    [
        "",
        "   ",
        "\n\t",
    ],
)
def test_retrieval_rejects_empty_or_whitespace_queries(invalid_query):
    """
    Purpose:
    The retrieval function must reject queries that contain
    no meaningful text.

    This tests the vector-store function directly, independently
    of FastAPI request validation.
    """

    with pytest.raises(ValueError, match="non-empty string"):
        query_similar_chunks(invalid_query, n_results=5)


@pytest.mark.parametrize(
    "invalid_n_results",
    [
        0,
        -1,
        1.5,
        True,
    ],
)
def test_retrieval_rejects_invalid_result_limits(invalid_n_results):
    """
    Purpose:
    n_results must be a positive integer.

    This prevents invalid result limits from reaching ChromaDB.
    Boolean values are also rejected even though Python treats
    bool as a subclass of int.
    """

    with pytest.raises(ValueError, match="positive integer"):
        query_similar_chunks(
            "Explain Article 21",
            n_results=invalid_n_results,
        )
