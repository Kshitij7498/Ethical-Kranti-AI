
from app.services.rag.article_parser import parse_constitution_articles
from app.services.rag.chunker import chunk_constitution
from app.services.rag.vector_store import (
    get_vector_collection,
    serialize_metadata,
    upsert_chunks,
)


EXPECTED_ARTICLE_COUNT = 50
EXPECTED_CHUNK_COUNT = 75
INGEST_BATCH_SIZE = 16


def build_constitution_chunks() -> list[dict]:
    """
    Parse the Constitution and generate validated legal chunks.

    These expected counts are safety checks for the initial
    Constitution pilot. Update them deliberately if the
    source document or chunking strategy changes.
    """
    print("Loading Constitution articles...")

    articles = parse_constitution_articles()

    print(f"Parsed article records: {len(articles)}")

    if len(articles) != EXPECTED_ARTICLE_COUNT:
        raise RuntimeError(
            f"Expected {EXPECTED_ARTICLE_COUNT} article records, "
            f"but received {len(articles)}. "
            "Review the parser output before ingestion."
        )

    print("\nGenerating legal chunks...")

    chunks = chunk_constitution(articles)

    print(f"Generated chunks: {len(chunks)}")

    if len(chunks) != EXPECTED_CHUNK_COUNT:
        raise RuntimeError(
            f"Expected {EXPECTED_CHUNK_COUNT} chunks, "
            f"but received {len(chunks)}. "
            "Review the chunker output before ingestion."
        )

    ids = [chunk.get("id") for chunk in chunks]

    if len(ids) != len(set(ids)):
        raise RuntimeError("Duplicate chunk IDs detected.")

    for index, chunk in enumerate(chunks):

        if not isinstance(chunk.get("text"), str):
            raise RuntimeError(
                f"Invalid text in chunk at index {index}."
            )

        if not chunk["text"].strip():
            raise RuntimeError(
                f"Empty text in chunk at index {index}."
            )

        if not isinstance(chunk.get("metadata"), dict):
            raise RuntimeError(
                f"Invalid metadata in chunk at index {index}."
            )

        if chunk["metadata"].get("chunk_id") != chunk["id"]:
            raise RuntimeError(
                f"Chunk ID and metadata ID mismatch: {chunk['id']}."
            )

    return chunks


def verify_ingested_chunks(chunks: list[dict]) -> dict:
    """
    Verify that all expected chunk IDs and original text
    are present in ChromaDB.

    Also verifies that source_text was not duplicated
    into ChromaDB metadata.
    """
    collection = get_vector_collection()

    stored_count = collection.count()

    if stored_count != len(chunks):
        raise RuntimeError(
            f"Expected {len(chunks)} stored documents, "
            f"but ChromaDB contains {stored_count}. "
            "No documents have been automatically deleted."
        )

    expected_by_id = {
        chunk["id"]: chunk
        for chunk in chunks
    }

    expected_ids = list(expected_by_id.keys())

    stored = collection.get(
        ids=expected_ids,
        include=[
            "documents",
            "metadatas",
        ],
    )

    stored_documents = dict(
        zip(stored["ids"], stored["documents"])
    )

    stored_metadatas = dict(
        zip(stored["ids"], stored["metadatas"])
    )

    missing_ids = []
    text_mismatches = []
    metadata_mismatches = []
    source_text_leaks = []

    for chunk_id, original in expected_by_id.items():

        if chunk_id not in stored_documents:
            missing_ids.append(chunk_id)
            continue

        if stored_documents[chunk_id] != original["text"]:
            text_mismatches.append(chunk_id)

        actual_metadata = stored_metadatas.get(chunk_id) or {}

        expected_metadata = serialize_metadata(
            original["metadata"]
        )

        if actual_metadata != expected_metadata:
            metadata_mismatches.append(chunk_id)

        if "source_text" in actual_metadata:
            source_text_leaks.append(chunk_id)

    if missing_ids:
        raise RuntimeError(
            f"Missing stored chunk IDs: {missing_ids}"
        )

    if text_mismatches:
        raise RuntimeError(
            f"Original text mismatch for: {text_mismatches}"
        )

    if metadata_mismatches:
        raise RuntimeError(
            f"Metadata mismatch for: {metadata_mismatches}"
        )

    if source_text_leaks:
        raise RuntimeError(
            f"source_text found in metadata: {source_text_leaks}"
        )

    return {
        "status": "verified",
        "expected_documents": len(chunks),
        "stored_documents": stored_count,
        "verified_ids": len(stored_documents),
        "text_mismatches": 0,
        "metadata_mismatches": 0,
        "source_text_leaks": 0,
    }


def run_ingestion() -> dict:
    """
    Execute the initial Indian Constitution ingestion.

    Uses upsert, so rerunning this operation updates the
    same chunk IDs instead of creating duplicate records.
    """
    print("=" * 60)
    print("ETHICAL KRANTI AI - CONSTITUTION RAG INGESTION")
    print("=" * 60)

    chunks = build_constitution_chunks()

    print("\nStarting ChromaDB ingestion...")
    print(f"Batch size: {INGEST_BATCH_SIZE}")

    ingestion_result = upsert_chunks(
        chunks=chunks,
        batch_size=INGEST_BATCH_SIZE,
    )

    print("\nINGESTION RESULT:")
    for key, value in ingestion_result.items():
        print(f"{key}: {value}")

    print("\nVerifying stored documents...")

    verification_result = verify_ingested_chunks(chunks)

    print("\nVERIFICATION RESULT:")
    for key, value in verification_result.items():
        print(f"{key}: {value}")

    print("\n" + "=" * 60)
    print("CONSTITUTION INGESTION COMPLETED SUCCESSFULLY")
    print("=" * 60)

    return {
        "ingestion": ingestion_result,
        "verification": verification_result,
    }


if __name__ == "__main__":
    run_ingestion()
