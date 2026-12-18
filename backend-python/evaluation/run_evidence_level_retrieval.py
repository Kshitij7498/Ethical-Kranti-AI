from __future__ import annotations

import html
import json
import re
import statistics
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether,
)

from app.services.rag.vector_store import (
    get_vector_collection,
    query_similar_chunks,
)


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_PATH = PROJECT_ROOT / "evaluation" / "benchmark_questions.expanded.json"
REPORT_DIRECTORY = PROJECT_ROOT / "evaluation" / "reports"
REPORT_PATH = REPORT_DIRECTORY / "02_evidence_level_retrieval_v1.pdf"

RETRIEVAL_K = 5
PROJECT_NAME = "Ethical Kranti AI"
BENCHMARK_VERSION = "Golden Benchmark v1.0"
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EXPECTED_DOCUMENT_VERSION = "As on 10th September, 2026"


# ============================================================
# NORMALIZATION
# ============================================================

def remove_editorial_amendment_markers(text: str) -> str:
    """
    Remove Gazette/editorial amendment marker numbers immediately
    before square-bracketed insertions, e.g.:
        1[(1)] -> [(1)]
        1[declared by ...] -> [declared by ...]

    The bracketed legal text and clause numbering are retained.
    """
    if not isinstance(text, str):
        return ""
    return re.sub(r"(?<![A-Za-z0-9])\d+\s*(?=\[)", "", text)


def normalize_tokens(text: str) -> list[str]:
    if not isinstance(text, str):
        return []
    text = remove_editorial_amendment_markers(text).lower()
    return re.findall(r"[a-z0-9]+", text)


def normalize_compact(text: str) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def contains_contiguous_sequence(
    source_tokens: list[str],
    target_tokens: list[str],
) -> bool:
    if not target_tokens or len(target_tokens) > len(source_tokens):
        return False
    n = len(target_tokens)
    return any(
        source_tokens[i:i + n] == target_tokens
        for i in range(len(source_tokens) - n + 1)
    )


def longest_contiguous_coverage(
    gold_tokens: list[str],
    retrieved_tokens: list[str],
) -> float:
    if not gold_tokens or not retrieved_tokens:
        return 0.0
    matcher = SequenceMatcher(
        None, gold_tokens, retrieved_tokens, autojunk=False
    )
    match = matcher.find_longest_match(
        0, len(gold_tokens), 0, len(retrieved_tokens)
    )
    return match.size / len(gold_tokens)


# ============================================================
# BENCHMARK VALIDATION
# ============================================================

def load_benchmark() -> tuple[dict, list[dict]]:
    if not BENCHMARK_PATH.exists():
        raise FileNotFoundError(f"Benchmark not found: {BENCHMARK_PATH}")

    data = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected benchmark top-level JSON object.")

    questions = data.get("questions")
    if not isinstance(questions, list) or len(questions) != 50:
        count = len(questions) if isinstance(questions, list) else "invalid"
        raise ValueError(f"Expected 50 benchmark records, found {count}.")

    ids = [item.get("question_id") for item in questions]
    if (
        any(not isinstance(value, str) or not value.strip() for value in ids)
        or len(ids) != len(set(ids))
    ):
        raise ValueError("Question IDs are missing or duplicated.")

    for question in questions:
        qid = question.get("question_id")
        if not isinstance(question.get("question"), str):
            raise ValueError(f"Invalid question: {qid}")
        if question.get("expected_answerability") not in {
            "answerable", "unanswerable"
        }:
            raise ValueError(f"Unexpected answerability value for {qid}")

        refs = question.get("expected_references", [])
        if not isinstance(refs, list):
            raise ValueError(f"expected_references must be a list for {qid}")

        for ref in refs:
            if not ref.get("article_number"):
                raise ValueError(f"Missing expected article number for {qid}")
            if not isinstance(ref.get("required_passage", ""), str):
                raise ValueError(f"Invalid required_passage for {qid}")
            if not isinstance(ref.get("clauses", []), list):
                raise ValueError(f"Invalid clauses for {qid}")

    answerable = [
        q for q in questions
        if q["expected_answerability"] == "answerable"
    ]
    unanswerable = [
        q for q in questions
        if q["expected_answerability"] == "unanswerable"
    ]
    if len(answerable) != 43 or len(unanswerable) != 7:
        raise ValueError(
            "Benchmark composition differs from frozen Golden "
            "Benchmark v1.0 expectation (43 answerable / 7 unanswerable)."
        )
    return data, questions


