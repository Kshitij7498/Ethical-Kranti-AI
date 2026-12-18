
"""
Ethical Kranti AI - Vector Store Unit Tests

Purpose:
Test metadata serialization, chunk ingestion, embedding validation,
retrieval control flow, duplicate handling, and collection statistics.

All ChromaDB and embedding operations are mocked. These tests do
not modify the real Constitution vector database and do not require
the embedding model to run.
"""

import pytest

from app.services.rag import vector_store


class FakeCollection:
    """
    Lightweight ChromaDB collection substitute.

    It records upsert and query calls so tests can verify the
    vector-store behaviour without accessing persistent storage.
    """

    def __init__(self, count=10, query_responses=None):
        self.document_count = count
        self.query_responses = query_responses or {}
        self.upsert_calls = []
        self.query_calls = []

    def count(self):
        return self.document_count

    def upsert(self, **kwargs):
        self.upsert_calls.append(kwargs)
        self.document_count += len(kwargs["ids"])

    def query(self, **kwargs):
        self.query_calls.append(kwargs)

        query_key = kwargs.get("query_embeddings", [[]])[0]
        return self.query_responses.get(
            query_key,
            {
                "ids": [[]],
                "documents": [[]],
                "metadatas": [[]],
                "distances": [[]],
            },
        )


def make_chunk(chunk_id="chunk_1", text="Example constitutional text", metadata=None):
    """
    Build a valid chunk for ingestion tests.

    The returned structure follows the production chunk contract.
    """
    return {
        "id": chunk_id,
        "text": text,
        "metadata": metadata or {"article_number": "21"},
    }


def make_search_result(items):
    """
    Convert simple test records into ChromaDB's nested query format.

    Each item contains id, text, metadata, and distance.
    """
    return {
        "ids": [[item["id"] for item in items]],
        "documents": [[item["text"] for item in items]],
        "metadatas": [[item["metadata"] for item in items]],
        "distances": [[item["distance"] for item in items]],
    }


def make_result_item(chunk_id, article_number, distance=0.1):
    """
    Create one predictable ChromaDB search result.

    Similarity is calculated by the production code as 1 - distance.
    """
    return {
        "id": chunk_id,
        "text": f"Constitutional text for Article {article_number}",
        "metadata": {
            "article_number": str(article_number),
            "part": "Part III",
        },
        "distance": distance,
    }


def test_serialize_metadata_preserves_supported_scalar_values():
    """
    Purpose:
    ChromaDB supports scalar metadata values directly.

    Verify that strings, integers, floats, and booleans remain
    unchanged during metadata serialization.
    """
    metadata = {
        "article_number": "21",
        "page": 42,
        "similarity": 0.95,
        "is_active": True,
    }

    result = vector_store.serialize_metadata(metadata)

    assert result == metadata


def test_serialize_metadata_removes_none_and_source_text():
    """
    Purpose:
    None values are not useful ChromaDB metadata values.

    source_text is excluded because the actual chunk text is
    already stored separately as the ChromaDB document.
    """
    metadata = {
        "article_number": "21",
        "optional_value": None,
        "source_text": "Original full source text",
    }

    result = vector_store.serialize_metadata(metadata)

    assert result == {"article_number": "21"}
    assert "source_text" not in result
    assert "optional_value" not in result


def test_serialize_metadata_converts_nested_values_to_json():
    """
    Purpose:
    Lists, dictionaries, and tuples must be serialized because
    ChromaDB metadata supports scalar values rather than nested
    Python structures.
    """
    import json

    metadata = {
        "pdf_pages": [42, 43],
        "details": {"part": "Part III"},
        "clauses": ("1", "2"),
    }

    result = vector_store.serialize_metadata(metadata)

    assert json.loads(result["pdf_pages"]) == [42, 43]
    assert json.loads(result["details"]) == {"part": "Part III"}
    assert json.loads(result["clauses"]) == ["1", "2"]


def test_serialize_metadata_converts_other_objects_to_strings():
    """
    Purpose:
    Unexpected metadata objects should be converted to strings
    rather than passed directly to ChromaDB.
    """

    class CustomValue:
        def __str__(self):
            return "custom-value"

    result = vector_store.serialize_metadata({
        "custom": CustomValue(),
    })

    assert result["custom"] == "custom-value"


def test_upsert_empty_chunks_returns_current_collection_count(monkeypatch):
    """
    Purpose:
    Empty ingestion should not generate embeddings or call upsert.

    It should return a successful zero-item result and report the
    existing collection count.
    """
    collection = FakeCollection(count=75)

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    result = vector_store.upsert_chunks([])

    assert result == {
        "status": "success",
        "inserted_or_updated": 0,
        "collection_count": 75,
    }

    assert collection.upsert_calls == []


