
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb

from app.services.rag.embedding_service import (
    MODEL_NAME,
    EXPECTED_EMBEDDING_DIMENSION,
    encode_passages,
    encode_queries,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]

CHROMA_DB_PATH = PROJECT_ROOT / "data" / "chroma_db"

COLLECTION_NAME = "indian_constitution"

DEFAULT_BATCH_SIZE = 16


def serialize_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """
    Convert chunk metadata into ChromaDB-compatible values.

    ChromaDB metadata supports scalar values. Lists and nested
    objects are stored as JSON strings.

    source_text is excluded because the actual chunk text is
    already stored as the ChromaDB document.
    """
    clean_metadata = {}

    for key, value in metadata.items():

        if key == "source_text":
            continue

        if value is None:
            continue

        if isinstance(value, (str, int, float, bool)):
            clean_metadata[key] = value

        elif isinstance(value, (list, dict, tuple)):
            clean_metadata[key] = json.dumps(
                value,
                ensure_ascii=False,
                default=str,
            )

        else:
            clean_metadata[key] = str(value)

    return clean_metadata


@lru_cache(maxsize=1)
def get_chroma_client():
    """
    Return a persistent ChromaDB client.

    Database location:
        backend-python/data/chroma_db/
    """
    CHROMA_DB_PATH.mkdir(
        parents=True,
        exist_ok=True,
    )

    return chromadb.PersistentClient(
        path=str(CHROMA_DB_PATH)
    )


@lru_cache(maxsize=1)
def get_vector_collection():
    """
    Get or create the Indian Constitution vector collection.

    Cosine distance is used because the E5 embeddings
    are normalized.
    """
    client = get_chroma_client()

    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={
            "hnsw:space": "cosine",
            "embedding_model": MODEL_NAME,
            "embedding_dimension": EXPECTED_EMBEDDING_DIMENSION,
            "source_document": "Constitution of India",
        },
    )


def upsert_chunks(
    chunks: list[dict],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict:
    """
    Generate passage embeddings and persist legal chunks.

    Expected chunk structure:
        {
            "id": "...",
            "text": "...",
            "metadata": {...}
        }

    Existing IDs are updated instead of duplicated.
    """
    if not chunks:
        return {
            "status": "success",
            "inserted_or_updated": 0,
            "collection_count": get_vector_collection().count(),
        }

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    ids = []
    documents = []
    metadatas = []

    for index, chunk in enumerate(chunks):

        if not isinstance(chunk, dict):
            raise TypeError(
                f"Chunk at index {index} must be a dictionary."
            )

        chunk_id = chunk.get("id")
        text = chunk.get("text")
        metadata = chunk.get("metadata", {})

        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError(
                f"Chunk at index {index} has an invalid ID."
            )

        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Chunk at index {index} has empty or invalid text."
            )

        if not isinstance(metadata, dict):
            raise TypeError(
                f"Metadata for chunk {chunk_id} must be a dictionary."
            )

        ids.append(chunk_id)
        documents.append(text)
        metadatas.append(serialize_metadata(metadata))

    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate chunk IDs detected.")

    collection = get_vector_collection()

    processed = 0

    for start in range(0, len(chunks), batch_size):

        end = start + batch_size

        batch_documents = documents[start:end]
        batch_ids = ids[start:end]
        batch_metadatas = metadatas[start:end]

        embeddings = encode_passages(
            batch_documents,
            batch_size=batch_size,
        )

        if len(embeddings) != len(batch_documents):
            raise RuntimeError(
                "Embedding count does not match document count."
            )

        if any(
            len(vector) != EXPECTED_EMBEDDING_DIMENSION
            for vector in embeddings
        ):
            raise RuntimeError(
                "An embedding has an unexpected dimension."
            )

        collection.upsert(
            ids=batch_ids,
            documents=batch_documents,
            metadatas=batch_metadatas,
            embeddings=embeddings,
        )

        processed += len(batch_documents)

    return {
        "status": "success",
        "inserted_or_updated": processed,
        "collection_count": collection.count(),
        "collection_name": COLLECTION_NAME,
        "database_path": str(CHROMA_DB_PATH),
    }