# ============================================================
# CORPUS INSPECTION
# ============================================================

def inspect_corpus() -> dict:
    collection = get_vector_collection()
    total_chunks = collection.count()
    sample = collection.get(
        limit=total_chunks,
        include=["metadatas"],
    )

    articles = set()
    versions = set()
    strategies = Counter()

    for metadata in sample.get("metadatas", []):
        if not metadata:
            continue
        article = metadata.get("article_number")
        if article is not None:
            articles.add(str(article))
        version = metadata.get("document_version")
        if version:
            versions.add(str(version))
        strategy = metadata.get("chunking_strategy")
        if strategy:
            strategies[str(strategy)] += 1

    return {
        "collection_name": collection.name,
        "total_chunks": total_chunks,
        "unique_articles": len(articles),
        "article_numbers": sorted(articles),
        "document_versions": sorted(versions),
        "chunking_strategies": dict(strategies),
    }


# ============================================================
# CLAUSE VALIDATION
# ============================================================

def split_expected_clause(
    clause: str,
    expected_article: str,
) -> list[str]:
    """
    Convert identifiers such as 19(1)(a), 51A(b), 35(a)(ii)
    into ordered legal clause components: ['(1)', '(a)'] etc.
    The article number is checked separately against metadata.
    """
    clause = str(clause).strip()
    article = str(expected_article).strip()

    if not clause or not article:
        return []

    if not clause.upper().startswith(article.upper()):
        return []

    suffix = clause[len(article):].strip()
    components = re.findall(r"\(\s*([A-Za-z0-9]+)\s*\)", suffix)

    # Reject malformed identifiers or any unparsed suffix.
    reconstructed = "".join(f"({part})" for part in components)
    compact_suffix = normalize_compact(suffix)
    compact_reconstructed = normalize_compact(reconstructed)

    if not components or compact_suffix != compact_reconstructed:
        return []

    return [f"({part})" for part in components]


def clause_present(
    clause: str,
    retrieved_chunks: list[dict],
    expected_article: str,
) -> bool:
    components = split_expected_clause(clause, expected_article)
    if not components:
        return False

    for chunk in retrieved_chunks:
        metadata = chunk.get("metadata", {}) or {}
        if str(metadata.get("article_number", "")).upper() != str(
            expected_article
        ).upper():
            continue

        structural_path = str(metadata.get("structural_path", ""))
        path_compact = normalize_compact(structural_path)
        full_clause_compact = normalize_compact(
            str(expected_article) + "".join(components)
        )

        # A structural path such as 51A(b) is authoritative metadata
        # for the hierarchy represented by that chunk.
        if path_compact == full_clause_compact:
            return True

        # For ordinary article chunks, clause labels may be in the text.
        # Match each component in order; subclauses need not be adjacent
        # because the parent clause text can occur between labels.
        text = remove_editorial_amendment_markers(
            str(chunk.get("text", ""))
        )
        cursor = 0
        matched_all = True

        for component in components:
            label = component[1:-1]
            pattern = re.compile(
                rf"\(\s*{re.escape(label)}\s*\)",
                re.IGNORECASE,
            )
            match = pattern.search(text, cursor)
            if not match:
                matched_all = False
                break
            cursor = match.end()

        if matched_all:
            return True

    return False


# ============================================================
# EVIDENCE EVALUATION
# ============================================================

