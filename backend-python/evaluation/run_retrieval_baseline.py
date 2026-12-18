
import json
import re
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    KeepTogether,
)

from app.services.rag.vector_store import (
    get_vector_collection,
    query_similar_chunks,
)


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
BENCHMARK_PATH = BASE_DIR / "evaluation" / "benchmark_questions.expanded.json"
REPORT_DIR = BASE_DIR / "evaluation" / "reports"
REPORT_PATH = REPORT_DIR / "01_retrieval_baseline_v1.pdf"

N_RESULTS = 5
K_VALUES = (1, 3, 5)

REPORT_TITLE = "Ethical Kranti AI — Retrieval Baseline v1.0"
REPORT_DATE = datetime.now().astimezone().strftime("%d %B %Y, %H:%M %Z")


# ============================================================
# NORMALIZATION AND METRICS
# ============================================================

def normalize_article(value):
    """Normalize article identifiers such as 21A and Article 21A."""
    if value is None:
        return None

    text = str(value).strip().upper()
    match = re.search(r"(\d{1,3}[A-Z]?)\s*$", text)

    return match.group(1) if match else text


def has_explicit_article_reference(question):
    """Identify questions likely to use the production explicit-reference branch."""
    pattern = re.compile(
        r"\b(?:articles?|arts?\.?)\s+"
        r"((?:\d{1,3}[A-Z]?\s*(?:,|and|&)?\s*)+)",
        re.IGNORECASE,
    )
    return bool(pattern.search(question))


def get_expected_articles(record):
    return {
        normalize_article(ref.get("article_number"))
        for ref in record.get("expected_references", [])
        if ref.get("article_number") is not None
    }


def get_ranked_articles(results):
    """
    Keep the first occurrence of each article.
    Results without article metadata are retained as unique chunk entries.
    """
    ranked = []
    seen = set()

    for result in results:
        metadata = result.get("metadata") or {}
        article = normalize_article(metadata.get("article_number"))

        key = article if article is not None else f"chunk:{result.get('id')}"

        if key in seen:
            continue

        seen.add(key)
        ranked.append(article if article is not None else key)

    return ranked


def calculate_question_metrics(expected, ranked):
    metrics = {}

    first_relevant_rank = next(
        (
            index
            for index, article in enumerate(ranked, start=1)
            if article in expected
        ),
        None,
    )

    metrics["mrr"] = (
        1.0 / first_relevant_rank
        if first_relevant_rank is not None
        else 0.0
    )

    for k in K_VALUES:
        top_k = ranked[:k]
        relevant = set(top_k).intersection(expected)

        metrics[f"recall@{k}"] = (
            len(relevant) / len(expected)
            if expected
            else 0.0
        )

        # Fixed denominator k: missing result slots count as non-relevant.
        metrics[f"precision@{k}"] = len(relevant) / k

    return metrics


def macro_average(rows, metric_name):
    if not rows:
        return 0.0

    return statistics.mean(
        row["metrics"][metric_name]
        for row in rows
    )


def summarize_metrics(rows):
    summary = {}

    for k in K_VALUES:
        summary[f"recall@{k}"] = macro_average(rows, f"recall@{k}")
        summary[f"precision@{k}"] = macro_average(rows, f"precision@{k}")

    summary["mrr"] = macro_average(rows, "mrr")

    return summary


# ============================================================
# PDF FORMATTING
# ============================================================

