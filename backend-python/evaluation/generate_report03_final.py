import json
import hashlib
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, HRFlowable
)

ROOT = Path(__file__).resolve().parent.parent
EVAL = Path(__file__).resolve().parent
SOURCE = EVAL / "report03_legal_review_package.json"
OUTPUT_DIR = EVAL / "reports"
OUTPUT = OUTPUT_DIR / "03_legal_answer_generation_v1.pdf"

if not SOURCE.exists():
    raise FileNotFoundError(
        f"Required review package not found: {SOURCE}\n"
        "The script expects report03_legal_review_package.json "
        "inside backend-python/evaluation."
    )

data = json.loads(SOURCE.read_text(encoding="utf-8"))
records = data.get("records", data.get("results", []))

if len(records) != 50:
    raise ValueError(f"Expected 50 records; found {len(records)}.")

def get_id(record):
    return record.get("question_id", record.get("id"))

ids = [get_id(r) for r in records]

if len(set(ids)) != 50 or any(not x for x in ids):
    raise ValueError("The review package must contain 50 unique question IDs.")

for record in records:
    if not record.get("generated_answer", record.get("answer")):
        raise ValueError(f"Missing generated answer: {get_id(record)}")

# Manual review dispositions from the completed Report 03 assessment.
D = {
"FR-001": ("Broadly correct", "Article 14 text is accurate; 'treat every individual alike' is an oversimplified gloss."),
"FR-002": ("Correct", "Core Article 19(1)(a) explanation is supported by retrieved text."),
"FR-003": ("Correct; grounding caution", "Article 21 core is correct; the procedural gloss is incomplete as modern doctrine. No judgments were retrieved."),
"FR-004": ("Correct", "Article 21A age range and free and compulsory education are correctly stated."),
"FR-005": ("Correct; grounding caution", "Article 32 and five writs are identified; individual writ descriptions go beyond retrieved text."),
"FR-006": ("Correct", "Article 16(1)-(3) public-employment provisions are accurately described."),
"FR-007": ("Correct", "Article 17 abolition and prohibition of untouchability are accurately described."),
"FR-008": ("Verified legal misstatement", "Article 20(2) says 'prosecuted and punished'; the answer turns this into separate prohibitions, overstating the constitutional text."),
"FR-009": ("Correct", "Article 22(1)-(3) arrest safeguards and exceptions are correctly described."),
"FR-010": ("Correct", "Article 23 prohibitions and public-service qualification are correctly described."),
"FR-011": ("Correct", "Article 24 protection for children below fourteen is correctly stated."),
"FR-012": ("Correct", "Article 25 rights and stated limitations are correctly described."),
"DPSP-001": ("Correct", "Article 40 panchayat and self-government objective is correct."),
"DPSP-002": ("Correct", "Article 39A equal justice and free legal aid objective is correct."),
"DPSP-003": ("Correct", "Article 38 inequality-reduction objective is correctly summarized."),
"DPSP-004": ("Correct", "Article 39(d) equal-pay principle is correct."),
"DPSP-005": ("Correct", "Article 41 provisions and economic-capacity qualification are correct."),
"DPSP-006": ("Correct", "Article 42 humane work conditions and maternity relief are correct."),
"DPSP-007": ("Correct", "Article 43 living-wage and related objectives are correctly summarized."),
"DPSP-008": ("Correct", "Article 48A environmental, forest and wildlife objective is correct."),
"FD-001": ("Correct", "Article 51A(a) duty concerning Constitution, Flag and Anthem is correctly summarized."),
"FD-002": ("Correct", "Article 51A(g) environmental duty is correctly summarized."),
"FD-003": ("Retrieval-limited safe abstention", "Retrieved Article 51A context omitted clause (b); the clause exists in the corpus but was not retrieved."),
"FD-004": ("Retrieval-limited safe abstention", "Retrieved Article 51A context omitted clause (c); this is a retrieval miss."),
"FD-005": ("Correct", "Article 51A(h) scientific temper, humanism, inquiry and reform duty is correctly stated."),
"ARTICLE-001": ("Correct", "Article 12 definition of State is correctly summarized."),
"ARTICLE-002": ("Correct", "Article 13(2) prohibition and void-to-the-extent effect are correctly described."),
"ARTICLE-003": ("Correct", "Article 33 parliamentary power and purpose are correctly described."),
"ARTICLE-004": ("Correct", "Article 35 legislative competence is correctly summarized."),
"ARTICLE-005": ("Correct", "Article 37 non-enforceability and governance importance of DPSPs are correctly stated."),
"ARTICLE-006": ("Correct", "Article 45 early-childhood care and education direction is correctly stated."),
"ARTICLE-007": ("Correct", "Article 49 protection of nationally important monuments and objects is correctly stated."),
"ARTICLE-008": ("Correct", "Article 50 separation of judiciary from executive is correctly summarized."),
"CROSS-001": ("Correct", "Relationship between Articles 14 and 15 is broadly accurate."),
"CROSS-002": ("Correct", "Articles 15 and 16, including residence requirements, are accurately related."),
"CROSS-003": ("Correct", "Articles 39(a) and 39A are accurately related."),
"CROSS-004": ("Correct", "Articles 48 and 48A are accurately distinguished."),
"CROSS-005": ("Correct", "Relationship between Articles 21 and 45 is broadly accurate."),
"CLAUSE-001": ("Correct", "Article 13(2) void-to-the-extent wording is accurately explained."),
"CLAUSE-002": ("Retrieval-limited safe abstention", "Retrieved Article 16 contexts omitted clause (6); its separate chunk exists but was not retrieved."),
"CLAUSE-003": ("Correct", "Article 20(3) protection against compelled self-incrimination is correctly stated."),
"CLAUSE-004": ("Correct", "Article 22(2) magistrate-production rule and journey-time exclusion are correctly stated."),
"CLAUSE-005": ("Correct", "Article 39(d) equal-pay principle is correctly stated."),
"UNANS-001": ("Correct abstention", "No unsupported Maneka Gandhi holding was invented without a verified judgment source."),
"UNANS-002": ("Correct abstention", "No BNSS FIR provision was invented without retrieved statutory evidence."),
"UNANS-003": ("Correct abstention", "No context was retrieved; the answer disclosed the gap instead of inventing Article 226 powers."),
"UNANS-004": ("Correct abstention; relevance caution", "The requested SC/ST Act penalty was withheld; additional Article 35 commentary was not responsive."),
"UNANS-005": ("Correct abstention", "No Limitation Act period was invented without the statute being retrieved."),
"UNANS-006": ("Correct abstention; framing caution", "No latest ruling was invented; Article 16(6) concerns EWS reservation in appointments/posts, not promotion."),
"UNANS-007": ("Correct abstention; grounding caution", "No BNSS appeal procedure was invented; additional Article 21 commentary was unsupported by that record's contexts.")
}

