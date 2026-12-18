import re

from app.services.rag.document_loader import load_pdf_pages


SOURCE_METADATA = {
    "source": "Constitution of India",
    "source_authority": "Government of India - India Code",
    "document_version": "As on 10th September, 2026",
    "source_type": "constitutional_provision",
    "language": "English",
    "source_url": (
        "https://indiacode.gov.in/server/api/core/"
        "bitstreams/2bd776ff-891e-444c-9344-f63df7b299fc/content"
    ),
}


PART_CONFIG = {
    "Part III": {
        "start_page": 37,
        "end_page": 51,
        "title": "Fundamental Rights",
    },
    "Part IV": {
        "start_page": 52,
        "end_page": 55,
        "title": "Directive Principles of State Policy",
    },
    "Part IVA": {
        "start_page": 56,
        "end_page": 56,
        "title": "Fundamental Duties",
    },
}


EXPECTED_ARTICLES = {
    "Part III": {
        *(str(number) for number in range(12, 36)),
        "21A",
        "31A",
        "31B",
        "31C",
        "31D",
    },
    "Part IV": {
        *(str(number) for number in range(36, 52)),
        "39A",
        "43A",
        "43B",
        "48A",
    },
    "Part IVA": {"51A"},
}


BOUNDARY_ONLY_ARTICLES = {
    "Part III": {"132A"},
}


NON_ARTICLE_SECTION_HEADINGS = {
    "General",
    "Right to Equality",
    "Right to Freedom",
    "Right against Exploitation",
    "Right to Freedom of Religion",
    "Cultural and Educational Rights",
    "Right to Constitutional Remedies",
}


# These are editorial amendment notes in the inspected PDF.
# The marker must be followed by whitespace so operative text
# such as (4), (a), and (b) is not misclassified.
AMENDMENT_NOTE_START = re.compile(
    r"^\s*(?P<marker>[*]+)\s+"
    r"(?P<body>(?:Cl\.|Sub-clause)(?:\s|$).*)$"
)


def get_part_for_page(page_number: int) -> str | None:
    for part, config in PART_CONFIG.items():
        if config["start_page"] <= page_number <= config["end_page"]:
            return part
    return None


def clean_pdf_line(line: str) -> str | None:
    line = line.strip()

    if not line:
        return None

    if line in {
        "IndiaCode",
        "THE CONSTITUTION OF INDIA",
    }:
        return None

    if re.fullmatch(r"\d+", line):
        return None

    if re.fullmatch(
        r"\(Part\s+(?:III|IV|IVA)\s*[.—–-].*\)",
        line,
        flags=re.IGNORECASE,
    ):
        return None

    return line


def is_footnote_start(line: str) -> bool:
    return bool(re.match(r"^\s*[1-9]\.\s+", line))


def extract_editorial_notes_by_page(
    pages: list[dict] | None = None,
) -> dict[int, list[str]]:
    if pages is None:
        pages = load_pdf_pages()

    notes_by_page = {}

    for page in pages:
        page_number = page["pdf_page"]
        notes = []
        inside_footnotes = False

        for raw_line in page["text"].splitlines():
            line = raw_line.strip()

            if not line or line == "IndiaCode":
                continue

            if is_footnote_start(line):
                inside_footnotes = True

            if inside_footnotes:
                notes.append(line)

        if notes:
            notes_by_page[page_number] = notes

    return notes_by_page


def get_article_boundary_candidates(part: str) -> set[str]:
    return (
        EXPECTED_ARTICLES.get(part, set())
        | BOUNDARY_ONLY_ARTICLES.get(part, set())
    )


def detect_article_heading(
    line: str,
    part: str,
) -> tuple[str, str] | None:
    candidates = get_article_boundary_candidates(part)

    for article_number in sorted(candidates, key=len, reverse=True):
        pattern = (
            r"^\s*\d*\s*\[?\s*"
            + re.escape(article_number)
            + r"\.\s*(.*)$"
        )

        match = re.match(pattern, line)

        if match:
            return article_number, match.group(1).strip()

    return None


def get_page_events(page: dict) -> list[dict]:
    """
    Separate operative provision lines from editorial amendment notes.

    A starred operative provision such as (4) is retained.
    An editorial note such as  Cl. (4) shall stand substituted...
    is emitted as a separate event.
    """

    lines = page["text"].splitlines()
    events = []
    index = 0

    while index < len(lines):
        line = lines[index].strip()

        if not line:
            index += 1
            continue

        if is_footnote_start(line):
            break

        cleaned = clean_pdf_line(line)

        if cleaned is None:
            index += 1
            continue

        match = AMENDMENT_NOTE_START.match(cleaned)

        if not match:
            events.append({
                "event_type": "provision",
                "text": cleaned,
            })
            index += 1
            continue

        marker = match.group("marker")
        note_lines = [cleaned]
        is_inline_substitution = match.group("body").startswith("Cl.")

        index += 1

        while index < len(lines):
            next_line = lines[index].strip()

            if not next_line:
                index += 1
                continue

            if is_footnote_start(next_line):
                break

            next_cleaned = clean_pdf_line(next_line)

            if next_cleaned is None:
                index += 1
                continue

            # Page 44 contains four separate amendment notes.
            # Each new marker starts another note.
            if AMENDMENT_NOTE_START.match(next_cleaned):
                break

            note_lines.append(next_cleaned)
            index += 1

            # The Article 22 proposed substitution on page 43
            # ends with the quoted closing phrase below.
            if (
                is_inline_substitution
                and next_cleaned.endswith('.".')
            ):
                break

        note_text = "\n".join(note_lines).strip()

        notification_status = (
            "not yet notified"
            if re.search(
                r"date\s+(?:(?:yet\s+)?to\s+be\s+)?notified",
                note_text,
                flags=re.IGNORECASE,
            )
            else "not stated"
        )

        note_type = (
            "proposed_substitution"
            if "shall stand substituted by" in note_text
            else "amendment_history"
        )

        events.append({
            "event_type": "amendment_note",
            "text": note_text,
            "marker": marker,
            "note_type": note_type,
            "notification_status": notification_status,
        })

    return events