@pytest.mark.parametrize("batch_size", [0, -1])
def test_upsert_rejects_invalid_batch_size(batch_size):
    """
    Purpose:
    Batch size must be at least one.

    Invalid batch sizes must be rejected before embedding or
    database operations begin.
    """
    with pytest.raises(ValueError, match="batch_size must be at least 1"):
        vector_store.upsert_chunks(
            [make_chunk()],
            batch_size=batch_size,
        )


@pytest.mark.parametrize(
    "invalid_chunk",
    [
        "not-a-dictionary",
        None,
        123,
    ],
)
def test_upsert_rejects_non_dictionary_chunks(invalid_chunk):
    """
    Purpose:
    Each input chunk must be a dictionary.

    This prevents malformed ingestion records from reaching
    metadata serialization or embedding generation.
    """
    with pytest.raises(TypeError, match="must be a dictionary"):
        vector_store.upsert_chunks([invalid_chunk])


@pytest.mark.parametrize(
    "chunk",
    [
        {"id": "", "text": "Valid text", "metadata": {}},
        {"id": None, "text": "Valid text", "metadata": {}},
        {"id": "chunk_1", "text": "", "metadata": {}},
        {"id": "chunk_1", "text": None, "metadata": {}},
    ],
)
def test_upsert_rejects_invalid_chunk_ids_or_text(chunk):
    """
    Purpose:
    Every chunk needs a non-empty string ID and non-empty text.

    This protects the identity and content of persisted legal
    evidence chunks.
    """
    with pytest.raises(ValueError):
        vector_store.upsert_chunks([chunk])


def test_upsert_rejects_non_dictionary_metadata():
    """
    Purpose:
    Chunk metadata must be a dictionary.

    Lists, strings, and other structures must not silently enter
    the metadata serialization pipeline.
    """
    chunk = {
        "id": "chunk_1",
        "text": "Valid constitutional text",
        "metadata": ["invalid"],
    }

    with pytest.raises(TypeError, match="must be a dictionary"):
        vector_store.upsert_chunks([chunk])


def test_upsert_rejects_duplicate_chunk_ids():
    """
    Purpose:
    Duplicate IDs within one ingestion batch can cause ambiguous
    persistence behaviour.

    The function must reject them before calling ChromaDB.
    """
    chunks = [
        make_chunk("duplicate_id"),
        make_chunk("duplicate_id"),
    ]

    with pytest.raises(ValueError, match="Duplicate chunk IDs"):
        vector_store.upsert_chunks(chunks)


def test_upsert_successfully_processes_multiple_batches(monkeypatch):
    """
    Purpose:
    Verify that ingestion divides chunks into batches, generates
    embeddings for each batch, and upserts all records.

    A mocked embedding function avoids loading the real model.
    """
    collection = FakeCollection(count=0)
    embedding_calls = []

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    def fake_encode_passages(texts, batch_size):
        embedding_calls.append(list(texts))

        return [
            [0.1] * vector_store.EXPECTED_EMBEDDING_DIMENSION
            for _ in texts
        ]

    monkeypatch.setattr(
        vector_store,
        "encode_passages",
        fake_encode_passages,
    )

    chunks = [
        make_chunk(f"chunk_{index}")
        for index in range(3)
    ]

    result = vector_store.upsert_chunks(
        chunks,
        batch_size=2,
    )

    assert result["status"] == "success"
    assert result["inserted_or_updated"] == 3
    assert result["collection_count"] == 3

    assert len(embedding_calls) == 2
    assert len(collection.upsert_calls) == 2

    assert collection.upsert_calls[0]["ids"] == [
        "chunk_0",
        "chunk_1",
    ]

    assert collection.upsert_calls[1]["ids"] == ["chunk_2"]

    for call in collection.upsert_calls:
        assert len(call["embeddings"]) == len(call["documents"])

    assert result["collection_name"] == vector_store.COLLECTION_NAME


def test_upsert_rejects_embedding_count_mismatch(monkeypatch):
    """
    Purpose:
    Every document must receive exactly one embedding.

    A mismatch indicates an embedding-service failure and must
    prevent invalid records from being persisted.
    """
    collection = FakeCollection(count=0)

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    monkeypatch.setattr(
        vector_store,
        "encode_passages",
        lambda texts, batch_size: [],
    )

    with pytest.raises(RuntimeError, match="Embedding count"):
        vector_store.upsert_chunks([make_chunk()])

    assert collection.upsert_calls == []