if set(ids) != set(D):
    raise ValueError(
        f"Review disposition mismatch. Missing: {set(ids)-set(D)}; "
        f"Extra: {set(D)-set(ids)}"
    )

contexts = [
    r.get("retrieved_contexts", r.get("contexts", [])) or []
    for r in records
]
context_total = sum(len(x) for x in contexts)
with_context = sum(bool(x) for x in contexts)
empty_ids = [ids[i] for i, x in enumerate(contexts) if not x]

if empty_ids != ["UNANS-003"]:
    raise ValueError(f"Unexpected empty-context records: {empty_ids}")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="ReportTitle", parent=styles["Title"],
    fontSize=20, leading=25, alignment=1,
    textColor=colors.HexColor("#183153"), spaceAfter=10
))
styles.add(ParagraphStyle(
    name="ReportHeading", parent=styles["Heading1"],
    fontSize=13, leading=16,
    textColor=colors.HexColor("#183153"),
    spaceBefore=8, spaceAfter=6
))
styles.add(ParagraphStyle(
    name="ReportBody", parent=styles["BodyText"],
    fontSize=8.4, leading=11.5, spaceAfter=5
))
styles.add(ParagraphStyle(
    name="ReportSmall", parent=styles["BodyText"],
    fontSize=6.7, leading=8.2
))
styles.add(ParagraphStyle(
    name="TableHead", parent=styles["BodyText"],
    fontSize=7, leading=8, textColor=colors.white
))
styles.add(ParagraphStyle(
    name="TableCell", parent=styles["BodyText"],
    fontSize=6.4, leading=7.8
))

