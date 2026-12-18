
"""
Ethical Kranti AI - Source Reference Regression Tests

Purpose:
Verify PDF page normalization and construction of source
references returned by the research API.

These tests protect source metadata integrity. They do not
independently verify the legal correctness of an AI answer.
"""

from app.api.routes.research import (
    normalize_pdf_pages,
    build_source_references,
)


def test_normalize_pdf_pages_from_json_string():
    """
    Purpose:
    ChromaDB may store list metadata as a JSON string.

    This verifies that a serialized list of PDF pages is converted
    into a normal Python list of integers.
    """

    result = normalize_pdf_pages("[37, 38, 39]")

    assert result == [37, 38, 39]


def test_normalize_pdf_pages_from_integer_list():
    """
    Purpose:
    Verify that an already-normalized list of page numbers
    remains unchanged.
    """

    result = normalize_pdf_pages([40, 41, 42])

    assert result == [40, 41, 42]


def test_normalize_pdf_pages_handles_invalid_values():
    """
    Purpose:
    Invalid or missing page metadata should not crash research.

    Invalid entries are ignored and unusable metadata becomes
    an empty list.
    """

    assert normalize_pdf_pages(None) == []
    assert normalize_pdf_pages("invalid-json") == []
    assert normalize_pdf_pages("not-a-list") == []
    assert normalize_pdf_pages([37, "invalid", 39]) == [37, 39]


def test_source_reference_contains_required_metadata():
    """
    Purpose:
    Verify that a retrieved chunk becomes a frontend-friendly
    source reference containing its article, title, page and
    document-version information.
    """

    chunks = [
        {
            "metadata": {
                "article_number": "21",
                "title": "Protection of life and personal liberty",
                "structural_path": "Part III > Article 21",
                "pdf_pages": "[42, 43]",
                "source": "Constitution of India",
                "source_authority": "Government of India - India Code",
                "source_url": "https://indiacode.gov.in/",
                "document_version": "As on 10th September, 2026",
            },
            "similarity": 0.89,
        }
    ]

    sources = build_source_references(chunks)

    assert len(sources) == 1

    source = sources[0]

    assert source["article_number"] == "21"
    assert source["title"] == "Protection of life and personal liberty"
    assert source["pdf_pages"] == [42, 43]
    assert source["document_version"] == "As on 10th September, 2026"


def test_retrieved_source_is_not_mislabeled_as_verified_citation():
    """
    Purpose:
    Retrieval alone does not prove that the generated answer
    actually relied on or cited a source.

    The reference status must preserve this distinction.
    """

    chunks = [
        {
            "metadata": {
                "article_number": "21",
                "title": "Protection of life and personal liberty",
                "pdf_pages": [42],
            },
            "similarity": 0.89,
        }
    ]

    sources = build_source_references(chunks)

    assert sources[0]["reference_status"] == (
        "retrieved_not_verified_as_cited"
    )


def test_duplicate_source_references_are_removed():
    """
    Purpose:
    Multiple retrieved chunks can belong to the same article
    and page range.

    The API should avoid displaying duplicate source references
    for identical article/title/page combinations.
    """

    chunks = [
        {
            "metadata": {
                "article_number": "21",
                "title": "Protection of life and personal liberty",
                "pdf_pages": [42],
            },
            "similarity": 0.89,
        },
        {
            "metadata": {
                "article_number": "21",
                "title": "Protection of life and personal liberty",
                "pdf_pages": [42],
            },
            "similarity": 0.87,
        },
    ]

    sources = build_source_references(chunks)

    assert len(sources) == 1
