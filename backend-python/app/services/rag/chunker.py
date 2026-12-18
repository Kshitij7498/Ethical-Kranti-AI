
import hashlib
import re


DEFAULT_CHUNK_SIZE = 1200
DEFAULT_CHUNK_OVERLAP = 180

CLAUSE_PATTERN = re.compile(
    r"^[ \t]*(?:[*]+\s*)?(?:\d+\[)?\((\d+)\)",
    re.MULTILINE,
)

LETTER_MARKER_PATTERN = re.compile(
    r"^[ \t]*(?:[*]+\s*)?(?:\d+\[)?\(([a-z])\)",
    re.MULTILINE,
)

ARTICLE_31A_CLAUSE_2_PATTERN = re.compile(
    r"^[ \t]*(?:\d+\[)?\(2\)",
    re.MULTILINE,
)


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def create_chunk_id(article_number, chunk_index, text):
    content_hash = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()[:12]

    return (
        f"constitution-article-{article_number}"
        f"-chunk-{chunk_index:03d}-{content_hash}"
    )


def split_at_clause_boundaries(text: str) -> list[str]:
    matches = list(CLAUSE_PATTERN.finditer(text))

    if not matches:
        return [text.strip()] if text.strip() else []

    units = []

    if matches[0].start() > 0:
        introductory_text = text[:matches[0].start()].strip()

        if introductory_text:
            units.append(introductory_text)

    for index, match in enumerate(matches):
        start = match.start()

        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )

        unit = text[start:end].strip()

        if unit:
            units.append(unit)

    return units


def pack_legal_units(
    units: list[str],
    chunk_size: int,
) -> list[str]:

    chunks = []
    current = ""

    for unit in units:
        candidate = current + "\n" + unit if current else unit

        if len(candidate) <= chunk_size:
            current = candidate

        else:
            if current:
                chunks.append(current.strip())

            current = unit

    if current:
        chunks.append(current.strip())

    return chunks


def build_article_31a_segments(text: str) -> list[dict]:
    """
    Split Article 31A using its actual legal hierarchy.

    Clause (1):
        (a) through (e)

    Clause (2):
        (a) and (b)

    Roman-numeral provisions inside clause (2)(a)
    remain together with their parent sub-clause.
    """

    clause_2_match = ARTICLE_31A_CLAUSE_2_PATTERN.search(text)

    if not clause_2_match:
        return []

    clause_2_position = clause_2_match.start()

    letter_matches = list(
        LETTER_MARKER_PATTERN.finditer(text)
    )

    clause_1_markers = [
        match
        for match in letter_matches
        if match.start() < clause_2_position
    ]

    clause_2_markers = [
        match
        for match in letter_matches
        if match.start() > clause_2_position
        and match.group(1) in {"a", "b"}
    ]

    if not clause_1_markers or not clause_2_markers:
        return []

    boundaries = [
        (match.start(), "letter", match.group(1))
        for match in clause_1_markers
    ]

    boundaries.append(
        (clause_2_position, "number", "2")
    )

    boundaries.extend(
        (match.start(), "letter_2", match.group(1))
        for match in clause_2_markers
    )

    boundaries.sort(key=lambda item: item[0])

    segments = []

    first_letter_position = clause_1_markers[0].start()

    clause_1_context = text[:first_letter_position].strip()

    clause_2_header_end = clause_2_markers[0].start()

    clause_2_context = text[
        clause_2_position:clause_2_header_end
    ].strip()

    for index, (start, marker_type, label) in enumerate(boundaries):

        end = (
            boundaries[index + 1][0]
            if index + 1 < len(boundaries)
            else len(text)
        )

        segment_text = text[start:end]

        if marker_type == "letter":
            structural_path = f"31A(1)({label})"
            context_prefix = clause_1_context

        elif marker_type == "number":
            structural_path = "31A(2)"
            context_prefix = ""

        else:
            structural_path = f"31A(2)({label})"
            context_prefix = clause_2_context

        segments.append({
            "text": segment_text,
            "structural_path": structural_path,
            "context_prefix": context_prefix,
        })

    # Preserve the introductory heading and clause (1) lead-in.
    introductory_text = text[:first_letter_position]

    if introductory_text.strip():
        segments.insert(0, {
            "text": introductory_text,
            "structural_path": "31A(1)-preamble",
            "context_prefix": "",
        })

    return segments


def build_article_51a_segments(text: str) -> list[dict]:
    """
    Split Article 51A into individual fundamental duties.

    Handles the amendment marker before duty (k), such as 2[(k).
    """

    matches = [
        match
        for match in LETTER_MARKER_PATTERN.finditer(text)
        if match.group(1) in set("abcdefghijk")
    ]

    if len(matches) < 10:
        return []

    first_marker_position = matches[0].start()

    introductory_text = text[:first_marker_position]

    segments = []

    if introductory_text.strip():
        segments.append({
            "text": introductory_text,
            "structural_path": "51A-preamble",
            "context_prefix": "",
        })

    for index, match in enumerate(matches):

        start = match.start()

        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )

        duty_letter = match.group(1)

        segments.append({
            "text": text[start:end],
            "structural_path": f"51A({duty_letter})",
            "context_prefix": introductory_text.strip(),
        })

    return segments


def get_structured_segments(article: dict) -> list[dict]:
    article_number = article.get("article_number")
    text = article.get("text", "")

    if article_number == "31A":
        return build_article_31a_segments(text)

    if article_number == "51A":
        return build_article_51a_segments(text)

    return []


def chunk_article(
    article: dict,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[dict]:

    if article.get("status") != "available":
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    if overlap < 0:
        raise ValueError("overlap cannot be negative.")

    article_text = normalize_text(article.get("text", ""))

    if not article_text:
        return []

    structured_segments = get_structured_segments(article)

    if structured_segments:
        raw_chunks = structured_segments

    else:
        legal_units = split_at_clause_boundaries(article_text)

        packed_chunks = pack_legal_units(
            legal_units,
            chunk_size,
        )

        raw_chunks = [
            {
                "text": chunk_text,
                "structural_path": article.get("article_number"),
                "context_prefix": "",
            }
            for chunk_text in packed_chunks
        ]

    chunks = []

    for index, raw_chunk in enumerate(raw_chunks, start=1):

        chunk_text = raw_chunk["text"]

        if not chunk_text.strip():
            continue

        chunk_id = create_chunk_id(
            article["article_number"],
            index,
            chunk_text,
        )

        metadata = {
            key: value
            for key, value in article.items()
            if not key.startswith("_")
            and key not in {"text", "character_count"}
        }

        metadata.update({
            "chunk_id": chunk_id,
            "chunk_index": index,
            "chunk_count": len(raw_chunks),
            "chunk_size": len(chunk_text),
            "chunking_strategy": (
                "legal_hierarchy_aware"
                if structured_segments
                else "legal_clause_aware"
            ),
            "structural_path": raw_chunk["structural_path"],
            "context_prefix": raw_chunk["context_prefix"],
        })

        chunks.append({
            "id": chunk_id,
            "text": chunk_text,
            "metadata": metadata,
        })

    return chunks


def chunk_constitution(
    articles: list[dict],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[dict]:

    all_chunks = []

    for article in articles:
        all_chunks.extend(
            chunk_article(
                article,
                chunk_size=chunk_size,
                overlap=overlap,
            )
        )

    return all_chunks