def make_pdf(report_data):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        fontSize=19,
        leading=24,
        alignment=TA_CENTER,
        spaceAfter=8,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        spaceBefore=12,
        spaceAfter=7,
    ))

    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["BodyText"],
        fontSize=8,
        leading=11,
    ))

    styles.add(ParagraphStyle(
        name="TinyText",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
    ))

    styles.add(ParagraphStyle(
        name="TableHeader",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
        textColor=colors.white,
        alignment=TA_LEFT,
    ))

    styles.add(ParagraphStyle(
        name="MetricValue",
        parent=styles["BodyText"],
        fontSize=9,
        leading=12,
        alignment=TA_CENTER,
    ))

    doc = SimpleDocTemplate(
        str(REPORT_PATH),
        pagesize=landscape(A4),
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=REPORT_TITLE,
        author="Ethical Kranti AI Evaluation",
    )

    story = []

    def p(text, style="SmallText"):
        return Paragraph(str(text), styles[style])

    def make_table(data, widths=None, header=True):
        table = Table(
            data,
            colWidths=widths,
            repeatRows=1 if header else 0,
            hAlign="LEFT",
        )

        commands = [
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D1D9")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]

        if header:
            commands.extend([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263746")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ])

        table.setStyle(TableStyle(commands))
        return table

    # --------------------------------------------------------
    # COVER AND EXECUTIVE SUMMARY
    # --------------------------------------------------------

    story.append(Spacer(1, 12 * mm))
    story.append(p(REPORT_TITLE, "ReportTitle"))
    story.append(p(
        f"Evaluation date: {escape(REPORT_DATE)}",
        "SmallText",
    ))
    story.append(Spacer(1, 5 * mm))

    story.append(p("1. Evaluation objective", "SectionHeading"))
    story.append(p(
        "Measure the article-level retrieval performance of the existing "
        "Ethical Kranti AI production retriever against Golden Benchmark v1.0. "
        "This is a retrieval-only baseline. It does not measure generated "
        "answer correctness, legal reasoning, citation correctness, or "
        "answer faithfulness."
    ))

    story.append(p("2. Evaluation configuration", "SectionHeading"))

    config_rows = [
        [p("Configuration", "TableHeader"), p("Value", "TableHeader")],
        [p("Benchmark", "SmallText"), p("benchmark_questions.expanded.json", "SmallText")],
        [p("Benchmark version", "SmallText"), p("Golden Benchmark v1.0 (frozen)", "SmallText")],
        [p("Production function", "SmallText"), p("query_similar_chunks(query, n_results=5)", "SmallText")],
        [p("Vector database", "SmallText"), p("ChromaDB — indian_constitution", "SmallText")],
        [p("Embedding model", "SmallText"), p("intfloat/multilingual-e5-small", "SmallText")],
        [p("Indexed chunks", "SmallText"), p(str(report_data["indexed_chunks"]), "SmallText")],
        [p("Unique indexed articles", "SmallText"), p(str(report_data["indexed_articles"]), "SmallText")],
        [p("Answerable questions", "SmallText"), p(str(len(report_data["answerable"])), "SmallText")],
        [p("Unanswerable questions", "SmallText"), p(str(len(report_data["unanswerable"])), "SmallText")],
        [p("Retrieval depth", "SmallText"), p(str(N_RESULTS), "SmallText")],
    ]

    story.append(make_table(config_rows, [65 * mm, 190 * mm]))
    story.append(Spacer(1, 4 * mm))

    story.append(p("3. Evaluation tracks", "SectionHeading"))
    story.append(p(
        "<b>Track A — 43 answerable questions:</b> article-level ranking "
        "using Recall@1, Recall@3, Recall@5, Precision@1, Precision@3, "
        "Precision@5, and Mean Reciprocal Rank (MRR)."
    ))
    story.append(p(
        "<b>Track B — 7 unanswerable questions:</b> report whether retrieval "
        "returns any chunks, how many distinct articles appear, and which "
        "articles are returned. These are corpus-boundary diagnostics, "
        "not answer-refusal or false-answer measurements."
    ))

    story.append(p("4. Metric definitions", "SectionHeading"))
    story.append(p(
        "<b>Recall@K:</b> number of distinct expected articles found in the "
        "top K results divided by the number of expected articles."
    ))
    story.append(p(
        "<b>Precision@K:</b> number of distinct expected articles found in "
        "the top K divided by K. If fewer than K results are returned, "
        "unfilled positions count as non-relevant."
    ))
    story.append(p(
        "<b>MRR:</b> reciprocal rank of the first retrieved expected article. "
        "If no expected article is retrieved, the score is zero."
    ))
    story.append(p(
        "All aggregate metrics are macro-averages across questions. "
        "Retrieved results are deduplicated by article before scoring."
    ))

    story.append(PageBreak())

    # --------------------------------------------------------
    # TRACK A
    # --------------------------------------------------------

    story.append(p("5. Track A — Answerable retrieval results", "SectionHeading"))

    metrics = report_data["answerable_summary"]

    metric_rows = [
        [p("Metric", "TableHeader"), p("Result", "TableHeader")],
    ]

    for k in K_VALUES:
        metric_rows.append([
            p(f"Recall@{k}", "SmallText"),
            p(f"{metrics[f'recall@{k}']:.4f} ({metrics[f'recall@{k}'] * 100:.2f}%)", "MetricValue"),
        ])

    for k in K_VALUES:
        metric_rows.append([
            p(f"Precision@{k}", "SmallText"),
            p(f"{metrics[f'precision@{k}']:.4f} ({metrics[f'precision@{k}'] * 100:.2f}%)", "MetricValue"),
        ])

    metric_rows.append([
        p("MRR", "SmallText"),
        p(f"{metrics['mrr']:.4f}", "MetricValue"),
    ])

    story.append(make_table(metric_rows, [65 * mm, 65 * mm]))
    story.append(Spacer(1, 4 * mm))

    story.append(p("5.1 Question-level ranking results", "SectionHeading"))

    rows = [[
        p("ID", "TableHeader"),
        p("Expected articles", "TableHeader"),
        p("Retrieved articles (top 5)", "TableHeader"),
        p("R@1", "TableHeader"),
        p("R@3", "TableHeader"),
        p("R@5", "TableHeader"),
        p("MRR", "TableHeader"),
    ]]

    for row in report_data["answerable"]:
        rows.append([
            p(escape(row["question_id"]), "TinyText"),
            p(escape(", ".join(sorted(row["expected"], key=article_sort_key))), "TinyText"),
            p(escape(", ".join(row["ranked"][:5])), "TinyText"),
            p(f"{row['metrics']['recall@1']:.2f}", "TinyText"),
            p(f"{row['metrics']['recall@3']:.2f}", "TinyText"),
            p(f"{row['metrics']['recall@5']:.2f}", "TinyText"),
            p(f"{row['metrics']['mrr']:.2f}", "TinyText"),
        ])

    story.append(make_table(
        rows,
        [22 * mm, 38 * mm, 95 * mm, 20 * mm, 20 * mm, 20 * mm, 20 * mm],
    ))

    story.append(Spacer(1, 5 * mm))
    story.append(p("5.2 Explicit article-reference diagnostic", "SectionHeading"))
    story.append(p(
        "The production retriever has a dedicated explicit-article lookup "
        "branch. The following subgroup comparison identifies questions "
        "whose wording contains an explicit Article/Articles reference. "
        "It is a diagnostic split, not a separate benchmark."
    ))

    subgroup_rows = [[
        p("Question subgroup", "TableHeader"),
        p("Count", "TableHeader"),
        p("Recall@5", "TableHeader"),
        p("Precision@5", "TableHeader"),
        p("MRR", "TableHeader"),
    ]]

    for name, subset in report_data["subgroups"].items():
        summary = summarize_metrics(subset)
        subgroup_rows.append([
            p(name, "SmallText"),
            p(str(len(subset)), "MetricValue"),
            p(f"{summary['recall@5']:.4f}", "MetricValue"),
            p(f"{summary['precision@5']:.4f}", "MetricValue"),
            p(f"{summary['mrr']:.4f}", "MetricValue"),
        ])

    story.append(make_table(
        subgroup_rows,
        [75 * mm, 30 * mm, 35 * mm, 35 * mm, 35 * mm],
    ))

    story.append(PageBreak())

    # --------------------------------------------------------
    # TRACK B
    # --------------------------------------------------------

    story.append(p("6. Track B — Unanswerable corpus-boundary results", "SectionHeading"))
    story.append(p(
        "These seven questions require information outside the selected "
        "indexed Constitution corpus, such as judgment text or case-specific "
        "holdings. The retrieval function can still return semantically "
        "similar Constitution chunks. A non-empty result is therefore not "
        "proof that the requested evidence exists."
    ))

    unanswerable = report_data["unanswerable"]
    nonempty = sum(1 for row in unanswerable if row["result_count"] > 0)

    summary_rows = [
        [p("Diagnostic", "TableHeader"), p("Result", "TableHeader")],
        [p("Unanswerable questions", "SmallText"), p(str(len(unanswerable)), "SmallText")],
        [p("Questions with non-empty retrieval", "SmallText"), p(str(nonempty), "SmallText")],
        [p("Non-empty retrieval rate", "SmallText"), p(f"{nonempty / len(unanswerable):.2%}", "SmallText")],
        [p("Questions returning no chunks", "SmallText"), p(str(len(unanswerable) - nonempty), "SmallText")],
    ]

    story.append(make_table(summary_rows, [85 * mm, 65 * mm]))
    story.append(Spacer(1, 5 * mm))

    story.append(p("6.1 Per-question diagnostics", "SectionHeading"))

    unanswerable_rows = [[
        p("ID", "TableHeader"),
        p("Question", "TableHeader"),
        p("Chunks returned", "TableHeader"),
        p("Distinct retrieved articles", "TableHeader"),
    ]]

    for row in unanswerable:
        unanswerable_rows.append([
            p(escape(row["question_id"]), "TinyText"),
            p(escape(row["question"]), "TinyText"),
            p(str(row["result_count"]), "TinyText"),
            p(escape(", ".join(row["ranked"])), "TinyText"),
        ])

    story.append(make_table(
        unanswerable_rows,
        [22 * mm, 115 * mm, 32 * mm, 70 * mm],
    ))

    story.append(Spacer(1, 5 * mm))
    story.append(p("7. Interpretation and limitations", "SectionHeading"))

    limitations = [
        "The answerable-track scores measure article-level retrieval only. "
        "They do not establish exact clause-level or required-passage retrieval.",

        "The expected relevance labels come from the frozen, source-reviewed "
        "benchmark. This evaluation does not use generated answers as ground truth.",

        "Explicit article-reference questions may use direct metadata lookup. "
        "Overall ranking scores must not be interpreted as pure embedding-model performance.",

        "Similarity values are not calibrated probabilities and are not treated "
        "as confidence or accuracy scores.",

        "The unanswerable track measures retrieval availability only. It does "
        "not test whether the language model abstains, refuses, or invents an answer.",

        "Citation correctness and answer faithfulness are separate evaluation "
        "tracks and are not measured in this report.",

        "Results represent the corpus and production retrieval implementation "
        "at the time of this run. Any corpus or retrieval change requires a new baseline."
    ]

    for item in limitations:
        story.append(p("• " + escape(item)))

    story.append(p("8. Evaluation conclusion", "SectionHeading"))
    story.append(p(
        "This report establishes the first measured retrieval baseline for "
        "Golden Benchmark v1.0. It should be retained unchanged as the "
        "pre-optimization reference. Future retrieval changes should be "
        "evaluated against the same frozen benchmark and comparable corpus."
    ))

    story.append(Spacer(1, 5 * mm))
    story.append(p(
        "Report generated locally by the Ethical Kranti AI evaluation runner. "
        "No production source files, benchmark records, or ChromaDB records "
        "were modified by this evaluation.",
        "TinyText",
    ))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#58636E"))
        canvas.drawString(14 * mm, 9 * mm, "Ethical Kranti AI | Retrieval Baseline v1.0")
        canvas.drawRightString(
            landscape(A4)[0] - 14 * mm,
            9 * mm,
            f"Page {document.page}",
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def article_sort_key(value):
    match = re.fullmatch(r"(\d+)([A-Z]*)", str(value))
    if match:
        return (0, int(match.group(1)), match.group(2))
    return (1, str(value))


# ============================================================
# MAIN EVALUATION
# ============================================================

def main():
    if not BENCHMARK_PATH.exists():
        raise FileNotFoundError(f"Benchmark not found: {BENCHMARK_PATH}")

    data = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8-sig"))
    records = data if isinstance(data, list) else data["questions"]

    answerable_records = [
        record for record in records
        if record["expected_answerability"] == "answerable"
    ]

    unanswerable_records = [
        record for record in records
        if record["expected_answerability"] == "unanswerable"
    ]

    if len(answerable_records) != 43 or len(unanswerable_records) != 7:
        raise ValueError(
            "Benchmark track counts do not match the frozen baseline: "
            f"answerable={len(answerable_records)}, "
            f"unanswerable={len(unanswerable_records)}"
        )

    print("=" * 72)
    print("ETHICAL KRANTI AI — RETRIEVAL BASELINE v1.0")
    print("=" * 72)

    collection = get_vector_collection()
    indexed_chunks = collection.count()
    stored = collection.get(include=["metadatas"])

    indexed_articles = {
        normalize_article(metadata.get("article_number"))
        for metadata in stored.get("metadatas", [])
        if metadata and metadata.get("article_number") is not None
    }

    print("Indexed chunks:", indexed_chunks)
    print("Unique indexed articles:", len(indexed_articles))
    print("Answerable questions:", len(answerable_records))
    print("Unanswerable questions:", len(unanswerable_records))
    print("\nRunning production retrieval. No LLM calls are made.")

    answerable_results = []
    unanswerable_results = []

    # --------------------------------------------------------
    # TRACK A — ANSWERABLE
    # --------------------------------------------------------

    for index, record in enumerate(answerable_records, start=1):
        question_id = record["question_id"]
        question = record["question"]
        expected = get_expected_articles(record)

        if not expected:
            raise ValueError(
                f"{question_id} has no expected article references."
            )

        # Call the unchanged production retriever.
        results = query_similar_chunks(question, n_results=N_RESULTS)
        ranked = get_ranked_articles(results)

        metrics = calculate_question_metrics(expected, ranked)

        row = {
            "question_id": question_id,
            "question": question,
            "expected": expected,
            "ranked": ranked,
            "result_count": len(results),
            "metrics": metrics,
            "explicit_article_reference": has_explicit_article_reference(question),
        }

        answerable_results.append(row)

        print(
            f"[{index:02d}/43] {question_id} | "
            f"Recall@5={metrics['recall@5']:.2f} | "
            f"MRR={metrics['mrr']:.2f}"
        )

    # --------------------------------------------------------
    # TRACK B — UNANSWERABLE
    # --------------------------------------------------------

    print("\nEvaluating the seven unanswerable questions separately.")

    for index, record in enumerate(unanswerable_records, start=1):
        question_id = record["question_id"]
        question = record["question"]

        # Call the same unchanged production retriever.
        results = query_similar_chunks(question, n_results=N_RESULTS)
        ranked = get_ranked_articles(results)

        row = {
            "question_id": question_id,
            "question": question,
            "result_count": len(results),
            "ranked": ranked,
        }

        unanswerable_results.append(row)

        print(
            f"[{index:02d}/07] {question_id} | "
            f"Chunks={len(results)} | "
            f"Articles={', '.join(ranked) if ranked else 'None'}"
        )

    # --------------------------------------------------------
    # AGGREGATION
    # --------------------------------------------------------

    answerable_summary = summarize_metrics(answerable_results)

    subgroups = {
        "Explicit article reference": [
            row for row in answerable_results
            if row["explicit_article_reference"]
        ],
        "No explicit article reference": [
            row for row in answerable_results
            if not row["explicit_article_reference"]
        ],
    }

    report_data = {
        "indexed_chunks": indexed_chunks,
        "indexed_articles": len(indexed_articles),
        "answerable": answerable_results,
        "unanswerable": unanswerable_results,
        "answerable_summary": answerable_summary,
        "subgroups": subgroups,
    }

    # --------------------------------------------------------
    # TERMINAL REPORT
    # --------------------------------------------------------

    print("\n" + "=" * 72)
    print("TRACK A — ANSWERABLE RETRIEVAL METRICS")
    print("=" * 72)

    for k in K_VALUES:
        print(
            f"Recall@{k}:    {answerable_summary[f'recall@{k}']:.4f} "
            f"({answerable_summary[f'recall@{k}'] * 100:.2f}%)"
        )
        print(
            f"Precision@{k}: {answerable_summary[f'precision@{k}']:.4f} "
            f"({answerable_summary[f'precision@{k}'] * 100:.2f}%)"
        )

    print(f"MRR:          {answerable_summary['mrr']:.4f}")

    print("\nExplicit-reference subgroup:")
    for name, subset in subgroups.items():
        summary = summarize_metrics(subset)
        print(f"{name}: {len(subset)} questions")
        print(
            f"  Recall@5={summary['recall@5']:.4f}, "
            f"Precision@5={summary['precision@5']:.4f}, "
            f"MRR={summary['mrr']:.4f}"
        )

    print("\n" + "=" * 72)
    print("TRACK B — UNANSWERABLE RETRIEVAL DIAGNOSTICS")
    print("=" * 72)

    nonempty = sum(
        1 for row in unanswerable_results
        if row["result_count"] > 0
    )

    print("Questions:", len(unanswerable_results))
    print("Non-empty retrieval:", nonempty)
    print("Empty retrieval:", len(unanswerable_results) - nonempty)
    print(f"Non-empty retrieval rate: {nonempty / len(unanswerable_results):.2%}")
    print(
        "Interpretation: non-empty retrieval is context availability, "
        "not proof of relevant evidence or a false answer."
    )

    # --------------------------------------------------------
    # PDF REPORT
    # --------------------------------------------------------

    make_pdf(report_data)

    print("\n" + "=" * 72)
    print("EVALUATION COMPLETED")
    print("=" * 72)
    print("PDF report:", REPORT_PATH)
    print("PDF exists:", REPORT_PATH.exists())
    print("PDF size:", REPORT_PATH.stat().st_size, "bytes")
    print("No benchmark, ChromaDB, or production source changes were made.")


if __name__ == "__main__":
    main()
