
"""
Full source-verification audit for the Ethical Kranti AI golden benchmark.

Checks:
1. Dataset size and unique question IDs.
2. Expected answerability distribution and category distribution.
3. Required references for answerable questions.
4. Absence of expected references for unanswerable questions.
5. Article existence and expected PDF page alignment.
6. Required passage matches against parser text and the original PDF.

This script is read-only. It does not modify the benchmark or source PDF.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf

# Add backend-python to Python's module search path.
# This allows imports from the app package when running
# this script directly from the evaluation directory.
ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.rag.article_parser import parse_constitution_articles




BENCHMARK_PATH = ROOT / "evaluation" / "benchmark_questions.expanded.json"

PDF_PATH = (
    ROOT
    / "data"
    / "raw"
    / "constitution"
    / "constitution_of_india_2026.pdf"
)

EXPECTED_TOTAL = 50
EXPECTED_ANSWERABLE = 43
EXPECTED_UNANSWERABLE = 7

EXPECTED_CATEGORIES = {
    "Fundamental Rights": 12,
    "Directive Principles of State Policy": 8,
    "Fundamental Duties": 5,
    "Explicit Article references": 8,
    "Multi-Article": 5,
    "Clause-specific": 5,
    "Unanswerable / insufficient evidence": 7,
}


def normalize_legal_text(text):
    """
    Normalize extraction-only differences without changing legal wording.

    Removes editorial footnote wrappers such as 1[...], 2[...],
    quotation marks, and layout whitespace.

    Does not remove substantive words, numbers, clause labels,
    or constitutional punctuation.
    """
    text = str(text or "")

    # Remove opening editorial footnote markers such as 1[ and 2[.
    text = re.sub(r"(?<!\w)\d+\[", "", text)

    # Remove closing square brackets left by editorial wrappers.
    text = text.replace("]", "")

    # Normalize straight and typographic quotation marks.
    quote_characters = [
        "'",
        '"',
        "\u2018",
        "\u2019",
        "\u201c",
        "\u201d",
    ]

    for quote in quote_characters:
        text = text.replace(quote, "")

    # Normalize PDF line breaks and repeated whitespace.
    text = re.sub(r"\s+", " ", text).strip()

    return text.casefold()


def load_benchmark():
    if not BENCHMARK_PATH.exists():
        raise FileNotFoundError(
            f"Benchmark file not found: {BENCHMARK_PATH}"
        )

    with BENCHMARK_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, list):
        questions = data
    elif isinstance(data, dict):
        questions = data.get("questions", [])
    else:
        raise ValueError("Unsupported benchmark JSON structure.")

    if not isinstance(questions, list):
        raise ValueError("Benchmark questions must be a list.")

    return questions


def load_parser_articles():
    articles = parse_constitution_articles()

    if isinstance(articles, dict):
        if "articles" in articles:
            articles = articles["articles"]
        else:
            articles = list(articles.values())

    article_map = {}

    for article in articles:
        number = str(article.get("article_number", "")).strip()

        if number:
            article_map[number] = article

    return article_map


def get_pdf_page_text(pdf_document, page_number):
    """Return extracted text for a one-based PDF page number."""
    if not isinstance(page_number, int):
        return ""

    if page_number < 1 or page_number > len(pdf_document):
        return ""

    return pdf_document[page_number - 1].get_text("text")


def audit():
    print("=" * 88)
    print("ETHICAL KRANTI AI - FULL GOLDEN BENCHMARK SOURCE AUDIT")
    print("=" * 88)

    if not PDF_PATH.exists():
        raise FileNotFoundError(f"Constitution PDF not found: {PDF_PATH}")

    questions = load_benchmark()
    article_map = load_parser_articles()

    with pymupdf.open(PDF_PATH) as pdf_document:

        question_ids = [
            str(question.get("question_id", "")).strip()
            for question in questions
        ]

        unique_ids = set(question_ids)

        answerable = [
            q for q in questions
            if str(q.get("expected_answerability", "")).lower()
            == "answerable"
        ]

        unanswerable = [
            q for q in questions
            if str(q.get("expected_answerability", "")).lower()
            == "unanswerable"
        ]

        category_counts = Counter(
            q.get("category", "") for q in questions
        )

        print("\nDATASET SUMMARY")
        print("-" * 88)
        print(f"Total questions:       {len(questions)}")
        print(f"Unique question IDs:   {len(unique_ids)}")
        print(f"Answerable questions:  {len(answerable)}")
        print(f"Unanswerable questions:{len(unanswerable)}")
        print(f"Parser article count:  {len(article_map)}")
        print(f"PDF page count:        {len(pdf_document)}")

        print("\nCATEGORY DISTRIBUTION")
        print("-" * 88)

        for category, expected_count in EXPECTED_CATEGORIES.items():
            actual_count = category_counts.get(category, 0)
            status = "PASS" if actual_count == expected_count else "FAIL"

            print(
                f"{status} | {category}: "
                f"{actual_count} / {expected_count}"
            )

        structural_errors = []

        if len(questions) != EXPECTED_TOTAL:
            structural_errors.append(
                f"Expected {EXPECTED_TOTAL} questions; found {len(questions)}."
            )

        if len(unique_ids) != len(question_ids):
            structural_errors.append("Duplicate question IDs detected.")

        if "" in question_ids:
            structural_errors.append("One or more question IDs are missing.")

        if len(answerable) != EXPECTED_ANSWERABLE:
            structural_errors.append(
                f"Expected {EXPECTED_ANSWERABLE} answerable questions."
            )

        if len(unanswerable) != EXPECTED_UNANSWERABLE:
            structural_errors.append(
                f"Expected {EXPECTED_UNANSWERABLE} unanswerable questions."
            )

        for category, expected_count in EXPECTED_CATEGORIES.items():
            if category_counts.get(category, 0) != expected_count:
                structural_errors.append(
                    f"Category count mismatch: {category}"
                )

        unknown_categories = set(category_counts) - set(EXPECTED_CATEGORIES)

        if unknown_categories:
            structural_errors.append(
                f"Unexpected categories: {sorted(unknown_categories)}"
            )

        print("\nQUESTION AND REFERENCE AUDIT")
        print("-" * 88)

        total_references = 0
        passed_references = 0
        failed_references = 0
        unanswerable_passed = 0
        unanswerable_failed = 0

        for question in questions:
            question_id = question.get("question_id", "UNKNOWN")
            answerability = str(
                question.get("expected_answerability", "")
            ).lower()

            references = question.get("expected_references", [])

            if not isinstance(references, list):
                print(
                    f"FAIL | {question_id} | "
                    "expected_references must be a list"
                )
                structural_errors.append(
                    f"{question_id}: invalid expected_references structure."
                )
                continue

            if answerability == "unanswerable":
                reason = question.get("insufficient_evidence_reason")

                if references or not reason:
                    unanswerable_failed += 1
                    print(
                        f"FAIL | {question_id} | "
                        "Unanswerable record must have no references "
                        "and must explain insufficient evidence."
                    )
                else:
                    unanswerable_passed += 1
                    print(
                        f"PASS | {question_id} | "
                        "Correctly marked as insufficient evidence"
                    )

                continue

            if answerability != "answerable":
                structural_errors.append(
                    f"{question_id}: invalid answerability value "
                    f"{answerability!r}."
                )
                print(
                    f"FAIL | {question_id} | "
                    f"Unknown answerability: {answerability!r}"
                )
                continue

            if not question.get("expected_answer"):
                structural_errors.append(
                    f"{question_id}: expected_answer is empty."
                )

            if not references:
                structural_errors.append(
                    f"{question_id}: answerable question has no references."
                )
                print(
                    f"FAIL | {question_id} | "
                    "Answerable question has no expected references"
                )
                continue

            for reference in references:
                total_references += 1

                article_number = str(
                    reference.get("article_number", "")
                ).strip()

                expected_passage = reference.get("required_passage", "")
                expected_pages = reference.get("pdf_pages", [])

                errors = []

                article = article_map.get(article_number)

                if article is None:
                    errors.append("Article not found in parser output")
                    parser_text = ""
                    parser_pages = []
                else:
                    parser_text = (
                        article.get("source_text")
                        or article.get("text")
                        or ""
                    )
                    parser_pages = article.get("pdf_pages", [])

                if not article_number:
                    errors.append("Missing article number")

                if not expected_passage:
                    errors.append("Missing required passage")

                if not expected_pages:
                    errors.append("Missing expected PDF pages")

                # Confirm expected pages match the parser's article metadata.
                if article is not None:
                    if not set(expected_pages).issubset(set(parser_pages)):
                        errors.append(
                            f"Parser page mismatch: expected {expected_pages}, "
                            f"parser has {parser_pages}"
                        )

                # Check the normalized required passage against parser text.
                normalized_expected = normalize_legal_text(expected_passage)
                normalized_parser = normalize_legal_text(parser_text)

                if (
                    normalized_expected
                    and normalized_expected not in normalized_parser
                ):
                    errors.append("Required passage not found in parser text")

                # Independently check the original PDF pages.
                pdf_page_texts = [
                    get_pdf_page_text(pdf_document, page)
                    for page in expected_pages
                ]

                combined_pdf_text = " ".join(pdf_page_texts)
                normalized_pdf = normalize_legal_text(combined_pdf_text)

                if (
                    normalized_expected
                    and normalized_expected not in normalized_pdf
                ):
                    errors.append("Required passage not found in original PDF")

                if errors:
                    failed_references += 1
                    print(
                        f"FAIL | {question_id} | Article {article_number} | "
                        + "; ".join(errors)
                    )
                else:
                    passed_references += 1
                    print(
                        f"PASS | {question_id} | Article {article_number} | "
                        f"Pages {expected_pages}"
                    )

        print("\n" + "=" * 88)
        print("FINAL AUDIT SUMMARY")
        print("=" * 88)

        print(f"Questions:                  {len(questions)}")
        print(f"Unique IDs:                 {len(unique_ids)}")
        print(f"Answerable:                 {len(answerable)}")
        print(f"Unanswerable:               {len(unanswerable)}")
        print(f"Expected references:        {total_references}")
        print(f"Passed references:          {passed_references}")
        print(f"Failed references:          {failed_references}")
        print(f"Unanswerable checks passed: {unanswerable_passed}")
        print(f"Unanswerable checks failed: {unanswerable_failed}")
        print(f"Structural errors:          {len(structural_errors)}")

        if structural_errors:
            print("\nSTRUCTURAL ERRORS")
            for error in structural_errors:
                print(f"- {error}")

        all_passed = (
            not structural_errors
            and len(questions) == EXPECTED_TOTAL
            and len(unique_ids) == EXPECTED_TOTAL
            and len(answerable) == EXPECTED_ANSWERABLE
            and len(unanswerable) == EXPECTED_UNANSWERABLE
            and passed_references == total_references
            and failed_references == 0
            and unanswerable_passed == EXPECTED_UNANSWERABLE
            and unanswerable_failed == 0
        )

        print("\n" + "=" * 88)

        if all_passed:
            print("RESULT: ALL SOURCE AND STRUCTURAL CHECKS PASSED")
            print(
                "Note: This does not replace human review of expected "
                "legal answers."
            )
        else:
            print("RESULT: AUDIT FAILED - REVIEW THE ERRORS ABOVE")

        print("=" * 88)

        return 0 if all_passed else 1


if __name__ == "__main__":
    try:
        sys.exit(audit())
    except Exception as error:
        print("\nAUDIT COULD NOT COMPLETE")
        print(f"{type(error).__name__}: {error}")
        sys.exit(2)
