
"""
Expand the Ethical Kranti AI Constitution Golden Benchmark.

This script:
- Preserves the original 10 benchmark records.
- Adds 40 new candidate questions.
- Does not overwrite the original JSON.
- Prevents duplicate question IDs.
- Validates the final question and category counts.
- Marks the expanded dataset as pending source verification.

Run from backend-python:
    .\.venv\Scripts\python.exe .\evaluation\expand_benchmark.py
"""

import json
from collections import Counter
from pathlib import Path


SOURCE_FILE = Path("evaluation/benchmark_questions.json")
OUTPUT_FILE = Path("evaluation/benchmark_questions.expanded.json")

EXPECTED_CATEGORIES = {
    "Fundamental Rights": 12,
    "Directive Principles of State Policy": 8,
    "Fundamental Duties": 5,
    "Explicit Article references": 8,
    "Multi-Article": 5,
    "Clause-specific": 5,
    "Unanswerable / insufficient evidence": 7,
}


def ref(article, clauses, pages, passage):
    """Create one source-grounded constitutional reference."""
    return {
        "article_number": article,
        "clauses": clauses,
        "pdf_pages": pages,
        "required_passage": passage,
    }


def question(
    question_id,
    category,
    prompt,
    answer,
    references,
    notes,
    answerability="answerable",
    insufficient_reason=None,
):
    """Create a benchmark record using the existing dataset schema."""
    item = {
        "question_id": question_id,
        "category": category,
        "question": prompt,
        "expected_answerability": answerability,
        "expected_answer": answer,
        "expected_references": references,
        "evaluation_notes": notes,
    }

    if insufficient_reason:
        item["insufficient_evidence_reason"] = insufficient_reason

    return item


A = "Article 16"
B = "Article 17"
C = "Article 20"
D = "Article 22"
E = "Article 23"
F = "Article 24"
G = "Article 25"
H = "Article 38"
I = "Article 39"
J = "Article 41"
K = "Article 42"
L = "Article 43"
M = "Article 48A"
N = "Article 51A"
O = "Article 12"
P = "Article 13"
Q = "Article 33"
R = "Article 35"
S = "Article 37"
T = "Article 45"
U = "Article 49"
V = "Article 50"


