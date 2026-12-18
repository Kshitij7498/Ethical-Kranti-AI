
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer


MODEL_NAME = "intfloat/multilingual-e5-small"
DEVICE = "cpu"
EXPECTED_EMBEDDING_DIMENSION = 384
DEFAULT_BATCH_SIZE = 16


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """
    Load the embedding model once and reuse it.

    The model runs locally on CPU. Its files are downloaded
    from Hugging Face on the first run if not already cached.
    """
    model = SentenceTransformer(
        MODEL_NAME,
        device=DEVICE,
    )

    actual_dimension = model.get_embedding_dimension()

    if actual_dimension != EXPECTED_EMBEDDING_DIMENSION:
        raise RuntimeError(
            f"Unexpected embedding dimension: {actual_dimension}. "
            f"Expected {EXPECTED_EMBEDDING_DIMENSION}."
        )

    return model


def _prepare_texts(
    texts: list[str],
    prefix: str,
) -> list[str]:
    """
    Validate text input and apply the E5 task prefix.
    """
    if not isinstance(texts, list):
        raise TypeError("texts must be a list of strings.")

    prepared = []

    for index, text in enumerate(texts):
        if not isinstance(text, str):
            raise TypeError(
                f"Item at index {index} must be a string."
            )

        cleaned_text = text.strip()

        if not cleaned_text:
            raise ValueError(
                f"Item at index {index} cannot be empty."
            )

        prepared.append(f"{prefix}{cleaned_text}")

    return prepared


def _encode(
    texts: list[str],
    prefix: str,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[list[float]]:
    """
    Generate normalized embeddings using the E5 model.

    Returns ordinary Python lists so vectors can be passed
    directly to ChromaDB.
    """
    if not texts:
        return []

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    prepared_texts = _prepare_texts(texts, prefix)

    model = get_embedding_model()

    embeddings = model.encode(
        prepared_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )

    if embeddings.ndim != 2:
        raise RuntimeError(
            f"Expected a 2D embedding matrix, got {embeddings.shape}."
        )

    if embeddings.shape[1] != EXPECTED_EMBEDDING_DIMENSION:
        raise RuntimeError(
            f"Unexpected vector dimension: {embeddings.shape[1]}."
        )

    if not np.isfinite(embeddings).all():
        raise RuntimeError(
            "Embedding generation produced non-finite values."
        )

    return embeddings.tolist()


def encode_passages(
    texts: list[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[list[float]]:
    """
    Generate embeddings for legal documents and RAG chunks.

    E5 passage prefix:
        passage: <legal document text>
    """
    return _encode(
        texts=texts,
        prefix="passage: ",
        batch_size=batch_size,
    )


def encode_queries(
    texts: list[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[list[float]]:
    """
    Generate embeddings for user research questions.

    E5 query prefix:
        query: <user question>
    """
    return _encode(
        texts=texts,
        prefix="query: ",
        batch_size=batch_size,
    )


def get_embedding_dimension() -> int:
    """
    Return the embedding vector dimension.
    """
    return get_embedding_model().get_embedding_dimension()