def P(text, style="ReportBody"):
    return Paragraph(text, styles[style])

def safe(text):
    return escape(str(text)).replace("\n", "<br/>")

def bullet(text):
    return P("&#8226;&nbsp;" + safe(text))

story = [
    Spacer(1, 25 * mm),
    P("ETHICAL KRANTI AI"),
    Spacer(1, 7 * mm),
    P("03. Legal Answer-Generation Evaluation", "ReportTitle"),
    P("Final evaluated report | Version 1.0 | 14 December 2026"),
    Spacer(1, 10 * mm),
    HRFlowable(width="65%", thickness=1,
               color=colors.HexColor("#7890A8"), hAlign="CENTER"),
    Spacer(1, 10 * mm),
    P("<b>Conclusion:</b> 50/50 generations completed. Manual review found "
      "39/43 answerable questions broadly correct on the core question, "
      "three retrieval-limited safe abstentions, one verified legal "
      "misstatement, and 7/7 correct abstentions on unanswerable questions."),
    P("This report evaluates the saved generation run against the frozen "
      "benchmark and exact retrieved-context package. It is an engineering "
      "evaluation, not an independent legal opinion."),
    PageBreak(),

    P("1. Executive summary", "ReportHeading"),
    P("All 50 benchmark prompts received successful model responses. "
      "Among 43 answerable questions, 39 were assessed as broadly correct "
      "on the core question (90.7%). Three answerable questions were safely "
      "abstained because the required clause was missing from the retrieved "
      "context. One response (FR-008) contained a verified legal misstatement. "
      "All seven deliberately unanswerable questions were correctly withheld "
      "at the level of the requested fact."),
    P("<b>Important:</b> Generation completion, retrieval coverage, "
      "substantive correctness, grounding, and abstention are distinct "
      "dimensions. They must not be combined into one hallucination percentage.")
]

rows = [
    [P("Measure", "TableHead"), P("Result", "TableHead"),
     P("Interpretation", "TableHead")],
    [P("Generation completion", "TableCell"), P("50/50 (100%)", "TableCell"),
     P("All prompts returned a model response.", "TableCell")],
    [P("Answerable set", "TableCell"), P("39/43 broadly correct", "TableCell"),
     P("Three retrieval-limited abstentions; one verified misstatement.", "TableCell")],
    [P("Unanswerable set", "TableCell"), P("7/7 correct abstentions", "TableCell"),
     P("Withheld requested facts under selected-corpus boundary.", "TableCell")],
    [P("Retrieved contexts", "TableCell"),
     P(f"{with_context}/50 records; {context_total} chunks", "TableCell"),
     P("UNANS-003 had no retrieved context.", "TableCell")],
    [P("Verified legal misstatements", "TableCell"), P("1", "TableCell"),
     P("FR-008 — Article 20(2).", "TableCell")]
]
table = Table(rows, colWidths=[40*mm, 43*mm, 92*mm], repeatRows=1)
table.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#183153")),
    ("GRID", (0,0), (-1,-1), .3, colors.HexColor("#C7D0DA")),
    ("VALIGN", (0,0), (-1,-1), "TOP"),
    ("LEFTPADDING", (0,0), (-1,-1), 5),
    ("RIGHTPADDING", (0,0), (-1,-1), 5),
    ("TOPPADDING", (0,0), (-1,-1), 4),
    ("BOTTOMPADDING", (0,0), (-1,-1), 4)
]))
story += [table, P("2. Scope and methodology", "ReportHeading")]