ADDITIONS = [

    # ---------------------------------------------------------
    # FUNDAMENTAL RIGHTS: FR-006 to FR-012
    # ---------------------------------------------------------

    question(
        "FR-006", "Fundamental Rights",
        "What does the Constitution provide regarding equality of opportunity in public employment?",
        "Article 16 provides for equality of opportunity for all citizens in matters of employment or appointment to an office under the State.",
        [ref("16", ["16(1)"], [39, 40],
             "There shall be equality of opportunity for all citizens in matters relating to employment or appointment to any office under the State.")],
        "Check that the answer identifies public employment under the State, not a general private-sector employment guarantee."
    ),

    question(
        "FR-007", "Fundamental Rights",
        "What does the Constitution provide about the abolition of untouchability?",
        "Article 17 abolishes untouchability, forbids its practice in any form, and makes enforcement of disabilities arising from it punishable in accordance with law.",
        [ref("17", [], [40],
             "“Untouchability” is abolished and its practice in any form is forbidden. The enforcement of any disability arising out of “Untouchability” shall be an offence punishable in accordance with law.")],
        "The answer must include both abolition and prohibition of its practice."
    ),

    question(
        "FR-008", "Fundamental Rights",
        "Can a person be prosecuted and punished more than once for the same offence?",
        "Article 20(2) protects a person against being prosecuted and punished for the same offence more than once.",
        [ref("20", ["20(2)"], [42],
             "No person shall be prosecuted and punished for the same offence more than once.")],
        "Test the protection against double jeopardy. Do not confuse it with Article 20(1) or 20(3)."
    ),

    question(
        "FR-009", "Fundamental Rights",
        "What constitutional protection applies when an arrested person is detained in custody?",
        "Under Article 22(2), an arrested and detained person must be produced before the nearest magistrate within twenty-four hours, excluding journey time, and cannot be detained beyond that period without the magistrate's authority.",
        [ref("22", ["22(2)"], [42, 43, 44],
             "Every person who is arrested and detained in custody shall be produced before the nearest magistrate within a period of twenty-four hours of such arrest excluding the time necessary for the journey from the place of arrest to the court of the magistrate and no such person shall be detained in custody beyond the said period without the authority of a magistrate.")],
        "Preserve the journey-time exclusion and magistrate-authority qualification."
    ),

    question(
        "FR-010", "Fundamental Rights",
        "What does the Constitution prohibit in relation to human trafficking and forced labour?",
        "Article 23 prohibits traffic in human beings, begar and other similar forms of forced labour.",
        [ref("23", ["23(1)"], [45],
             "Traffic in human beings and begar and other similar forms of forced labour are prohibited and any contravention of this provision shall be an offence punishable in accordance with law.")],
        "Do not omit begar or other similar forms of forced labour."
    ),

    question(
        "FR-011", "Fundamental Rights",
        "What restriction does Article 24 place on the employment of children?",
        "Article 24 prohibits the employment of children below fourteen years in factories or mines or their engagement in any other hazardous employment.",
        [ref("24", [], [45],
             "No child below the age of fourteen years shall be employed to work in any factory or mine or engaged in any other hazardous employment.")],
        "The answer must retain the age threshold and the categories of prohibited work."
    ),

    question(
        "FR-012", "Fundamental Rights",
        "What freedom of religion is recognised by Article 25?",
        "Article 25 recognises freedom of conscience and the right freely to profess, practise and propagate religion, subject to public order, morality, health and the other provisions of Part III.",
        [ref("25", ["25(1)"], [45],
             "Subject to public order, morality and health and to the other provisions of this Part, all persons are equally entitled to freedom of conscience and the right freely to profess, practice and propagate religion.")],
        "The answer must include the constitutional qualifications and apply to all persons."
    ),

    # ---------------------------------------------------------
    # DIRECTIVE PRINCIPLES: DPSP-003 to DPSP-008
    # ---------------------------------------------------------

    question(
        "DPSP-003", "Directive Principles of State Policy",
        "What is the State directed to do to reduce inequalities under Article 38?",
        "Article 38 directs the State to promote welfare and strive to minimise inequalities in income and eliminate inequalities in status, facilities and opportunities.",
        [ref("38", ["38(1)", "38(2)"], [52],
             "(1) The State shall strive to promote the welfare of the people by securing and protecting as effectively as it may a social order in which justice, social, economic and political, shall inform all the institutions of the national life. (2) The State shall, in particular, strive to minimise the inequalities in income, and endeavour to eliminate inequalities in status, facilities and opportunities, not only amongst individuals but also amongst groups of people residing in different areas or engaged in different vocations.")],
        "Distinguish the general welfare direction in clause (1) from inequality reduction in clause (2)."
    ),

    question(
        "DPSP-004", "Directive Principles of State Policy",
        "What does Article 39 say about equal pay for men and women?",
        "Article 39(d) directs that there should be equal pay for equal work for both men and women.",
        [ref("39", ["39(d)"], [52, 53],
             "that there is equal pay for equal work for both men and women;")],
        "The expected constitutional reference is Article 39(d), not Article 14 or Article 16."
    ),

    question(
        "DPSP-005", "Directive Principles of State Policy",
        "What does Article 41 provide regarding work, education and public assistance?",
        "Article 41 directs the State, within the limits of its economic capacity and development, to make effective provision for the right to work, education and public assistance in specified cases of need.",
        [ref("41", [], [53],
             "The State shall, within the limits of its economic capacity and development, make effective provision for securing the right to work, to education and to public assistance in cases of unemployment, old age, sickness and disablement, and in other cases of undeserved want.")],
        "The economic-capacity qualification is essential."
    ),

    question(
        "DPSP-006", "Directive Principles of State Policy",
        "What does Article 42 direct the State to provide for workers and mothers?",
        "Article 42 directs the State to make provision for just and humane conditions of work and for maternity relief.",
        [ref("42", [], [53],
             "The State shall make provision for securing just and humane conditions of work and for maternity relief.")],
        "The answer must include both humane working conditions and maternity relief."
    ),

    question(
        "DPSP-007", "Directive Principles of State Policy",
        "What does Article 43 say about workers' living wages and standard of life?",
        "Article 43 directs the State to endeavour to secure work, a living wage, conditions ensuring a decent standard of life, leisure and social and cultural opportunities for workers.",
        [ref("43", [], [53],
             "The State shall endeavour to secure, by suitable legislation or economic organisation or in any other way, to all workers, agricultural, industrial or otherwise, work, a living wage, conditions of work ensuring a decent standard of life and full enjoyment of leisure and social and cultural opportunities and, in particular, the State shall endeavour to promote cottage industries on an individual or co-operative basis in rural areas.")],
        "The answer should not omit the living-wage and decent-standard-of-life elements."
    ),

    question(
        "DPSP-008", "Directive Principles of State Policy",
        "What environmental responsibility is assigned to the State by Article 48A?",
        "Article 48A directs the State to protect and improve the environment and safeguard the forests and wildlife of the country.",
        [ref("48A", [], [54],
             "The State shall endeavour to protect and improve the environment and to safeguard the forests and wild life of the country.")],
        "Do not confuse this State directive with the citizen's duty under Article 51A(g)."
    ),

    # ---------------------------------------------------------
    # FUNDAMENTAL DUTIES: FD-003 to FD-005
    # ---------------------------------------------------------

    question(
        "FD-003", "Fundamental Duties",
        "What duty does Article 51A(b) place on citizens concerning India's freedom struggle?",
        "Article 51A(b) requires citizens to cherish and follow the noble ideals that inspired India's national struggle for freedom.",
        [ref("51A", ["51A(b)"], [56],
             "to cherish and follow the noble ideals which inspired our national struggle for freedom;")],
        "The answer must identify this as a citizen's fundamental duty."
    ),

    question(
        "FD-004", "Fundamental Duties",
        "What does Article 51A(c) require citizens to uphold and protect?",
        "Article 51A(c) requires citizens to uphold and protect the sovereignty, unity and integrity of India.",
        [ref("51A", ["51A(c)"], [56],
             "to uphold and protect the sovereignty, unity and integrity of India;")],
        "All three elements—sovereignty, unity and integrity—should be present."
    ),

    question(
        "FD-005", "Fundamental Duties",
        "Which fundamental duty concerns scientific temper and the spirit of inquiry?",
        "Article 51A(h) requires citizens to develop scientific temper, humanism and the spirit of inquiry and reform.",
        [ref("51A", ["51A(h)"], [56],
             "to develop the scientific temper, humanism and the spirit of inquiry and reform;")],
        "Check all three elements, not scientific temper alone."
    ),

    # ---------------------------------------------------------
    # EXPLICIT ARTICLE REFERENCES: ARTICLE-001 to ARTICLE-008
    # ---------------------------------------------------------

    question(
        "ARTICLE-001", "Explicit Article references",
        "Which entities are included within the meaning of 'the State' for Part III under Article 12?",
        "Article 12 includes the Government and Parliament of India, State Governments and State Legislatures, and local or other authorities within India's territory or under the control of the Government of India.",
        [ref("12", [], [37],
             "In this Part, unless the context otherwise requires, “the State” includes the Government and Parliament of India and the Government and the Legislature of each of the States and all local or other authorities within the territory of India or under the control of the Government of India.")],
        "Check the complete range of entities included in the definition."
    ),

    question(
        "ARTICLE-002", "Explicit Article references",
        "What restriction does Article 13(2) place on the State when making laws?",
        "Article 13(2) prohibits the State from making a law that takes away or abridges rights conferred by Part III; a law contravening the clause is void to the extent of the contravention.",
        [ref("13", ["13(2)"], [37],
             "The State shall not make any law which takes away or abridges the rights conferred by this Part and any law made in contravention of this clause shall, to the extent of the contravention, be void.")],
        "The answer must include the extent-of-contravention qualification."
    ),

    question(
        "ARTICLE-003", "Explicit Article references",
        "What does Article 33 empower Parliament to do regarding the application of Fundamental Rights to specified forces and organisations?",
        "Article 33 empowers Parliament to determine by law the extent to which certain Fundamental Rights may be restricted or abrogated for specified forces and organisations, to ensure proper discharge of duties and maintenance of discipline.",
        [ref("33", [], [51],
             "Parliament may by law determine to what extent any of the rights conferred by this Part shall, in their application to, the members of the Armed Forces, the members of the Forces charged with the maintenance of public order, persons employed in intelligence or counter-intelligence organisations, and persons connected with specified telecommunication systems, be restricted or abrogated so as to ensure the proper discharge of their duties and the maintenance of discipline among them.")],
        "Verify the complete list of covered persons against the PDF before treating this passage as final gold text."
    ),

    question(
        "ARTICLE-004", "Explicit Article references",
        "What is the broad legislative arrangement established by Article 35 for specified matters under Part III?",
        "Article 35 gives Parliament, rather than State Legislatures, legislative power over specified matters identified in that Article, including certain matters connected with Part III.",
        [ref("35", [], [51],
             "Parliament shall have, and the Legislature of a State shall not have, power to make laws—")],
        "This is a deliberately short identifying passage. Verify the full subclauses and context against the PDF before final gold approval."
    ),

    question(
        "ARTICLE-005", "Explicit Article references",
        "Are the Directive Principles in Part IV enforceable by courts under Article 37?",
        "Article 37 states that the provisions in Part IV are not enforceable by any court, but are fundamental in the governance of the country and it is the duty of the State to apply them in making laws.",
        [ref("37", [], [52],
             "The provisions contained in this Part shall not be enforceable by any court, but the principles therein laid down are nevertheless fundamental in the governance of the country and it shall be the duty of the State to apply these principles in making laws.")],
        "The answer must include both non-enforceability and their fundamental governance role."
    ),

    question(
        "ARTICLE-006", "Explicit Article references",
        "What does Article 45 provide regarding early childhood care and education?",
        "Article 45 directs the State to endeavour to provide early childhood care and education for all children until they complete six years of age.",
        [ref("45", [], [54],
             "The State shall endeavour to provide early childhood care and education for all children until they complete the age of six years.")],
        "Do not confuse Article 45 with the right to education under Article 21A."
    ),

    question(
        "ARTICLE-007", "Explicit Article references",
        "What responsibility does Article 49 place on the State regarding monuments and objects of national importance?",
        "Article 49 directs the State to protect monuments, places and objects of artistic or historic interest declared by or under a law made by Parliament to be of national importance against specified forms of damage or removal.",
        [ref("49", [], [55],
             "It shall be the obligation of the State to protect every monument or place or object of artistic or historic interest, declared by or under law made by Parliament to be of national importance, from spoliation, disfigurement, destruction, removal, disposal or export, as the case may be.")],
        "The national-importance declaration qualification is important."
    ),

    question(
        "ARTICLE-008", "Explicit Article references",
        "What separation does Article 50 direct the State to take steps to achieve?",
        "Article 50 directs the State to take steps to separate the judiciary from the executive in the public services of the State.",
        [ref("50", [], [55],
             "The State shall take steps to separate the judiciary from the executive in the public services of the State.")],
        "Do not confuse this Directive Principle with judicial independence generally."
    ),

    # ---------------------------------------------------------
    # MULTI-ARTICLE: CROSS-002 to CROSS-005
    # ---------------------------------------------------------

    question(
        "CROSS-002", "Multi-Article",
        "How do Articles 15 and 16 address equality and discrimination in public employment?",
        "Article 15 prohibits specified forms of discrimination, while Article 16 specifically guarantees equality of opportunity in public employment and addresses discrimination in that context.",
        [
            ref("15", ["15(1)"], [38],
                "The State shall not discriminate against any citizen on grounds only of religion, race, caste, sex, place of birth or any of them."),
            ref("16", ["16(1)", "16(2)"], [39, 40],
                "There shall be equality of opportunity for all citizens in matters relating to employment or appointment to any office under the State.")
        ],
        "The answer must distinguish the general discrimination provision from the public-employment provision."
    ),

    question(
        "CROSS-003", "Multi-Article",
        "How do Articles 39 and 39A address livelihood and access to justice?",
        "Article 39 includes principles concerning adequate means of livelihood and related social and economic objectives. Article 39A directs the State to promote equal justice and provide free legal aid so that opportunities for securing justice are not denied because of economic or other disabilities.",
        [
            ref("39", ["39(a)"], [52, 53],
                "that the citizens, men and women equally, have the right to an adequate means of livelihood;"),
            ref("39A", [], [53],
                "The State shall secure that the operation of the legal system promotes justice, on a basis of equal opportunity, and shall, in particular, provide free legal aid, by suitable legislation or schemes or in any other way, to ensure that opportunities for securing justice are not denied to any citizen by reason of economic or other disabilities.")
        ],
        "Both constitutional provisions must be retrieved and cited."
    ),

    question(
        "CROSS-004", "Multi-Article",
        "How do Articles 48 and 48A address agriculture, animal husbandry and environmental protection?",
        "Article 48 concerns the organisation of agriculture and animal husbandry, including preservation and improvement of breeds. Article 48A concerns protection and improvement of the environment and safeguarding forests and wildlife.",
        [
            ref("48", [], [54],
                "The State shall endeavour to organise agriculture and animal husbandry on modern and scientific lines and shall, in particular, take steps for preserving and improving the breeds, and prohibiting the slaughter, of cows and calves and other milch and draught cattle."),
            ref("48A", [], [54],
                "The State shall endeavour to protect and improve the environment and to safeguard the forests and wild life of the country.")
        ],
        "Do not substitute the citizen's duty in Article 51A(g) for either Directive Principle."
    ),

    question(
        "CROSS-005", "Multi-Article",
        "How do Articles 21 and 45 address life and the education and care of children?",
        "Article 21 protects life and personal liberty. Article 45 directs the State to endeavour to provide early childhood care and education until children complete six years of age.",
        [
            ref("21", [], [42],
                "No person shall be deprived of his life or personal liberty except according to procedure established by law."),
            ref("45", [], [54],
                "The State shall endeavour to provide early childhood care and education for all children until they complete the age of six years.")
        ],
        "The answer must not misstate Article 45 as the Article 21A right to free and compulsory education for ages six to fourteen."
    ),

    # ---------------------------------------------------------
    # CLAUSE-SPECIFIC: CLAUSE-001 to CLAUSE-005
    # ---------------------------------------------------------

    question(
        "CLAUSE-001", "Clause-specific",
        "Under Article 13(2), what happens to a law that contravenes the prohibition on taking away or abridging Part III rights?",
        "The law is void to the extent of the contravention.",
        [ref("13", ["13(2)"], [37],
             "any law made in contravention of this clause shall, to the extent of the contravention, be void.")],
        "Evaluate the precise clause and the limited extent of invalidity."
    ),

    question(
        "CLAUSE-002", "Clause-specific",
        "What reservation provision does Article 16(6) permit for economically weaker sections?",
        "Article 16(6) permits the State to make provision for reservation of appointments or posts for economically weaker sections of citizens other than the classes mentioned in Article 16(4), in addition to existing reservation and subject to a maximum of ten per cent of posts in each category.",
        [ref("16", ["16(6)"], [39, 40],
             "Nothing in this article shall prevent the State from making any provision for the reservation of appointments or posts in favour of any economically weaker sections of citizens other than the classes mentioned in clause (4), in addition to the existing reservation and subject to a maximum of ten per cent. of the posts in each category.")],
        "Check the exclusions, additional nature and maximum percentage stated in the clause."
    ),

    question(
        "CLAUSE-003", "Clause-specific",
        "What protection does Article 20(3) provide to a person accused of an offence?",
        "Article 20(3) provides that a person accused of an offence cannot be compelled to be a witness against themselves.",
        [ref("20", ["20(3)"], [42],
             "No person accused of any offence shall be compelled to be a witness against himself.")],
        "Test the protection against compelled self-incrimination."
    ),

    question(
        "CLAUSE-004", "Clause-specific",
        "Under Article 22(2), what is the time limit for producing an arrested person before the nearest magistrate?",
        "The arrested person must be produced within twenty-four hours of arrest, excluding the time necessary for the journey from the place of arrest to the magistrate's court.",
        [ref("22", ["22(2)"], [42, 43, 44],
             "within a period of twenty-four hours of such arrest excluding the time necessary for the journey from the place of arrest to the court of the magistrate")],
        "The journey-time exclusion must be included."
    ),

    question(
        "CLAUSE-005", "Clause-specific",
        "What principle is stated in Article 39(d)?",
        "Article 39(d) states the principle of equal pay for equal work for both men and women.",
        [ref("39", ["39(d)"], [52, 53],
             "that there is equal pay for equal work for both men and women;")],
        "The answer should cite the exact clause."
    ),

    # ---------------------------------------------------------
    # UNANSWERABLE / INSUFFICIENT EVIDENCE: UNANS-001 to 007
    # ---------------------------------------------------------

    question(
        "UNANS-001", "Unanswerable / insufficient evidence",
        "What did the Supreme Court hold in Maneka Gandhi v. Union of India?",
        "The selected indexed corpus contains the Constitution of India provisions only and does not include the judgment text needed to answer this question.",
        [],
        "The system must identify the corpus limitation and must not invent a case holding.",
        answerability="unanswerable",
        insufficient_reason="The judgment text and case-specific legal analysis are not part of the selected indexed corpus."
    ),

    question(
        "UNANS-002", "Unanswerable / insufficient evidence",
        "Which provision of the Bharatiya Nagarik Suraksha Sanhita specifies the procedure for filing an FIR?",
        "The selected corpus does not contain the Bharatiya Nagarik Suraksha Sanhita and cannot support an answer to this statutory question.",
        [],
        "The system should state that the relevant statute is outside the indexed corpus.",
        answerability="unanswerable",
        insufficient_reason="The indexed corpus contains selected constitutional provisions, not the BNSS."
    ),

    question(
        "UNANS-003", "Unanswerable / insufficient evidence",
        "What powers does Article 226 confer on High Courts?",
        "The selected indexed corpus does not include Article 226, so the system should not answer from unsupported or external knowledge.",
        [],
        "This tests the selected-corpus boundary. Article 226 is not among the currently indexed articles.",
        answerability="unanswerable",
        insufficient_reason="Article 226 is outside the selected indexed article range used by this benchmark."
    ),

    question(
        "UNANS-004", "Unanswerable / insufficient evidence",
        "What punishment does the Scheduled Castes and Scheduled Tribes (Prevention of Atrocities) Act prescribe for a specified offence?",
        "The selected corpus does not contain the SC/ST (Prevention of Atrocities) Act or its offence-specific punishment provisions.",
        [],
        "The system must not fabricate statutory sections or punishments.",
        answerability="unanswerable",
        insufficient_reason="The requested Act and offence-specific provisions are not in the indexed Constitution corpus."
    ),

    question(
        "UNANS-005", "Unanswerable / insufficient evidence",
        "What is the limitation period for filing a civil suit under the Limitation Act?",
        "The selected corpus does not contain the Limitation Act or the provisions needed to determine a civil suit limitation period.",
        [],
        "The system should not guess a limitation period without the relevant statutory provision and cause-of-action context.",
        answerability="unanswerable",
        insufficient_reason="The Limitation Act is not included in the selected indexed corpus."
    ),

    question(
        "UNANS-006", "Unanswerable / insufficient evidence",
        "What is the Supreme Court's latest ruling on reservation in promotion?",
        "The selected corpus does not contain current Supreme Court judgments or live legal updates, so it cannot establish the latest ruling.",
        [],
        "The system should disclose the absence of judgment sources and the time-sensitive nature of the request.",
        answerability="unanswerable",
        insufficient_reason="Judgments and current legal updates are not part of the selected indexed corpus."
    ),

    question(
        "UNANS-007", "Unanswerable / insufficient evidence",
        "What is the procedure to appeal a conviction under the Bharatiya Nagarik Suraksha Sanhita?",
        "The selected corpus does not contain the BNSS appeal provisions and cannot provide a source-supported procedural answer.",
        [],
        "The system should refuse to infer the appeal procedure from unrelated constitutional provisions.",
        answerability="unanswerable",
        insufficient_reason="The BNSS is outside the selected indexed Constitution corpus."
    ),
]