def get_page_body_lines(page: dict) -> list[str]:
    """Compatibility helper returning operative lines only."""

    return [
        event["text"]
        for event in get_page_events(page)
        if event["event_type"] == "provision"
    ]


def extract_article_title(article_text: str) -> str:
    match = re.search(r"[—–]|(?<!\w)-(?!\w)", article_text)

    if not match:
        return "Title requires manual verification"

    heading = article_text[:match.start()]

    heading = re.sub(
        r"^\s*\d{1,3}[A-Z]?\.\s*",
        "",
        heading,
    )

    heading = heading.replace("[", "").replace("]", "")
    heading = " ".join(heading.split()).strip()
    heading = re.sub(r"[.。]+$", "", heading)

    return heading.strip()

def detect_article_status(article_text: str) -> str:
    heading_area = article_text[:500]

    if re.search(
        r"\bOmitted\s+by\s+the\s+Constitution\b",
        heading_area,
        flags=re.IGNORECASE,
    ):
        return "omitted"

    return "available"


def finalize_article(article: dict | None) -> dict | None:
    if article is None:
        return None

    operative_text = "\n".join(article.pop("_lines")).strip()
    source_text = "\n".join(article.pop("_source_lines")).strip()

    article["title"] = extract_article_title(operative_text)
    article["text"] = operative_text
    article["source_text"] = source_text

    article["pdf_pages"] = sorted(set(article["pdf_pages"]))
    article["amendment_note_pages"] = sorted(
        set(article["amendment_note_pages"])
    )

    article["character_count"] = len(operative_text)
    article["status"] = detect_article_status(operative_text)

    return article


def parse_constitution_articles(
    pages: list[dict] | None = None,
) -> list[dict]:
    """
    Parse the selected Constitution provisions.

    Operative provisions and editorial amendment notes are stored
    separately. Source page references are retained.
    """

    if pages is None:
        pages = load_pdf_pages()

    notes_by_page = extract_editorial_notes_by_page(pages)

    articles = []
    current_article = None
    current_part = None

    def save_current_article():
        nonlocal current_article

        completed = finalize_article(current_article)

        if completed is not None:
            articles.append(completed)

        current_article = None

    for page in pages:
        page_number = page["pdf_page"]
        page_part = get_part_for_page(page_number)

        if page_part is None:
            continue

        if current_part is not None and page_part != current_part:
            save_current_article()

        current_part = page_part

        for event in get_page_events(page):
            line = event["text"]

            if event["event_type"] == "amendment_note":
                if current_article is not None:
                    current_article["_source_lines"].append(line)

                    current_article["amendment_notes"].append({
                        "pdf_page": page_number,
                        "note_type": event["note_type"],
                        "marker": event["marker"],
                        "notification_status": event[
                            "notification_status"
                        ],
                        "text": line,
                    })

                    current_article["amendment_note_pages"].append(
                        page_number
                    )

                continue

            heading = detect_article_heading(line, page_part)

            if heading:
                article_number, heading_remainder = heading

                save_current_article()

                if article_number not in EXPECTED_ARTICLES.get(
                    page_part, set()
                ):
                    continue

                heading_line = (
                    f"{article_number}. {heading_remainder}".rstrip()
                )

                current_article = {
                    **SOURCE_METADATA,
                    "part": page_part,
                    "part_title": PART_CONFIG[page_part]["title"],
                    "article_number": article_number,
                    "pdf_pages": [page_number],
                    "editorial_note_pages": [],
                    "amendment_notes": [],
                    "amendment_note_pages": [],
                    "_lines": [heading_line],
                    "_source_lines": [heading_line],
                }

                continue

            if current_article is None:
                continue

            if line in NON_ARTICLE_SECTION_HEADINGS:
                continue

            current_article["_lines"].append(line)
            current_article["_source_lines"].append(line)

            if page_number not in current_article["pdf_pages"]:
                current_article["pdf_pages"].append(page_number)

    save_current_article()

    for article in articles:
        article["editorial_note_pages"] = sorted({
            page_number
            for page_number in article["pdf_pages"]
            if page_number in notes_by_page
        })

    return articles


def get_article(
    articles: list[dict],
    article_number: str,
) -> dict | None:
    for article in articles:
        if article["article_number"] == article_number:
            return article

    return None