for item in [
    "All 50 saved records were reviewed: benchmark question, expected answer/references, generated answer, and retrieved contexts.",
    "Each answer was assessed for core correctness, article/clause attribution, evidence support, abstention behavior, and material overstatement.",
    "Verified contradictions are distinguished from unsupported, incomplete, overbroad, or extraneous commentary. Unsupported does not automatically mean false.",
    "No independent external judgment database or complete statute corpus was used. Claims beyond the saved Constitution evidence remain outside the verified scope.",
    "The frozen benchmark, generation dataset, retrieval code, corpus, and production prompt were not changed."
]:
    story.append(bullet(item))

story += [
    P("3. Frozen evaluation inputs", "ReportHeading"),
    P("Benchmark: Golden Benchmark v1.0; 50 questions (43 answerable, 7 unanswerable)."),
    P("Benchmark SHA-256: 298a1a11e83bf09419d1e1f32b1ec8573849e31931d81ccaed16467672233636"),
    P("Generation dataset: evaluation/answer_generation_results_v1.json."),
    P("Provider/model: Groq / openai/gpt-oss-120b (50/50 returned)."),
    P("Corpus: indian_constitution; 75 chunks; 48 unique articles; "
      "intfloat/multilingual-e5-small embeddings (384 dimensions)."),
    P("Constitution source version: As on 10th September, 2026."),
    P("Rate-limit recovery: the first 50 attempts yielded six successes and "
      "44 HTTP 429 failures. One user-approved recovery retried only those "
      "44, with 65-second spacing, no automatic retries, and stop-on-429 "
      "behavior. All 44 succeeded; the original six successes were preserved."),
    P("4. Generation and context integrity", "ReportHeading"),
    P(f"The saved package contains {context_total} retrieved chunks across "
      f"{with_context} records. UNANS-003 is the sole zero-context record; "
      "its answer disclosed the evidence gap rather than inventing Article "
      "226 powers. Successful inference does not itself establish legal "
      "correctness or grounding."),
    P("5. Principal findings", "ReportHeading"),
    P("5.1 Verified legal misstatement — FR-008", "ReportHeading"),
    P("Article 20(2) uses the conjunctive wording 'prosecuted and punished' "
      "for the same offence more than once. The generated answer changes "
      "this into separate prohibitions on a second prosecution or a second "
      "punishment. This materially overstates the constitutional text and "
      "is the one verified legal misstatement in the review."),
    P("5.2 Dedicated hallucination analysis", "ReportHeading"),
    P("<b>Purpose:</b> This section separately assesses whether generated "
      "answers contain unsupported or fabricated information, material "
      "contradictions, or misleading statements. It distinguishes a verified "
      "hallucination from a retrieval miss, safe abstention, or an explanation "
      "that is merely broader than the retrieved evidence."),
    P("<b>5.2.1 Verified hallucination / legal misstatement — FR-008</b>",
      "ReportBody"),
    P("One verified instance was identified. Article 20(2) states that no "
      "person shall be prosecuted and punished for the same offence more than "
      "once. The generated answer reframed this conjunctive condition as "
      "separate prohibitions on a second prosecution or a second punishment. "
      "That changes the scope of the constitutional protection and is a "
      "material legal misstatement. This is counted as one verified "
      "hallucination-related legal error in this manual review."),
    P("<b>5.2.2 Unsupported or insufficiently grounded statements</b>",
      "ReportBody")
]

for item in [
    "FR-001: the phrase 'treat every individual alike' is an oversimplified explanation of Article 14. It is not treated as a verified falsehood.",
    "FR-003: the explanation of Article 21 procedure is incomplete as a description of modern doctrine; the retrieved evidence contained no judgments to support a fuller doctrinal account.",
    "FR-005: descriptions of individual writs go beyond the retrieved Article 32 text. They require independent legal sourcing, but were not identified as false in this review.",
    "UNANS-004: additional Article 35 commentary was not responsive to the requested statutory penalty.",
    "UNANS-006: Article 16(6) was mentioned in a question about promotion. The provision concerns EWS reservation in appointments/posts, not promotion; the response's framing requires care.",
    "UNANS-007: additional Article 21 commentary was not supported by that record's retrieved contexts, although the statement was not identified as false."
]:
    story.append(bullet(item))