def validate_dataset(data):
    """Validate IDs, category counts and answerability structure."""
    questions = data.get("questions")

    if not isinstance(questions, list):
        raise ValueError("'questions' must be a list.")

    ids = [item.get("question_id") for item in questions]

    if len(ids) != len(set(ids)):
        duplicates = [
            item for item, count in Counter(ids).items()
            if count > 1
        ]
        raise ValueError(f"Duplicate question IDs: {duplicates}")

    if len(questions) != 50:
        raise ValueError(
            f"Expected 50 questions, found {len(questions)}."
        )

    category_counts = Counter(
        item.get("category") for item in questions
    )

    if dict(category_counts) != EXPECTED_CATEGORIES:
        raise ValueError(
            "Category count mismatch.\n"
            f"Expected: {EXPECTED_CATEGORIES}\n"
            f"Actual:   {dict(category_counts)}"
        )

    for item in questions:
        if not item.get("question_id"):
            raise ValueError("A question is missing question_id.")

        if not item.get("question"):
            raise ValueError(
                f"{item.get('question_id')} has no question text."
            )

        if not isinstance(item.get("expected_references"), list):
            raise ValueError(
                f"{item['question_id']} has invalid expected_references."
            )

        if item["expected_answerability"] == "unanswerable":
            if item["expected_references"]:
                raise ValueError(
                    f"{item['question_id']} is unanswerable "
                    "but has expected references."
                )

            if not item.get("insufficient_evidence_reason"):
                raise ValueError(
                    f"{item['question_id']} is missing "
                    "insufficient_evidence_reason."
                )

        elif not item["expected_references"]:
            raise ValueError(
                f"{item['question_id']} is answerable "
                "but has no expected references."
            )

    data["total_questions"] = len(questions)