def test_upsert_rejects_unexpected_embedding_dimension(monkeypatch):
    """
    Purpose:
    All embeddings must match the configured model dimension.

    This prevents incompatible vectors from entering the
    Constitution collection.
    """
    collection = FakeCollection(count=0)

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    monkeypatch.setattr(
        vector_store,
        "encode_passages",
        lambda texts, batch_size: [[0.1, 0.2]],
    )

    with pytest.raises(RuntimeError, match="unexpected dimension"):
        vector_store.upsert_chunks([make_chunk()])

    assert collection.upsert_calls == []


def test_retrieval_returns_empty_when_collection_is_empty(monkeypatch):
    """
    Purpose:
    An empty collection must return an empty result immediately.

    No query embedding or ChromaDB search should be attempted.
    """
    collection = FakeCollection(count=0)

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    monkeypatch.setattr(
        vector_store,
        "encode_queries",
        lambda queries: pytest.fail(
            "Query embedding should not run for an empty collection."
        ),
    )

    assert vector_store.query_similar_chunks(
        "Explain Article 21"
    ) == []


def test_explicit_article_retrieval_stops_at_requested_result_count(
    monkeypatch,
):
    """
    Purpose:
    If the user requests one result for multiple explicit articles,
    retrieval should stop after the first available article.

    This protects the n_results limit in explicit article retrieval.
    """
    collection = FakeCollection(
        count=75,
        query_responses={
            "Explain Articles 14 and 19": make_search_result([
                make_result_item("article_14", "14"),
            ]),
        },
    )

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    monkeypatch.setattr(
        vector_store,
        "encode_queries",
        lambda queries: queries,
    )

    results = vector_store.query_similar_chunks(
        "Explain Articles 14 and 19",
        n_results=1,
    )

    assert len(results) == 1
    assert results[0]["metadata"]["article_number"] == "14"
    assert len(collection.query_calls) == 1



def test_broad_rights_retrieval_fills_remaining_slots_without_duplicates(
    monkeypatch,
):
    """
    Purpose:
    Broad Fundamental Rights retrieval first selects one result
    per category and then fills remaining slots using the original
    query's semantic ranking.

    This test verifies:
    - Duplicate article rejection.
    - Duplicate chunk-ID rejection.
    - Fallback retrieval.
    - The requested result limit.
    """
    category_queries = [
        "Equality before law and prohibition of discrimination",
        "Freedom of speech expression and constitutional freedoms",
        "Right to life and personal liberty under the Constitution",
        "Freedom of conscience and free profession and practice of religion",
        "Constitutional remedies and enforcement of Fundamental Rights",
    ]

    query_responses = {
        category_queries[0]: make_search_result([
            make_result_item("chunk_14", "14"),
        ]),
        category_queries[1]: make_search_result([
            # Same article: should be skipped by article deduplication.
            make_result_item("chunk_14", "14", distance=0.2),
        ]),
        category_queries[2]: make_search_result([
            make_result_item("chunk_21", "21"),
        ]),
        category_queries[3]: make_search_result([
            # Different article but duplicate chunk ID.
            make_result_item("chunk_14", "25"),
        ]),
        category_queries[4]: make_search_result([
            make_result_item("chunk_32", "32"),
        ]),
        "Fundamental rights in the Indian Constitution": make_search_result([
            make_result_item("chunk_14", "14"),
            make_result_item("chunk_19", "19"),
            make_result_item("chunk_21", "21"),
            # Duplicate chunk ID selected earlier; must be skipped.
            make_result_item("chunk_14", "25"),
            make_result_item("chunk_33", "33"),
        ]),
    }

    collection = FakeCollection(
        count=75,
        query_responses=query_responses,
    )

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    monkeypatch.setattr(
        vector_store,
        "encode_queries",
        lambda queries: queries,
    )

    results = vector_store.query_similar_chunks(
        "Fundamental rights in the Indian Constitution",
        n_results=5,
    )

    article_numbers = [
        item["metadata"]["article_number"]
        for item in results
    ]

    chunk_ids = [
        item["id"]
        for item in results
    ]

    assert len(results) == 5
    assert len(set(article_numbers)) == 5
    assert len(set(chunk_ids)) == 5

    assert article_numbers == ["14", "21", "32", "19", "33"]



def test_collection_stats_return_configured_collection_information(
    monkeypatch,
):
    """
    Purpose:
    Verify that collection statistics report the active collection,
    document count, embedding model, dimension, and database path.
    """
    collection = FakeCollection(count=75)

    monkeypatch.setattr(
        vector_store,
        "get_vector_collection",
        lambda: collection,
    )

    result = vector_store.get_collection_stats()

    assert result == {
        "collection_name": vector_store.COLLECTION_NAME,
        "document_count": 75,
        "embedding_model": vector_store.MODEL_NAME,
        "embedding_dimension": vector_store.EXPECTED_EMBEDDING_DIMENSION,
        "database_path": str(vector_store.CHROMA_DB_PATH),
    }