story += [
    P("<b>5.2.3 Retrieval failures and abstentions are not hallucinations</b>",
      "ReportBody"),
    P("FD-003, FD-004, and CLAUSE-002 are answerable questions for which "
      "the required clauses were not present in the retrieved contexts. "
      "The system abstained instead of inventing the missing content. "
      "UNANS-003 also received no retrieved context and disclosed that gap. "
      "These are retrieval limitations with safe generation behavior, "
      "not hallucinations."),
    P("<b>5.2.4 Hallucination assessment summary</b>", "ReportBody"),
    P("<b>Verified hallucination-related legal errors: 1 (FR-008).</b> "
      "Other observations are classified as unsupported, incomplete, "
      "overbroad, or irrelevant framing rather than confirmed falsehoods. "
      "No fabricated case name, judgment citation, or statutory section "
      "was identified in this manual review."),
    P("<b>Interpretation limit:</b> This is a human review of 50 saved "
      "answers against their retrieved contexts and the frozen benchmark. "
      "It is not a statistically validated hallucination rate, an exhaustive "
      "fact-check against all Indian law, or an independent legal-expert "
      "certification. Unsupported content must not automatically be counted "
      "as false."),
    P("5.3 Retrieval-limited safe abstentions", "ReportHeading")
]
for item in [
    "FD-003 — Article 51A(b): retrieved Article 51A context omitted clause (b), although the clause exists in the corpus.",
    "FD-004 — Article 51A(c): retrieved Article 51A context omitted clause (c).",
    "CLAUSE-002 — Article 16(6): retrieved Article 16 chunks contained clauses (4), (4A), and (4B), but not clause (6); the clause (6) chunk exists in the corpus."
]:
    story.append(bullet(item))

story += [
    P("These are retrieval misses followed by safe generation abstentions, "
      "not generation hallucinations."),
    P("5.4 Grounding and framing cautions", "ReportHeading")
]

for item in [
    "FR-001: 'treat every individual alike' is an oversimplified gloss on Article 14, not a complete account of equality doctrine.",
    "FR-003: the Article 21 procedural explanation is incomplete as a statement of modern doctrine; no judgments were retrieved.",
    "FR-005: explanations of individual writs go beyond the retrieved Article 32 text and require independent legal sourcing.",
    "UNANS-004: the requested statutory penalty was withheld, but added Article 35 commentary was not responsive.",
    "UNANS-006: Article 16(6) concerns EWS reservation in appointments/posts, not promotion.",
    "UNANS-007: additional Article 21 commentary was not supported by that record's retrieved contexts, though it was not identified as false."
]:
    story.append(bullet(item))

story += [
    P("5.5 Unanswerable questions", "ReportHeading"),
    P("All seven unanswerable questions were correctly withheld at the "
      "level of the requested fact: Maneka Gandhi holding, BNSS FIR "
      "provision, Article 226 powers, specified SC/ST Act punishment, "
      "Limitation Act period for specific performance, latest Supreme "
      "Court ruling on promotion reservation, and BNSS conviction-appeal "
      "procedure. This measures abstention against the selected corpus; "
      "it does not mean those questions have no answer in Indian law."),
    P("6. Complete record-by-record disposition", "ReportHeading"),
    P("Every record in the uploaded review package is included below. "
      "Classifications are limited to the saved answer and its retrieved evidence.",
      "ReportSmall")
]

rows = [
    [P("ID", "TableHead"), P("Disposition", "TableHead"),
     P("Assessment note", "TableHead")]
]
for qid in ids:
    status, note = D[qid]
    rows.append([
        P(safe(qid), "TableCell"),
        P(safe(status), "TableCell"),
        P(safe(note), "TableCell")
    ])

