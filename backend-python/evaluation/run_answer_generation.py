
import argparse
import asyncio
import copy
import hashlib
import inspect
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.services.llm_service import generate_research
from app.services.rag.vector_store import query_similar_chunks


# ============================================================
# ETHICAL KRANTI AI — REPORT 03
# Legal Answer Generation and Hallucination Assessment
# ============================================================

BENCHMARK_PATH = Path("evaluation/benchmark_questions.expanded.json")
OUTPUT_PATH = Path("evaluation/answer_generation_results_v1.json")

EXPECTED_QUESTION_COUNT = 50
EXPECTED_ANSWERABLE_COUNT = 43
EXPECTED_UNANSWERABLE_COUNT = 7

TOP_K = 5
PROVIDER = "groq"
EXPECTED_MODEL = "openai/gpt-oss-120b"

GENERATION_TEMPERATURE = 0.3
GENERATION_MAX_TOKENS = 4096

# Conservative pacing for the approved second attempt.
RATE_LIMIT_DELAY_SECONDS = 65

PROJECT_NAME = "Ethical Kranti AI"
EVALUATION_NAME = "Legal Answer Generation and Hallucination Assessment"

EXPECTED_RUNNER_ERROR = (
    "TypeError: cannot unpack non-iterable coroutine object"
)


# ============================================================
# GENERAL UTILITIES
# ============================================================

def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


def safe_error_message(error, api_key):
    message = f"{type(error).__name__}: {error}"

    if api_key:
        message = message.replace(api_key, "[REDACTED]")

    return message[:2000]


def save_dataset(dataset):
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT_PATH.write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def is_groq_rate_limit_error(error_message):
    message = str(error_message).lower()

    return (
        "429" in message
        and (
            "rate limit" in message
            or "tokens per minute" in message
            or "tpm" in message
        )
    )


# ============================================================
# BENCHMARK VALIDATION
# ============================================================

def load_benchmark():
    if not BENCHMARK_PATH.exists():
        raise FileNotFoundError(
            f"Benchmark not found: {BENCHMARK_PATH}"
        )

    data = json.loads(
        BENCHMARK_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(data, dict):
        raise ValueError(
            "Expected benchmark top-level JSON object."
        )

    questions = data.get("questions", data.get("records"))

    if not isinstance(questions, list):
        raise ValueError(
            "Benchmark must contain a questions or records list."
        )

    if len(questions) != EXPECTED_QUESTION_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_QUESTION_COUNT} questions; "
            f"found {len(questions)}."
        )

    required_fields = {
        "question_id",
        "category",
        "question",
        "expected_answerability",
        "expected_answer",
        "expected_references",
    }

    seen_ids = set()

    for index, item in enumerate(questions, start=1):
        if not isinstance(item, dict):
            raise ValueError(
                f"Question {index} is not a JSON object."
            )

        missing = required_fields - set(item)

        if missing:
            raise ValueError(
                f"Question {index} is missing fields: "
                f"{sorted(missing)}"
            )

        question_id = item["question_id"]

        if not isinstance(question_id, str) or not question_id.strip():
            raise ValueError(
                f"Question {index} has an invalid question_id."
            )

        if question_id in seen_ids:
            raise ValueError(
                f"Duplicate question ID: {question_id}"
            )

        seen_ids.add(question_id)

        if item["expected_answerability"] not in (
            "answerable",
            "unanswerable",
        ):
            raise ValueError(
                f"{question_id}: invalid expected_answerability."
            )

        if not isinstance(item["expected_references"], list):
            raise ValueError(
                f"{question_id}: expected_references must be a list."
            )

        if not isinstance(item["question"], str):
            raise ValueError(
                f"{question_id}: question must be a string."
            )

    answerable = sum(
        item["expected_answerability"] == "answerable"
        for item in questions
    )

    unanswerable = sum(
        item["expected_answerability"] == "unanswerable"
        for item in questions
    )

    if answerable != EXPECTED_ANSWERABLE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_ANSWERABLE_COUNT} answerable questions; "
            f"found {answerable}."
        )

    if unanswerable != EXPECTED_UNANSWERABLE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_UNANSWERABLE_COUNT} unanswerable questions; "
            f"found {unanswerable}."
        )

    return questions


