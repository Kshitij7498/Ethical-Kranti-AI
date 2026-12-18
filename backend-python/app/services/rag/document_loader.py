
from pathlib import Path

import pymupdf


PROJECT_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_CONSTITUTION_PATH = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "constitution"
    / "constitution_of_india_2026.pdf"
)


def load_pdf_pages(
    pdf_path: str | Path = DEFAULT_CONSTITUTION_PATH,
    start_page: int = 37,
    end_page: int = 56,
) -> list[dict]:
    """
    Extract text from a selected range of PDF pages.

    Page numbers are 1-based PDF page numbers, not printed
    page numbers appearing in the document footer.
    """

    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"Constitution PDF not found: {pdf_path}"
        )

    if start_page < 1 or end_page < start_page:
        raise ValueError("Invalid PDF page range.")

    pages = []

    with pymupdf.open(pdf_path) as document:

        if end_page > len(document):
            raise ValueError(
                f"Requested page {end_page}, "
                f"but PDF contains only {len(document)} pages."
            )

        for page_number in range(start_page, end_page + 1):

            page = document[page_number - 1]

            text = page.get_text("text")

            pages.append({
                "pdf_page": page_number,
                "text": text,
            })

    return pages