def evaluate_reference(
    reference: dict,
    retrieved_chunks: list[dict],
) -> dict:
    expected_article = str(reference["article_number"])
    gold_passage = reference.get("required_passage", "")
    gold_tokens = normalize_tokens(gold_passage)

    article_chunks = [
        chunk for chunk in retrieved_chunks
        if str(
            (chunk.get("metadata", {}) or {}).get("article_number", "")
        ).upper() == expected_article.upper()
    ]

    exact_match = False
    best_partial = 0.0
    best_chunk_id = None

    for chunk in article_chunks:
        retrieved_tokens = normalize_tokens(chunk.get("text", ""))
        partial = longest_contiguous_coverage(gold_tokens, retrieved_tokens)

        if partial > best_partial:
            best_partial = partial
            best_chunk_id = chunk.get("id")

        if contains_contiguous_sequence(retrieved_tokens, gold_tokens):
            exact_match = True

    required_clauses = reference.get("clauses", [])
    matched_clauses = [
        clause for clause in required_clauses
        if clause_present(clause, retrieved_chunks, expected_article)
    ]

    return {
        "article_number": expected_article,
        "article_found": bool(article_chunks),
        "exact_passage_match": exact_match,
        "partial_coverage": best_partial,
        "best_chunk_id": best_chunk_id,
        "required_passage": gold_passage,
        "required_clauses": required_clauses,
        "matched_clauses": matched_clauses,
        "clause_total": len(required_clauses),
        "clause_matched": len(matched_clauses),
    }


def evaluate_question(question: dict) -> dict:
    qid = question["question_id"]
    retrieved = query_similar_chunks(
        query=question["question"],
        n_results=RETRIEVAL_K,
    )
    if not isinstance(retrieved, list):
        raise TypeError(f"Retrieval returned invalid result for {qid}")

    references = question.get("expected_references", [])
    reference_results = [
        evaluate_reference(reference, retrieved)
        for reference in references
    ]

    return {
        "question_id": qid,
        "question": question["question"],
        "answerability": question["expected_answerability"],
        "retrieved_count": len(retrieved),
        "retrieved_chunks": retrieved,
        "references": reference_results,
    }


# ============================================================
# AGGREGATE METRICS
# ============================================================

def calculate_metrics(results: list[dict]) -> dict:
    answerable = [
        item for item in results
        if item["answerability"] == "answerable"
    ]
    unanswerable = [
        item for item in results
        if item["answerability"] == "unanswerable"
    ]
    references = [
        ref for question in answerable
        for ref in question["references"]
    ]

    total_refs = len(references)
    if not total_refs:
        raise ValueError("No answerable gold references were available.")

    article_hits = sum(ref["article_found"] for ref in references)
    exact_hits = sum(ref["exact_passage_match"] for ref in references)
    partials = [ref["partial_coverage"] for ref in references]
    total_clauses = sum(ref["clause_total"] for ref in references)
    matched_clauses = sum(ref["clause_matched"] for ref in references)

    nonempty_unanswerable = sum(
        item["retrieved_count"] > 0 for item in unanswerable
    )
    retrieved_total = sum(item["retrieved_count"] for item in results)

    return {
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "gold_references": total_refs,
        "article_coverage": article_hits / total_refs,
        "exact_passage_recall": exact_hits / total_refs,
        "mean_partial_coverage": statistics.mean(partials),
        "clause_total": total_clauses,
        "clause_matched": matched_clauses,
        "clause_coverage": (
            matched_clauses / total_clauses if total_clauses else None
        ),
        "unanswerable_nonempty_count": nonempty_unanswerable,
        "unanswerable_nonempty_rate": (
            nonempty_unanswerable / len(unanswerable)
            if unanswerable else None
        ),
        "retrieved_chunk_total": retrieved_total,
    }


# ============================================================
# PDF HELPERS
# ============================================================

def safe_paragraph(value) -> str:
    return html.escape(str(value), quote=True).replace("\n", "<br/>")


def percentage(value) -> str:
    return "N/A" if value is None else f"{value * 100:.2f}%"