# ============================================================
# DATASET INITIALIZATION
# ============================================================

def create_initial_dataset(questions, benchmark_hash, settings):
    return {
        "project": PROJECT_NAME,
        "evaluation": EVALUATION_NAME,
        "evaluation_report": "Report 03",
        "dataset_version": "v1.0",
        "created_at_utc": utc_now(),
        "last_updated_at_utc": utc_now(),
        "run_status": "not_started",

        "benchmark": {
            "file": str(BENCHMARK_PATH).replace("\\", "/"),
            "sha256": benchmark_hash,
            "version": "Golden Benchmark v1.0",
            "question_count": len(questions),
            "answerable_count": EXPECTED_ANSWERABLE_COUNT,
            "unanswerable_count": EXPECTED_UNANSWERABLE_COUNT,
        },

        "production_configuration": {
            "retrieval_function": (
                "app.services.rag.vector_store.query_similar_chunks"
            ),
            "retrieval_top_k": TOP_K,
            "generation_function": (
                "app.services.llm_service.generate_research"
            ),
            "prompt_source": (
                "Production generate_research() and "
                "build_research_prompt()"
            ),
            "provider_requested": PROVIDER,
            "model_expected": EXPECTED_MODEL,
            "model_configured": settings.groq_model,
            "temperature": GENERATION_TEMPERATURE,
            "max_tokens": GENERATION_MAX_TOKENS,
            "timeout_seconds": settings.llm_timeout_seconds,
            "generation_strategy": (
                "Sequential; one attempt per question; "
                "no automatic retries."
            ),
        },

        "corpus_snapshot": {
            "collection": "indian_constitution",
            "indexed_chunks": 75,
            "unique_articles": 48,
            "embedding_model": "intfloat/multilingual-e5-small",
            "embedding_dimension": 384,
            "source_document_version": "As on 10th September, 2026",

            "chunking_strategy": {
                "article_31a": (
                    "Split using legal clause hierarchy, "
                    "including subclauses."
                ),
                "article_51a": (
                    "Split into individual constitutional duties "
                    "with introductory context."
                ),
                "other_articles": (
                    "Split at legal clause boundaries and pack "
                    "legal units within the configured chunk size."
                ),
                "configured_chunk_size": 1200,
                "configured_overlap": 180,
                "implementation_note": (
                    "The current pack_legal_units implementation "
                    "does not apply overlap despite the public "
                    "chunk_article overlap parameter."
                ),
            },

            "note": (
                "Corpus details are recorded from the previously "
                "verified baseline. This runner does not rebuild "
                "or modify the corpus."
            ),
        },

        "results": [],
    }


# ============================================================
# RECOVERY 1: VERIFIED ORIGINAL RUNNER-ONLY FAILURES
# ============================================================