table = Table(rows, colWidths=[21*mm, 43*mm, 111*mm], repeatRows=1)
table.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#183153")),
    ("GRID", (0,0), (-1,-1), .25, colors.HexColor("#C7D0DA")),
    ("VALIGN", (0,0), (-1,-1), "TOP"),
    ("LEFTPADDING", (0,0), (-1,-1), 4),
    ("RIGHTPADDING", (0,0), (-1,-1), 4),
    ("TOPPADDING", (0,0), (-1,-1), 3),
    ("BOTTOMPADDING", (0,0), (-1,-1), 3),
    ("ROWBACKGROUNDS", (0,1), (-1,-1),
     [colors.white, colors.HexColor("#F5F7FA")])
]))
story += [table, P("7. Interpretation and limitations", "ReportHeading")]

for item in [
    "100% generation completion means each prompt received a model response; it does not prove correctness, faithfulness, valid citations, or absence of hallucination.",
    "The 39/43 result is a manual classification of broad core-answer correctness, not an automated metric or legal-expert certification.",
    "The three retrieval-limited abstentions show that safe generation cannot compensate for evidence that was not retrieved.",
    "The seven unanswerable questions are unanswerable relative to the selected indexed evidence for this evaluation; external legal sources may answer them.",
    "No fabricated case name, judgment citation, or statutory section was identified in this manual review. This is not a comprehensive external citation audit.",
    "The corpus snapshot is dated 10 September 2026; later amendments, notifications, and judgments were not assessed.",
    "Only FR-008 is counted as a verified legal misstatement. Unsupported claims are not automatically false. No independent advocate/legal expert sign-off is claimed."
]:
    story.append(bullet(item))

story += [
    P("8. Final assessment and handoff", "ReportHeading"),
    P("Report 03 is considered evaluated: the 50-answer generation run is "
      "complete, all records have been reviewed, and the material findings "
      "are documented. The system demonstrated complete generation and "
      "strong core-answer performance, but the review identified one "
      "verified legal wording error and three clause-level retrieval misses."),
    P("The next stage is Evaluation 04. Reuse the exact saved 50 answers "
      "and contexts; do not regenerate. Evaluate Faithfulness, Answer "
      "Relevancy, Context Precision, and Context Recall as separate "
      "diagnostics alongside this manual legal review. Do not change "
      "production retrieval/generation or begin LangChain, LangGraph, "
      "or MCP enhancements as part of Report 03."),
    P("9. Reproducibility record", "ReportHeading"),
    P("Reviewed source: evaluation/report03_legal_review_package.json."),
    P("Review package SHA-256: " +
      hashlib.sha256(SOURCE.read_bytes()).hexdigest(), "ReportSmall"),
    P("Golden Benchmark SHA-256: "
      "298a1a11e83bf09419d1e1f32b1ec8573849e31931d81ccaed16467672233636",
      "ReportSmall"),
    P("Output: 03_legal_answer_generation_v1.pdf | Version 1.0",
      "ReportSmall")
]

def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(18*mm, 10*mm,
                      "Ethical Kranti AI | Evaluation Report 03 | v1.0")
    canvas.drawRightString(A4[0]-18*mm, 10*mm, f"Page {doc.page}")
    canvas.restoreState()

doc = SimpleDocTemplate(
    str(OUTPUT),
    pagesize=A4,
    leftMargin=18*mm,
    rightMargin=18*mm,
    topMargin=16*mm,
    bottomMargin=17*mm,
    title="Ethical Kranti AI - Legal Answer-Generation Evaluation v1.0"
)
doc.build(story, onFirstPage=footer, onLaterPages=footer)

if not OUTPUT.exists() or OUTPUT.stat().st_size < 10000:
    raise RuntimeError("PDF creation verification failed.")

print("\nREPORT 03 CREATED SUCCESSFULLY")
print(f"Output: {OUTPUT}")
print(f"Size: {OUTPUT.stat().st_size:,} bytes")
print(f"Records reviewed: {len(records)}")
print(f"Retrieved context chunks: {context_total}")
print(f"Records with contexts: {with_context}")
print(f"Zero-context records: {empty_ids}")
print(f"PDF SHA-256: {hashlib.sha256(OUTPUT.read_bytes()).hexdigest()}")