def query_similar_chunks(query: str, n_results: int = 5) -> list[dict]:
    """
    Provision-aware retrieval for the Indian Constitution.

    1. Explicit article references:
       Return one best chunk per requested article.

    2. Broad Fundamental Rights questions:
       Use category-balanced retrieval across major rights themes,
       then fill remaining slots using the original query.

    3. Specific Fundamental Rights questions:
       Restrict semantic retrieval to Part III and deduplicate
       by article.

    4. Other questions:
       Preserve normal semantic retrieval.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    if (
        not isinstance(n_results, int)
        or isinstance(n_results, bool)
        or n_results < 1
    ):
        raise ValueError("n_results must be a positive integer.")

    collection = get_vector_collection()
    total_documents = collection.count()

    if total_documents == 0:
        return []

    query_text = query.strip()

    # ---------------------------------------------------------
    # Shared result conversion
    # ---------------------------------------------------------

    def convert_results(search_results):
        converted = []

        ids = search_results.get("ids", [[]])[0]
        documents = search_results.get("documents", [[]])[0]
        metadatas = search_results.get("metadatas", [[]])[0]
        distances = search_results.get("distances", [[]])[0]

        for chunk_id, document, metadata, distance in zip(
            ids, documents, metadatas, distances
        ):
            distance = float(distance)

            converted.append({
                "id": chunk_id,
                "text": document,
                "metadata": metadata or {},
                "distance": distance,
                "similarity": 1.0 - distance,
            })

        return converted

    def semantic_search(
        search_query: str,
        limit: int,
        part_filter: str | None = None,
    ):
        embedding = encode_queries([search_query])[0]

        search_arguments = {
            "query_embeddings": [embedding],
            "n_results": min(limit, total_documents),
            "include": ["documents", "metadatas", "distances"],
        }

        if part_filter:
            search_arguments["where"] = {"part": part_filter}

        search_results = collection.query(**search_arguments)

        return convert_results(search_results)

    def deduplicate_by_article(items):
        best_by_article = {}

        for item in items:
            article_number = item["metadata"].get("article_number")

            article_key = (
                str(article_number)
                if article_number is not None
                else f"chunk:{item['id']}"
            )

            existing = best_by_article.get(article_key)

            if (
                existing is None
                or item["similarity"] > existing["similarity"]
            ):
                best_by_article[article_key] = item

        return sorted(
            best_by_article.values(),
            key=lambda item: item["similarity"],
            reverse=True,
        )

    # ---------------------------------------------------------
    # 1. Detect explicit article references
    # ---------------------------------------------------------

    article_pattern = re.compile(
        r"\b(?:articles?|arts?\.?)\s+"
        r"((?:\d{1,3}[A-Z]?\s*(?:,|and|&)?\s*)+)",
        re.IGNORECASE,
    )

    article_references = []

    for match in article_pattern.finditer(query_text):
        references = re.findall(
            r"\b\d{1,3}[A-Z]?\b",
            match.group(1),
            re.IGNORECASE,
        )

        for reference in references:
            normalized = reference.upper()

            if normalized not in article_references:
                article_references.append(normalized)

    # ---------------------------------------------------------
    # 2. Explicit article retrieval
    # ---------------------------------------------------------

    if article_references:

        query_embedding = encode_queries([query_text])[0]

        results = []

        for article_number in article_references:

            article_results = collection.query(
                query_embeddings=[query_embedding],
                where={"article_number": article_number},
                n_results=1,
                include=["documents", "metadatas", "distances"],
            )

            article_chunks = convert_results(article_results)

            if article_chunks:
                results.append(article_chunks[0])

            if len(results) >= n_results:
                break

        return results

    # ---------------------------------------------------------
    # 3. Classify rights-related questions
    # ---------------------------------------------------------

    broad_rights_pattern = re.compile(
        r"\bfundamental\s+rights\b"
        r"|\bpart\s+iii\b"
        r"|\bconstitutional\s+rights\b",
        re.IGNORECASE,
    )

    concept_patterns = {
        "equality": re.compile(
            r"\bequality\b|\bequal\s+protection\b|\bdiscrimination\b",
            re.IGNORECASE,
        ),
        "freedom": re.compile(
            r"\bfreedom\b|\bspeech\b|\bexpression\b",
            re.IGNORECASE,
        ),
        "life": re.compile(
            r"\blife\b|\bpersonal\s+liberty\b|\bright\s+to\s+life\b",
            re.IGNORECASE,
        ),
        "religion": re.compile(
            r"\breligion\b|\breligious\b|\bconscience\b",
            re.IGNORECASE,
        ),
        "remedies": re.compile(
            r"\bremedies\b|\bwrit\b|\benforcement\b",
            re.IGNORECASE,
        ),
    }

    matched_concepts = [
        concept
        for concept, pattern in concept_patterns.items()
        if pattern.search(query_text)
    ]

    is_broad_rights_query = bool(
        broad_rights_pattern.search(query_text)
    )

    is_specific_rights_query = bool(matched_concepts)

    # A query mentioning one specific rights theme is treated as
    # focused, even if it also says "Fundamental Rights".
    is_focused_rights_query = (
        is_specific_rights_query
        and len(matched_concepts) == 1
    )

    # ---------------------------------------------------------
    # 4. Specific Fundamental Rights retrieval
    # ---------------------------------------------------------

    if is_specific_rights_query and (
        not is_broad_rights_query or is_focused_rights_query
    ):

        candidates = semantic_search(
            query_text,
            limit=max(n_results * 4, 20),
            part_filter="Part III",
        )

        return deduplicate_by_article(candidates)[:n_results]

    # ---------------------------------------------------------
    # 5. Broad Fundamental Rights: category-balanced retrieval
    # ---------------------------------------------------------

    if is_broad_rights_query:

        category_queries = [
            "Equality before law and prohibition of discrimination",
            "Freedom of speech expression and constitutional freedoms",
            "Right to life and personal liberty under the Constitution",
            "Freedom of conscience and free profession and practice of religion",
            "Constitutional remedies and enforcement of Fundamental Rights",
        ]

        selected_results = []
        selected_articles = set()
        selected_ids = set()

        candidate_limit = min(
            max(n_results * 4, 20),
            total_documents,
        )

        # First pass: retrieve the best distinct provision for
        # each major rights category.
        for category_query in category_queries:

            candidates = semantic_search(
                category_query,
                limit=candidate_limit,
                part_filter="Part III",
            )

            for item in candidates:

                article_number = item["metadata"].get("article_number")

                article_key = (
                    str(article_number)
                    if article_number is not None
                    else f"chunk:{item['id']}"
                )

                if article_key in selected_articles:
                    continue

                if item["id"] in selected_ids:
                    continue

                selected_results.append(item)
                selected_articles.add(article_key)
                selected_ids.add(item["id"])

                break

            if len(selected_results) >= n_results:
                return selected_results[:n_results]

        # Second pass: fill remaining slots using the original
        # question's semantic ranking.
        original_candidates = semantic_search(
            query_text,
            limit=candidate_limit,
            part_filter="Part III",
        )

        for item in deduplicate_by_article(original_candidates):

            article_number = item["metadata"].get("article_number")

            article_key = (
                str(article_number)
                if article_number is not None
                else f"chunk:{item['id']}"
            )

            if article_key in selected_articles:
                continue

            if item["id"] in selected_ids:
                continue

            selected_results.append(item)
            selected_articles.add(article_key)
            selected_ids.add(item["id"])

            if len(selected_results) >= n_results:
                break

        return selected_results[:n_results]

    # ---------------------------------------------------------
    # 6. Standard semantic retrieval
    # ---------------------------------------------------------

    candidates = semantic_search(
        query_text,
        limit=n_results,
    )

    return candidates


def get_collection_stats() -> dict:
    """
    Return basic information about the vector collection.
    """
    collection = get_vector_collection()

    return {
        "collection_name": COLLECTION_NAME,
        "document_count": collection.count(),
        "embedding_model": MODEL_NAME,
        "embedding_dimension": EXPECTED_EMBEDDING_DIMENSION,
        "database_path": str(CHROMA_DB_PATH),
    }