def recover_verified_runner_failures(questions, benchmark_hash):
    """
    Preserve the original coroutine-unpacking failures.

    This operation makes no retrieval or LLM calls.
    """

    if not OUTPUT_PATH.exists():
        raise FileNotFoundError(
            f"No dataset found at {OUTPUT_PATH}."
        )

    dataset = json.loads(
        OUTPUT_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(dataset, dict):
        raise ValueError("Existing dataset is not a JSON object.")

    if dataset.get("benchmark", {}).get("sha256") != benchmark_hash:
        raise ValueError("Benchmark hash mismatch. Recovery refused.")

    if dataset.get("run_status") != "completed_with_failures":
        raise ValueError(
            "Recovery refused: dataset status is not "
            "'completed_with_failures'."
        )

    if "preflight_runner_failures" in dataset:
        raise ValueError(
            "Recovery evidence already exists. Refusing to overwrite it."
        )

    records = dataset.get("results")

    if not isinstance(records, list):
        raise ValueError("Dataset results must be a list.")

    expected_ids = {
        question["question_id"] for question in questions
    }

    actual_ids = [
        record.get("question_id")
        for record in records
        if isinstance(record, dict)
    ]

    if len(records) != EXPECTED_QUESTION_COUNT:
        raise ValueError(
            "Recovery requires exactly 50 original result records."
        )

    if len(actual_ids) != len(set(actual_ids)):
        raise ValueError("Duplicate result IDs. Recovery refused.")

    if set(actual_ids) != expected_ids:
        raise ValueError(
            "Result IDs do not exactly match the frozen benchmark."
        )

    for record in records:
        if record.get("status") != "failed":
            raise ValueError(
                f"{record.get('question_id')}: unexpected status."
            )

        if record.get("error") != EXPECTED_RUNNER_ERROR:
            raise ValueError(
                f"{record.get('question_id')}: error does not match "
                "the verified coroutine runner failure."
            )

        for field in (
            "generated_answer",
            "provider_returned",
            "model_returned",
            "model_matches_expected",
        ):
            if record.get(field) is not None:
                raise ValueError(
                    f"{record.get('question_id')}: {field} exists. "
                    "Recovery refused."
                )

        if not isinstance(record.get("retrieved_contexts"), list):
            raise ValueError(
                "Retrieved context field is invalid. Recovery refused."
            )

    dataset["preflight_runner_failures"] = {
        "classification": "runner_integration_failure",
        "reason": (
            "The original synchronous runner called the asynchronous "
            "production generate_research function without awaiting it. "
            "The coroutine body did not execute."
        ),
        "generation_api_calls_made": 0,
        "recovered_at_utc": utc_now(),
        "record_count": len(records),
        "status_counts": dict(
            Counter(record["status"] for record in records)
        ),
        "records": records,
    }

    dataset["results"] = []
    dataset["run_status"] = "not_started"

    dataset["summary"] = {
        "benchmark_questions": len(questions),
        "recorded_attempts": 0,
        "successful_generations": 0,
        "failed_generations": 0,
        "interrupted_or_uncertain_attempts": 0,
        "questions_not_attempted": len(questions),
        "generation_completion_rate": 0.0,
        "note": (
            "Original runner-only failures are preserved under "
            "preflight_runner_failures. No generation requests "
            "were made by those failed coroutine calls."
        ),
    }

    dataset["last_updated_at_utc"] = utc_now()
    save_dataset(dataset)

    print("\n========== RECOVERY COMPLETE ==========")
    print("Preserved diagnostic records:", len(records))
    print("Generated answers in failed records: 0")
    print("Generation API calls in failed run: 0")
    print("Active result records:", len(dataset["results"]))
    print("Questions ready for corrected run:", len(questions))
    print("Run status:", dataset["run_status"])
    print("No retrieval or generation calls were made.")
    print("=======================================\n")


# ============================================================
# RECOVERY 2: VERIFIED GROQ RATE-LIMIT FAILURES
# ============================================================

def prepare_rate_limit_recovery(questions, benchmark_hash):
    """
    Preserve the first completed generation attempt.

    Six successful generations remain active and protected.
    Only the 44 confirmed HTTP 429 failures become eligible
    for one new generation attempt.

    This operation makes no retrieval or LLM calls.
    """

    if not OUTPUT_PATH.exists():
        raise FileNotFoundError(
            f"No dataset found at {OUTPUT_PATH}."
        )

    dataset = json.loads(
        OUTPUT_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(dataset, dict):
        raise ValueError("Existing dataset is not a JSON object.")

    if dataset.get("benchmark", {}).get("sha256") != benchmark_hash:
        raise ValueError("Benchmark hash mismatch. Recovery refused.")

    if dataset.get("run_status") != "completed_with_failures":
        raise ValueError(
            "Expected completed_with_failures status. Recovery refused."
        )

    if "generation_attempt_history" in dataset:
        raise ValueError(
            "A generation recovery history already exists. "
            "Refusing to prepare another recovery."
        )

    records = dataset.get("results")

    if not isinstance(records, list):
        raise ValueError("Dataset results must be a list.")

    expected_ids = {
        question["question_id"] for question in questions
    }

    record_ids = [
        record.get("question_id")
        for record in records
        if isinstance(record, dict)
    ]

    if len(records) != EXPECTED_QUESTION_COUNT:
        raise ValueError("Expected exactly 50 first-run records.")

    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Duplicate IDs detected. Recovery refused.")

    if set(record_ids) != expected_ids:
        raise ValueError("Question IDs do not match the benchmark.")

    successes = []
    rate_limit_failures = []
    other_failures = []

    for record in records:
        status = record.get("status")

        if status == "success":
            if (
                not isinstance(record.get("generated_answer"), str)
                or not record["generated_answer"].strip()
            ):
                raise ValueError(
                    f"{record['question_id']}: successful answer missing."
                )

            if record.get("provider_returned") != PROVIDER:
                raise ValueError(
                    f"{record['question_id']}: unexpected provider."
                )

            if record.get("model_returned") != EXPECTED_MODEL:
                raise ValueError(
                    f"{record['question_id']}: unexpected model."
                )

            if record.get("model_matches_expected") is not True:
                raise ValueError(
                    f"{record['question_id']}: model match not verified."
                )

            successes.append(record)

        elif status == "failed":
            error = record.get("error", "")

            if is_groq_rate_limit_error(error):
                rate_limit_failures.append(record)
            else:
                other_failures.append(record)

        else:
            raise ValueError(
                f"{record.get('question_id')}: unexpected status "
                f"{status!r}. Recovery refused."
            )

    if len(successes) != 6:
        raise ValueError(
            f"Expected exactly 6 verified successes; found {len(successes)}."
        )

    if len(rate_limit_failures) != 44:
        raise ValueError(
            "Expected exactly 44 confirmed rate-limit failures; "
            f"found {len(rate_limit_failures)}."
        )

    if other_failures:
        raise ValueError(
            "Non-rate-limit failures detected. Recovery refused."
        )

    # Preserve the complete original generation attempt.
    original_records = copy.deepcopy(records)

    dataset["generation_attempt_history"] = [
        {
            "attempt_number": 1,
            "classification": "initial_generation_attempt",
            "preserved_at_utc": utc_now(),
            "record_count": len(original_records),
            "successful_generations": len(successes),
            "rate_limit_failures": len(rate_limit_failures),
            "other_failures": len(other_failures),
            "records": original_records,
        }
    ]

    # Keep the six successful records active.
    # The 44 failed records remain preserved in attempt history.
    dataset["results"] = copy.deepcopy(successes)

    dataset["rate_limit_recovery"] = {
        "status": "prepared",
        "prepared_at_utc": utc_now(),
        "reason": (
            "The first generation attempt encountered Groq HTTP 429 "
            "tokens-per-minute rate limits."
        ),
        "original_attempt_count": 50,
        "preserved_success_count": 6,
        "eligible_failed_count": 44,
        "protected_success_ids": [
            record["question_id"] for record in successes
        ],
        "eligible_retry_ids": [
            record["question_id"] for record in rate_limit_failures
        ],
        "retry_policy": (
            "One controlled second attempt for each confirmed rate-limit "
            "failure. No automatic retries. Stop immediately on another "
            "HTTP 429."
        ),
        "request_interval_seconds": RATE_LIMIT_DELAY_SECONDS,
    }

    dataset["run_status"] = "in_progress"
    dataset["last_updated_at_utc"] = utc_now()

    dataset["summary"] = {
        "benchmark_questions": len(questions),
        "recorded_attempts": len(successes),
        "successful_generations": len(successes),
        "failed_generations": 0,
        "interrupted_or_uncertain_attempts": 0,
        "questions_not_attempted": len(questions) - len(successes),
        "generation_completion_rate": round(
            len(successes) / len(questions), 4
        ),
        "note": (
            "Six original successful generations are retained. "
            "Forty-four verified rate-limit failures are preserved "
            "in generation_attempt_history and are eligible for "
            "one controlled second attempt."
        ),
    }

    save_dataset(dataset)

    print("\n========== RATE-LIMIT RECOVERY PREPARED ==========")
    print("Original attempt records preserved:", len(original_records))
    print("Original successful answers protected:", len(successes))
    print("Confirmed rate-limit failures:", len(rate_limit_failures))
    print("Other failures:", len(other_failures))
    print("Active result records:", len(dataset["results"]))
    print("Eligible questions for second attempt:", len(rate_limit_failures))
    print("Generation API calls made: 0")
    print("Retrieval calls made: 0")
    print("Run status:", dataset["run_status"])
    print("Dataset:", OUTPUT_PATH.resolve())
    print("==================================================\n")


# ============================================================
# EXISTING DATASET VALIDATION
# ============================================================

def validate_resume_dataset(dataset, benchmark_hash, questions):
    if not isinstance(dataset, dict):
        raise ValueError(
            "Existing generation dataset is not a JSON object."
        )

    if dataset.get("benchmark", {}).get("sha256") != benchmark_hash:
        raise ValueError(
            "Benchmark hash differs from the existing dataset."
        )

    config = dataset.get("production_configuration", {})

    if config.get("retrieval_top_k") != TOP_K:
        raise ValueError("Existing dataset uses a different retrieval top-k.")

    if config.get("provider_requested") != PROVIDER:
        raise ValueError("Existing dataset uses a different provider.")

    if config.get("model_expected") != EXPECTED_MODEL:
        raise ValueError("Existing dataset uses a different expected model.")

    results = dataset.get("results")

    if not isinstance(results, list):
        raise ValueError("Existing dataset results must be a list.")

    expected_ids = {
        item["question_id"] for item in questions
    }

    existing_ids = []

    for item in results:
        if not isinstance(item, dict):
            raise ValueError("Existing results contain an invalid record.")

        question_id = item.get("question_id")

        if not isinstance(question_id, str):
            raise ValueError("Existing result has an invalid question ID.")

        existing_ids.append(question_id)

    if len(existing_ids) != len(set(existing_ids)):
        raise ValueError("Existing dataset contains duplicate question IDs.")

    unexpected = set(existing_ids) - expected_ids

    if unexpected:
        raise ValueError(
            f"Unexpected question IDs: {sorted(unexpected)}"
        )

    if dataset.get("run_status") == "completed":
        raise ValueError(
            "Dataset is already completed. No further requests permitted."
        )

    recovery = dataset.get("rate_limit_recovery")

    if recovery:
        if recovery.get("status") not in (
            "prepared",
            "in_progress",
            "stopped_after_rate_limit",
        ):
            raise ValueError("Invalid rate-limit recovery state.")

        protected_ids = set(recovery.get("protected_success_ids", []))
        active_success_ids = {
            item["question_id"]
            for item in results
            if item.get("status") == "success"
        }

        if not protected_ids.issubset(active_success_ids):
            raise ValueError(
                "A protected successful answer is missing or modified. "
                "Resume refused."
            )


# ============================================================
# RESULT RECORD
# ============================================================

def create_result_record(question):
    return {
        "question_id": question["question_id"],
        "category": question["category"],
        "question": question["question"],
        "expected_answerability": question["expected_answerability"],
        "expected_answer": question["expected_answer"],
        "expected_references": question["expected_references"],
        "evaluation_notes": question.get("evaluation_notes", []),
        "retrieval_top_k": TOP_K,
        "retrieved_contexts": [],
        "generated_answer": None,
        "provider_returned": None,
        "model_returned": None,
        "model_matches_expected": None,
        "generation_started_at_utc": utc_now(),
        "generation_completed_at_utc": None,
        "generation_duration_seconds": None,
        "status": "in_progress",
        "error": None,
        "legal_review": {
            "review_status": "pending",
            "claim_classifications": [],
            "legal_correctness": "not_reviewed",
            "article_clause_correctness": "not_reviewed",
            "citation_verification": "not_reviewed",
            "unsupported_claims": "not_reviewed",
            "verified_hallucinations": "not_reviewed",
            "abstention_correctness": "not_reviewed",
            "reviewer_notes": "",
        },
    }


# ============================================================
# SUMMARY AND STATUS
# ============================================================

def update_dataset_summary(dataset, questions):
    results = dataset["results"]

    successful = sum(
        item.get("status") == "success" for item in results
    )

    failed = sum(
        item.get("status") == "failed" for item in results
    )

    interrupted = sum(
        item.get("status") == "in_progress" for item in results
    )

    recorded = len(results)
    all_recorded = recorded == len(questions)

    if all_recorded and successful == len(questions):
        dataset["run_status"] = "completed"
    elif all_recorded and interrupted:
        dataset["run_status"] = "interrupted"
    elif all_recorded:
        dataset["run_status"] = "completed_with_failures"
    else:
        dataset["run_status"] = "in_progress"

    dataset["last_updated_at_utc"] = utc_now()

    dataset["summary"] = {
        "benchmark_questions": len(questions),
        "recorded_attempts": recorded,
        "successful_generations": successful,
        "failed_generations": failed,
        "interrupted_or_uncertain_attempts": interrupted,
        "questions_not_attempted": len(questions) - recorded,
        "generation_completion_rate": round(
            successful / len(questions), 4
        ),
        "note": (
            "Generation completion is not legal correctness, "
            "citation correctness, faithfulness, or hallucination rate."
        ),
    }


# ============================================================
# ASYNCHRONOUS GENERATION RUNNER
# ============================================================

async def run_generation(questions, dataset, settings):
    api_key = settings.groq_api_key

    recovery = dataset.get("rate_limit_recovery")
    controlled_recovery = bool(recovery)

    attempted_ids = {
        item["question_id"] for item in dataset["results"]
    }

    pending = [
        question for question in questions
        if question["question_id"] not in attempted_ids
    ]

    successful_existing = sum(
        item.get("status") == "success"
        for item in dataset["results"]
    )

    failed_existing = sum(
        item.get("status") == "failed"
        for item in dataset["results"]
    )

    interrupted_existing = sum(
        item.get("status") == "in_progress"
        for item in dataset["results"]
    )

    print("\n========== GENERATION PLAN ==========")
    print("Already successful:", successful_existing)
    print("Already failed:", failed_existing)
    print("Interrupted/uncertain:", interrupted_existing)
    print("New questions to attempt:", len(pending))
    print("Maximum new generation requests:", len(pending))
    print("Automatic retries: DISABLED")

    if controlled_recovery:
        print("Mode: CONTROLLED RATE-LIMIT RECOVERY")
        print("Request interval:", RATE_LIMIT_DELAY_SECONDS, "seconds")
        print("Protected original successes:", successful_existing)

    print("=====================================\n")

    if interrupted_existing:
        print(
            "WARNING: Existing in-progress records may represent "
            "requests whose outcome is unknown. They will NOT be retried."
        )

    if not pending:
        print("No unattempted questions remain. No requests will be made.")
        update_dataset_summary(dataset, questions)
        save_dataset(dataset)
        return

    if controlled_recovery and recovery.get("status") == "prepared":
        recovery["status"] = "in_progress"
        recovery["started_at_utc"] = utc_now()
        save_dataset(dataset)

    stop_after_rate_limit = False

    for index, question in enumerate(pending, start=1):
        question_id = question["question_id"]
        query = question["question"]

        # Wait between calls only during the approved second attempt.
        # Never sleep before the first request.
        if controlled_recovery and index > 1:
            print(
                f"\nWaiting {RATE_LIMIT_DELAY_SECONDS} seconds "
                "before the next Groq request...",
                flush=True,
            )
            await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)

        print(
            f"\n[{index}/{len(pending)}] "
            f"{question_id}: {query[:110]}",
            flush=True,
        )

        result = create_result_record(question)

        # Persist before retrieval or generation.
        dataset["results"].append(result)
        update_dataset_summary(dataset, questions)
        save_dataset(dataset)

        started = time.perf_counter()

        try:
            # Production retrieval remains unchanged.
            retrieved_chunks = query_similar_chunks(
                query,
                n_results=TOP_K,
            )

            if not isinstance(retrieved_chunks, list):
                raise TypeError(
                    "Production retrieval did not return a list."
                )

            if len(retrieved_chunks) > TOP_K:
                raise ValueError(
                    f"Production retrieval returned {len(retrieved_chunks)} "
                    f"chunks, exceeding top-k={TOP_K}."
                )

            result["retrieved_contexts"] = retrieved_chunks
            save_dataset(dataset)

            # Await the actual asynchronous production function.
            generation_result = await generate_research(
                query,
                settings,
                provider=PROVIDER,
                context=retrieved_chunks,
            )

            if (
                not isinstance(generation_result, tuple)
                or len(generation_result) != 3
            ):
                raise TypeError(
                    "Production generation must return "
                    "(answer, model, provider)."
                )

            answer, model, selected_provider = generation_result

            if not isinstance(answer, str):
                raise TypeError(
                    "Production generation returned a non-string answer."
                )

            if not answer.strip():
                raise ValueError(
                    "Production generation returned an empty answer."
                )

            result["generated_answer"] = answer
            result["model_returned"] = model
            result["provider_returned"] = selected_provider
            result["model_matches_expected"] = (
                model == EXPECTED_MODEL
            )
            result["status"] = "success"

            print(
                "    SUCCESS"
                f" | provider={selected_provider}"
                f" | model={model}"
                f" | model_match={result['model_matches_expected']}"
                f" | retrieved={len(retrieved_chunks)}",
                flush=True,
            )

            if selected_provider != PROVIDER:
                print(
                    "    WARNING: Returned provider differs from requested."
                )

            if model != EXPECTED_MODEL:
                print(
                    "    WARNING: Returned model differs from expected."
                )

        except Exception as error:
            result["status"] = "failed"
            result["error"] = safe_error_message(error, api_key)

            print(
                f"    FAILED | {result['error']}",
                flush=True,
            )

            if (
                controlled_recovery
                and is_groq_rate_limit_error(result["error"])
            ):
                stop_after_rate_limit = True

                recovery["status"] = "stopped_after_rate_limit"
                recovery["stopped_at_utc"] = utc_now()
                recovery["stop_reason"] = (
                    "A further Groq HTTP 429 rate-limit response "
                    "occurred during the controlled second attempt. "
                    "The runner stopped immediately; no automatic "
                    "retry was performed."
                )

                print(
                    "    RATE LIMIT DETECTED. "
                    "Stopping the recovery run immediately.",
                    flush=True,
                )

        finally:
            result["generation_completed_at_utc"] = utc_now()
            result["generation_duration_seconds"] = round(
                time.perf_counter() - started,
                3,
            )

            update_dataset_summary(dataset, questions)
            save_dataset(dataset)

        successful = sum(
            item.get("status") == "success"
            for item in dataset["results"]
        )

        failed = sum(
            item.get("status") == "failed"
            for item in dataset["results"]
        )

        print(
            f"    Saved progress | successful={successful} | failed={failed}",
            flush=True,
        )

        if stop_after_rate_limit:
            print(
                "\nRecovery stopped safely. Remaining questions "
                "were not attempted.",
                flush=True,
            )
            break

    # Restore original benchmark ordering.
    order = {
        question["question_id"]: index
        for index, question in enumerate(questions)
    }

    dataset["results"].sort(
        key=lambda item: order.get(item["question_id"], 10**9)
    )

    if controlled_recovery and not stop_after_rate_limit:
        recovery["status"] = (
            "completed"
            if len(dataset["results"]) == len(questions)
            else "in_progress"
        )
        recovery["last_updated_at_utc"] = utc_now()

    update_dataset_summary(dataset, questions)
    save_dataset(dataset)

    print("\n========== GENERATION SUMMARY ==========")

    summary = dataset["summary"]

    print("Benchmark questions:", summary["benchmark_questions"])
    print("Recorded active results:", summary["recorded_attempts"])
    print("Successful generations:", summary["successful_generations"])
    print("Failed generations:", summary["failed_generations"])
    print(
        "Interrupted/uncertain attempts:",
        summary["interrupted_or_uncertain_attempts"],
    )
    print("Questions not attempted:", summary["questions_not_attempted"])
    print("Run status:", dataset["run_status"])

    if controlled_recovery:
        print("Recovery status:", recovery["status"])

    print("Dataset:", OUTPUT_PATH.resolve())

    print(
        "\nNo legal correctness, citation correctness, "
        "faithfulness, or hallucination score has been inferred."
    )


# ============================================================
# PREFLIGHT
# ============================================================

def validate_production_configuration(settings):
    if not inspect.iscoroutinefunction(generate_research):
        raise RuntimeError(
            "Production generate_research is not asynchronous "
            "as expected. No generation requests made."
        )

    if not settings.groq_api_key:
        raise RuntimeError(
            "Groq API key is not configured. No requests made."
        )

    if not settings.groq_model:
        raise RuntimeError(
            "Groq model is not configured. No requests made."
        )

    if settings.groq_model != EXPECTED_MODEL:
        raise RuntimeError(
            f"Expected model {EXPECTED_MODEL!r}; "
            f"found {settings.groq_model!r}. No requests made."
        )

    if settings.llm_timeout_seconds <= 0:
        raise RuntimeError("Invalid LLM timeout configuration.")


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Ethical Kranti AI Report 03: "
            "single production answer-generation dataset."
        )
    )

    mode = parser.add_mutually_exclusive_group(required=True)

    mode.add_argument(
        "--run",
        action="store_true",
        help="Start a new dataset. Refuses if output already exists.",
    )

    mode.add_argument(
        "--resume",
        action="store_true",
        help=(
            "Attempt only questions with no recorded active attempt. "
            "Previously attempted questions are never retried."
        ),
    )

    mode.add_argument(
        "--recover-verified-runner-failures",
        action="store_true",
        help=(
            "Preserve verified coroutine runner failures and reset "
            "active results without making API calls."
        ),
    )

    mode.add_argument(
        "--prepare-rate-limit-recovery",
        action="store_true",
        help=(
            "Preserve the first generation attempt, protect its six "
            "successful answers, and prepare only confirmed 429 "
            "failures for a controlled second attempt. No API calls."
        ),
    )

    args = parser.parse_args()

    questions = load_benchmark()
    benchmark_hash = sha256_file(BENCHMARK_PATH)

    if args.recover_verified_runner_failures:
        recover_verified_runner_failures(
            questions,
            benchmark_hash,
        )
        return

    if args.prepare_rate_limit_recovery:
        prepare_rate_limit_recovery(
            questions,
            benchmark_hash,
        )
        return

    if not inspect.iscoroutinefunction(generate_research):
        raise RuntimeError(
            "generate_research is not asynchronous. "
            "No generation requests made."
        )

    settings = get_settings()
    validate_production_configuration(settings)

    if args.run:
        if OUTPUT_PATH.exists():
            raise FileExistsError(
                f"{OUTPUT_PATH} already exists. "
                "Refusing to overwrite the dataset."
            )

        dataset = create_initial_dataset(
            questions,
            benchmark_hash,
            settings,
        )

        save_dataset(dataset)

    else:
        if not OUTPUT_PATH.exists():
            raise FileNotFoundError(
                f"No existing dataset found at {OUTPUT_PATH}. "
                "Use --run for the first generation run."
            )

        dataset = json.loads(
            OUTPUT_PATH.read_text(encoding="utf-8")
        )

        validate_resume_dataset(
            dataset,
            benchmark_hash,
            questions,
        )

    print("\n========== REPORT 03 PREFLIGHT ==========")
    print("Project:", PROJECT_NAME)
    print("Evaluation:", EVALUATION_NAME)
    print("Benchmark:", BENCHMARK_PATH)
    print("Benchmark SHA-256:", benchmark_hash)
    print("Benchmark questions:", len(questions))
    print("Answerable:", EXPECTED_ANSWERABLE_COUNT)
    print("Unanswerable:", EXPECTED_UNANSWERABLE_COUNT)
    print("Provider:", PROVIDER)
    print("Model:", settings.groq_model)
    print("API key configured:", True)
    print("Retrieval top-k:", TOP_K)
    print("Temperature:", GENERATION_TEMPERATURE)
    print("Maximum tokens:", GENERATION_MAX_TOKENS)
    print("Timeout:", settings.llm_timeout_seconds)
    print("Async generation function:", True)
    print("Output:", OUTPUT_PATH)
    print("Mode:", "FIRST RUN" if args.run else "RESUME")
    print("=========================================\n")

    asyncio.run(
        run_generation(
            questions,
            dataset,
            settings,
        )
    )


if __name__ == "__main__":
    try:
        main()

    except Exception as error:
        print(
            f"\nSTOPPED: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        sys.exit(1)