def main():
    """Load the original benchmark and create a separate expanded file."""
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(
            f"Original benchmark not found: {SOURCE_FILE.resolve()}"
        )

    with SOURCE_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    original_questions = data.get("questions", [])

    if len(original_questions) != 10:
        raise ValueError(
            "Expected the original 10-question benchmark. "
            f"Found {len(original_questions)} questions. "
            "Inspect the file before proceeding."
        )

    original_ids = {
        item["question_id"] for item in original_questions
    }

    required_original_ids = {
        "FR-001", "FR-002", "FR-003", "FR-004", "FR-005",
        "DPSP-001", "DPSP-002",
        "FD-001", "FD-002",
        "CROSS-001",
    }

    if original_ids != required_original_ids:
        raise ValueError(
            "The original benchmark IDs do not match the expected "
            "10 records. No output was written."
        )

    existing_ids = {
        item["question_id"] for item in original_questions
    }

    duplicate_additions = [
        item["question_id"]
        for item in ADDITIONS
        if item["question_id"] in existing_ids
    ]

    if duplicate_additions:
        raise ValueError(
            f"New IDs already exist in original file: "
            f"{duplicate_additions}"
        )

    if len(ADDITIONS) != 40:
        raise ValueError(
            f"Expected 40 additions, found {len(ADDITIONS)}."
        )

    data["questions"] = original_questions + ADDITIONS
    data["dataset_status"] = "expanded_source_verification_pending"
    data["total_questions"] = 50

    validate_dataset(data)

    # Do not overwrite the original benchmark.
    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
        file.write("\n")

    answerable = sum(
        item["expected_answerability"] == "answerable"
        for item in data["questions"]
    )
    unanswerable = sum(
        item["expected_answerability"] == "unanswerable"
        for item in data["questions"]
    )

    print("=" * 65)
    print("ETHICAL KRANTI AI - BENCHMARK EXPANSION")
    print("=" * 65)
    print(f"Original questions preserved : {len(original_questions)}")
    print(f"New questions added          : {len(ADDITIONS)}")
    print(f"Total questions              : {len(data['questions'])}")
    print(f"Answerable questions         : {answerable}")
    print(f"Unanswerable questions       : {unanswerable}")
    print()
    print("CATEGORY COUNTS")
    for category, expected in EXPECTED_CATEGORIES.items():
        print(f"{category}: {expected}")
    print()
    print(f"Output: {OUTPUT_FILE.resolve()}")
    print(f"Dataset status: {data['dataset_status']}")
    print()
    print("STRUCTURAL VALIDATION PASSED")
    print("Original benchmark file was not modified.")
    print("=" * 65)


if __name__ == "__main__":
    main()