def make_table(rows, widths=None, header=True):
    table = Table(
        rows,
        colWidths=widths,
        repeatRows=1 if header else 0,
        hAlign="LEFT",
    )
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C8CDD4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if header:
        commands.extend([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EDF3")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ])
    table.setStyle(TableStyle(commands))
    return table


def build_pdf(
    benchmark: dict,
    corpus: dict,
    results: list[dict],
    metrics: dict,
):
    REPORT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle", parent=styles["Title"],
        fontSize=19, leading=24, alignment=TA_CENTER, spaceAfter=12,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading", parent=styles["Heading2"],
        fontSize=13, leading=17, spaceBefore=12, spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="SmallBody", parent=styles["BodyText"],
        fontSize=8, leading=11,
    ))
    styles.add(ParagraphStyle(
        name="TinyBody", parent=styles["BodyText"],
        fontSize=7, leading=9,
    ))

    document = SimpleDocTemplate(
        str(REPORT_PATH), pagesize=A4,
        rightMargin=17 * mm, leftMargin=17 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title="Evidence-Level Retrieval Evaluation",
        author=PROJECT_NAME,
    )
    story = []

    # Cover and standard report information
    story.extend([
        Spacer(1, 20 * mm),
        Paragraph(safe_paragraph(PROJECT_NAME), styles["ReportTitle"]),
        Paragraph("Evaluation Report 02", styles["Heading2"]),
        Paragraph("Evidence-Level Retrieval Evaluation", styles["Heading1"]),
        Spacer(1, 8 * mm),
    ])

    cover_rows = [
        ["Report field", "Value"],
        ["Report version", "02 / v1.0"],
        ["Evaluation date", datetime.now().strftime("%d %B %Y")],
        ["Benchmark", BENCHMARK_VERSION],
        ["Benchmark questions", str(len(results))],
        ["Jurisdiction", str(benchmark.get("jurisdiction", "India"))],
        ["Corpus collection", corpus["collection_name"]],
        ["Indexed chunks", str(corpus["total_chunks"])],
        ["Unique indexed articles", str(corpus["unique_articles"])],
        ["Embedding model", EMBEDDING_MODEL],
        ["Source document version", EXPECTED_DOCUMENT_VERSION],
        ["Retrieval depth", f"Top {RETRIEVAL_K}"],
        ["Evaluation mode", "Read-only; production retrieval"],
    ]
    story.append(make_table(cover_rows, widths=[55 * mm, 110 * mm]))
    story.extend([
        Spacer(1, 8 * mm),
        Paragraph(
            "<b>Evaluation objective:</b> Determine whether production "
            "retrieval returns the actual constitutional passages and "
            "clauses required by the frozen benchmark, rather than merely "
            "retrieving the correct article.",
            styles["BodyText"],
        ),
        Spacer(1, 5 * mm),
        Paragraph(
            "<b>Scope limitation:</b> This report measures retrieval "
            "evidence only. It does not measure generated-answer "
            "faithfulness, legal correctness, citation formatting, "
            "or hallucination rates.",
            styles["BodyText"],
        ),
        PageBreak(),
    ])

    # Dataset and corpus
    story.append(Paragraph("1. Dataset and Corpus", styles["SectionHeading"]))
    story.append(Paragraph(
        f"Benchmark name: {safe_paragraph(benchmark.get('benchmark_name'))}<br/>"
        f"Benchmark version: {safe_paragraph(benchmark.get('benchmark_version'))}<br/>"
        f"Dataset status: {safe_paragraph(benchmark.get('dataset_status'))}<br/>"
        f"Jurisdiction: {safe_paragraph(benchmark.get('jurisdiction'))}<br/>"
        f"Answerable questions: {metrics['answerable_questions']}<br/>"
        f"Unanswerable questions: {metrics['unanswerable_questions']}<br/>"
        f"Gold article references: {metrics['gold_references']}<br/>"
        f"Indexed corpus chunks: {corpus['total_chunks']}<br/>"
        f"Unique indexed articles: {corpus['unique_articles']}<br/>"
        f"Document versions observed: "
        f"{safe_paragraph(', '.join(corpus['document_versions']))}",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "Observed chunking strategies", styles["Heading3"]
    ))
    strategy_rows = [["Strategy", "Chunk count"]]
    strategy_rows.extend(
        [strategy, str(count)]
        for strategy, count in corpus["chunking_strategies"].items()
    )
    story.append(make_table(strategy_rows))
    story.append(Paragraph(
        "<b>Chunk construction:</b> The inspected chunker uses "
        "legal-hierarchy-aware segmentation for Articles 31A and 51A. "
        "Other articles use clause-boundary splitting followed by "
        "legal-unit packing. Metadata includes article number, structural "
        "path, context prefix, chunk ID, index, count, chunk size, and "
        "PDF page metadata.",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "<b>Overlap limitation:</b> The chunking API accepts an overlap "
        "parameter, but the inspected pack_legal_units() implementation "
        "does not apply it. The indexed corpus is therefore not described "
        "as overlapping chunks.",
        styles["BodyText"],
    ))

    # Methodology
    story.append(Paragraph(
        "2. Evaluation Methodology", styles["SectionHeading"]
    ))
    methodology = [
        ["Metric", "Definition"],
        [
            "Article coverage@5",
            "Expected article references found among the top-five "
            "retrieved chunks, divided by total gold article references.",
        ],
        [
            "Exact passage recall@5",
            "Gold required passages found as complete contiguous "
            "normalized token sequences in a returned chunk from the "
            "expected article. Editorial amendment marker numbers are "
            "removed before comparison; legal text is retained.",
        ],
        [
            "Mean partial passage coverage",
            "Longest common contiguous token sequence divided by the "
            "number of tokens in the gold passage, averaged over references.",
        ],
        [
            "Clause coverage",
            "Required clause hierarchy found in the returned chunk text "
            "or exact structural_path for the expected article, divided "
            "by all required clauses.",
        ],
        [
            "Unanswerable non-empty rate",
            "Unanswerable questions with at least one retrieved chunk, "
            "divided by the number of unanswerable questions.",
        ],
    ]
    story.append(make_table(methodology, widths=[43 * mm, 122 * mm]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        "<b>Normalization:</b> Comparison ignores case, whitespace, and "
        "punctuation while preserving token order. Editorial amendment "
        "numbers immediately preceding square-bracketed insertions "
        "(for example, 1[(1)]) are excluded; the inserted legal text and "
        "clause number remain. Partial coverage uses the longest common "
        "contiguous token sequence, not unordered token overlap.",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "<b>Clause matching:</b> The article number is checked against "
        "chunk metadata separately. The clause suffix is then checked as "
        "an ordered hierarchy (for example, 19(1)(a) means Article 19, "
        "then (1), then (a)). This avoids incorrectly searching for the "
        "entire compact string 191a inside ordinary legal prose.",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "<b>Important retrieval behavior:</b> Production retrieval "
        "deduplicates results by article. The evaluation uses only actual "
        "returned chunks; another chunk from the same article is not "
        "counted unless production retrieval returned it.",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "<b>Page metadata limitation:</b> Article-level PDF page metadata "
        "can span several pages even when an individual chunk contains "
        "only part of that article. Page overlap alone is not proof of "
        "passage retrieval.",
        styles["BodyText"],
    ))

    # Aggregate results
    story.append(Paragraph(
        "3. Aggregate Results", styles["SectionHeading"]
    ))
    metric_rows = [
        ["Metric", "Result"],
        ["Article coverage@5", percentage(metrics["article_coverage"])],
        ["Exact passage recall@5", percentage(metrics["exact_passage_recall"])],
        ["Mean partial passage coverage", percentage(metrics["mean_partial_coverage"])],
        ["Clause coverage", percentage(metrics["clause_coverage"])],
        [
            "Unanswerable non-empty retrieval",
            f"{metrics['unanswerable_nonempty_count']} / "
            f"{metrics['unanswerable_questions']} "
            f"({percentage(metrics['unanswerable_nonempty_rate'])})",
        ],
    ]
    story.append(make_table(metric_rows, widths=[95 * mm, 70 * mm]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        f"Total retrieved chunks across all questions: "
        f"{metrics['retrieved_chunk_total']}. This is a volume count, "
        "not a precision score.",
        styles["BodyText"],
    ))

    # Question-level results
    story.append(PageBreak())
    story.append(Paragraph(
        "4. Question-Level Evidence Results", styles["SectionHeading"]
    ))
    for result in results:
        if result["answerability"] == "unanswerable":
            story.append(KeepTogether([
                Paragraph(
                    f"<b>{safe_paragraph(result['question_id'])}</b> "
                    f"— Unanswerable",
                    styles["Heading3"],
                ),
                Paragraph(
                    safe_paragraph(result["question"]), styles["SmallBody"]
                ),
                Paragraph(
                    f"Retrieved chunks: {result['retrieved_count']}. "
                    "This indicates context availability only; it does not "
                    "establish whether a generated answer would be "
                    "correctly refused.",
                    styles["SmallBody"],
                ),
                Spacer(1, 3 * mm),
            ]))
            continue

        story.append(Paragraph(
            f"<b>{safe_paragraph(result['question_id'])}</b>",
            styles["Heading3"],
        ))
        story.append(Paragraph(
            safe_paragraph(result["question"]), styles["SmallBody"]
        ))
        story.append(Paragraph(
            f"Retrieved chunks: {result['retrieved_count']}",
            styles["SmallBody"],
        ))

        detail_rows = [[
            "Article", "Article found", "Exact passage",
            "Partial coverage", "Clauses",
        ]]
        for ref in result["references"]:
            clause_display = (
                f"{ref['clause_matched']}/{ref['clause_total']}"
                if ref["clause_total"] else "N/A"
            )
            detail_rows.append([
                ref["article_number"],
                "Yes" if ref["article_found"] else "No",
                "Yes" if ref["exact_passage_match"] else "No",
                percentage(ref["partial_coverage"]),
                clause_display,
            ])
        story.append(make_table(
            detail_rows,
            widths=[22 * mm, 30 * mm, 30 * mm, 38 * mm, 25 * mm],
        ))

        for ref in result["references"]:
            if ref["required_passage"]:
                story.append(Paragraph(
                    "<b>Required passage:</b> "
                    + safe_paragraph(ref["required_passage"]),
                    styles["TinyBody"],
                ))
            if ref["best_chunk_id"]:
                story.append(Paragraph(
                    "<b>Best matching chunk:</b> "
                    + safe_paragraph(ref["best_chunk_id"]),
                    styles["TinyBody"],
                ))
            if ref["required_clauses"]:
                story.append(Paragraph(
                    "<b>Required clauses:</b> "
                    + safe_paragraph(", ".join(ref["required_clauses"]))
                    + " | <b>Matched:</b> "
                    + safe_paragraph(", ".join(ref["matched_clauses"])),
                    styles["TinyBody"],
                ))
        story.append(Spacer(1, 5 * mm))

    # Interpretation and limitations
    story.append(PageBreak())
    story.append(Paragraph("5. Interpretation", styles["SectionHeading"]))
    interpretation = [
        "Article coverage and exact passage recall are different "
        "measurements. Retrieving the right article does not establish "
        "that the required legal provision was retrieved.",
        "Partial passage coverage is diagnostic; it does not establish "
        "legal equivalence or completeness.",
        "Clause coverage checks whether required clause hierarchy is "
        "present in returned evidence. It does not independently validate "
        "the legal meaning of the clause.",
        "An unanswerable question receiving non-empty retrieval is not, "
        "by itself, evidence of hallucination. Answer generation and "
        "abstention require separate evaluation.",
        "The evaluation uses production retrieval without changing its "
        "ranking, filtering, or deduplication behavior.",
    ]
    for item in interpretation:
        story.append(Paragraph("• " + safe_paragraph(item), styles["BodyText"]))
        story.append(Spacer(1, 2 * mm))

    story.append(Paragraph("6. Limitations", styles["SectionHeading"]))
    limitations = [
        "This is an article-deduplicated top-five retrieval evaluation.",
        "Only the frozen 50-question benchmark is evaluated.",
        "Passage matching is normalized textual matching, not human "
        "legal-equivalence assessment.",
        "A required passage split across multiple chunks may not be fully "
        "recognized because production retrieval returns deduplicated "
        "article results.",
        "Clause presence is not a substitute for human verification.",
        "No generated answers, citations, or abstention decisions are "
        "evaluated in this report.",
        "The current corpus contains selected Constitution material; "
        "results must not be generalized to unindexed Acts or judgments.",
    ]
    for item in limitations:
        story.append(Paragraph("• " + safe_paragraph(item), styles["BodyText"]))
        story.append(Spacer(1, 2 * mm))

    story.append(Paragraph("7. Reproducibility", styles["SectionHeading"]))
    story.append(Paragraph(
        "Benchmark: evaluation/benchmark_questions.expanded.json<br/>"
        "Runner: evaluation/run_evidence_level_retrieval.py<br/>"
        "Production retrieval: app.services.rag.vector_store."
        "query_similar_chunks<br/>"
        "Retrieval depth: 5<br/>"
        "Embedding model: intfloat/multilingual-e5-small<br/>"
        "Corpus collection: indian_constitution<br/>"
        "Report: evaluation/reports/02_evidence_level_retrieval_v1.pdf",
        styles["SmallBody"],
    ))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        "<b>Evaluation conclusion:</b> Results describe retrieval "
        "evidence performance on Golden Benchmark v1.0 only. They must "
        "not be presented as overall AI accuracy, legal answer accuracy, "
        "or hallucination rate.",
        styles["BodyText"],
    ))

    document.build(story)


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 72)
    print("ETHICAL KRANTI AI")
    print("EVIDENCE-LEVEL RETRIEVAL EVALUATION")
    print("=" * 72)

    print("\n[1/5] Loading frozen benchmark...")
    benchmark, questions = load_benchmark()
    print("Benchmark:", benchmark.get("benchmark_name"))
    print("Version:", benchmark.get("benchmark_version"))
    print("Questions:", len(questions))

    print("\n[2/5] Inspecting live ChromaDB corpus...")
    corpus = inspect_corpus()
    print("Collection:", corpus["collection_name"])
    print("Chunks:", corpus["total_chunks"])
    print("Unique articles:", corpus["unique_articles"])
    print("Document versions:", corpus["document_versions"])

    if corpus["collection_name"] != "indian_constitution":
        raise RuntimeError(
            "Unexpected Chroma collection. Stop and investigate."
        )
    if corpus["total_chunks"] != 75:
        raise RuntimeError(
            "Corpus chunk count differs from verified 75-chunk snapshot. "
            "Stop and investigate before comparing results."
        )
    if EXPECTED_DOCUMENT_VERSION not in corpus["document_versions"]:
        raise RuntimeError(
            "Expected corpus document version was not found. "
            "Stop and investigate."
        )

    print("\n[3/5] Running production retrieval...")
    results = []
    for index, question in enumerate(questions, start=1):
        result = evaluate_question(question)
        results.append(result)
        exact = sum(
            ref["exact_passage_match"] for ref in result["references"]
        )
        total = len(result["references"])
        clause_hits = sum(
            ref["clause_matched"] for ref in result["references"]
        )
        clause_total = sum(
            ref["clause_total"] for ref in result["references"]
        )
        print(
            f"[{index:02d}/{len(questions)}] {result['question_id']} | "
            f"{result['answerability']} | chunks={result['retrieved_count']} "
            f"| exact={exact}/{total} | clauses={clause_hits}/{clause_total}"
        )

    print("\n[4/5] Calculating evidence metrics...")
    metrics = calculate_metrics(results)
    for key, value in metrics.items():
        if isinstance(value, float):
            print(f"{key}: {value:.4f}")
        else:
            print(f"{key}: {value}")

    print("\n[5/5] Generating evaluation PDF...")
    build_pdf(benchmark, corpus, results, metrics)

    if not REPORT_PATH.exists() or REPORT_PATH.stat().st_size < 1000:
        raise RuntimeError(
            "PDF generation failed or output file is unexpectedly small."
        )

    print("\n" + "=" * 72)
    print("EVALUATION COMPLETED")
    print("=" * 72)
    print("Report:", REPORT_PATH)
    print("PDF size:", REPORT_PATH.stat().st_size, "bytes")
    print("Questions evaluated:", len(results))
    print("No benchmark or production source files modified.")


if __name__ == "__main__":
    main()
