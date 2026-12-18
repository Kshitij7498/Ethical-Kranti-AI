from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import AsyncOpenAI
from ragas.embeddings import HuggingFaceEmbeddings
from ragas.llms import llm_factory
from ragas.metrics.collections import (
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)


# ============================================================
# PATHS AND CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
EVALUATION_DIR = BASE_DIR / "evaluation"

INPUT_FILE = EVALUATION_DIR / "answer_generation_results_v1.json"
BENCHMARK_FILE = EVALUATION_DIR / "benchmark_questions.expanded.json"
LOCK_FILE = EVALUATION_DIR / "report04_environment_lock.txt"
OUTPUT_FILE = EVALUATION_DIR / "ragas_evaluation_results_v1.json"

ENV_FILE = BASE_DIR / ".env"

JUDGE_PROVIDER = "Groq"
JUDGE_MODEL = "qwen/qwen3.8-27b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

ANSWER_GENERATOR_PROVIDER = "Groq"
ANSWER_GENERATOR_MODEL = "openai/gpt-oss-120b"

EMBEDDING_MODEL = "intfloat/multilingual-e5-small"

EXPECTED_BENCHMARK_SHA256 = (
    "298a1a11e83bf09419d1e1f32b1ec8573849e31931d81ccaed16467672233636"
)

REQUEST_DELAY_SECONDS = float(
    os.getenv("REPORT04_REQUEST_DELAY_SECONDS", "2.0")
)

MAX_RATE_LIMIT_RETRIES = 2

METRIC_NAMES = [
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
]


# ============================================================
# GENERAL UTILITIES
# ============================================================

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


def save_json(data: dict[str, Any]) -> None:
    data["last_updated_at_utc"] = utc_now()

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )


def parse_answerability(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    normalized = str(value).strip().lower()

    if normalized in {"answerable", "true", "yes", "1"}:
        return True

    if normalized in {"unanswerable", "false", "no", "0"}:
        return False

    raise ValueError(
        f"Unrecognized expected_answerability value: {value!r}"
    )


def extract_contexts(record: dict[str, Any]) -> list[str]:
    contexts = record.get("retrieved_contexts") or []
    output = []

    for context in contexts:
        if isinstance(context, str):
            text = context.strip()
        elif isinstance(context, dict):
            text = str(context.get("text", "")).strip()
        else:
            text = ""

        if text:
            output.append(text)

    return output


def metric_result_to_dict(result: Any) -> dict[str, Any]:
    value = getattr(result, "value", None)
    reason = getattr(result, "reason", None)

    if value is not None:
        value = float(value)

        if not (0.0 <= value <= 1.0):
            raise ValueError(
                f"Metric returned an out-of-range score: {value}"
            )

    return {
        "status": "scored",
        "value": value,
        "reason": reason,
        "evaluated_at_utc": utc_now(),
    }


def is_rate_limit_error(exc: Exception) -> bool:
    message = str(exc).lower()

    indicators = [
        "429",
        "rate limit",
        "rate_limit",
        "tokens per minute",
        "requests per minute",
        "too many requests",
    ]

    return any(item in message for item in indicators)


# ============================================================
# INPUT VALIDATION
# ============================================================

def validate_input_files() -> tuple[list[dict[str, Any]], str, str]:
    required_files = [
        INPUT_FILE,
        BENCHMARK_FILE,
        LOCK_FILE,
    ]

    for path in required_files:
        if not path.is_file():
            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

    benchmark_hash = sha256_file(BENCHMARK_FILE)

    if benchmark_hash != EXPECTED_BENCHMARK_SHA256:
        raise ValueError(
            "Frozen benchmark SHA-256 does not match the approved "
            "Golden Benchmark v1.0. Evaluation stopped."
        )

    input_hash = sha256_file(INPUT_FILE)

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    records = payload.get("results")

    if not isinstance(records, list):
        raise ValueError(
            "Generation dataset does not contain the expected results list."
        )

    recorded_benchmark_hash = (
        payload.get("benchmark", {}).get("sha256")
    )

    if recorded_benchmark_hash != benchmark_hash:
        raise ValueError(
            "The benchmark hash recorded in the generation dataset "
            "does not match the frozen benchmark file."
        )

    if payload.get("run_status") != "completed":
        raise ValueError(
            "Generation dataset is not marked completed. "
            f"Current status: {payload.get('run_status')!r}"
        )

    if len(records) != 50:
        raise ValueError(
            f"Expected 50 generation records; found {len(records)}."
        )

    question_ids = [
        record.get("question_id")
        for record in records
    ]

    if len(set(question_ids)) != 50 or None in question_ids:
        raise ValueError(
            "Question IDs are missing or duplicated."
        )

    answerable_count = 0
    unanswerable_count = 0
    context_record_count = 0

    for record in records:
        if record.get("status") != "success":
            raise ValueError(
                f"Generation was not successful for "
                f"{record.get('question_id')}: "
                f"{record.get('status')}"
            )

        if not str(record.get("generated_answer", "")).strip():
            raise ValueError(
                f"Generated answer is empty for "
                f"{record.get('question_id')}."
            )

        if (
            record.get("provider_returned", "").lower()
            != ANSWER_GENERATOR_PROVIDER.lower()
        ):
            raise ValueError(
                f"Unexpected generation provider for "
                f"{record.get('question_id')}."
            )

        if (
            record.get("model_returned")
            != ANSWER_GENERATOR_MODEL
        ):
            raise ValueError(
                f"Unexpected generation model for "
                f"{record.get('question_id')}."
            )

        answerable = parse_answerability(
            record.get("expected_answerability")
        )

        if answerable:
            answerable_count += 1
        else:
            unanswerable_count += 1

        if extract_contexts(record):
            context_record_count += 1

    if answerable_count != 43 or unanswerable_count != 7:
        raise ValueError(
            "Unexpected answerability distribution: "
            f"{answerable_count} answerable, "
            f"{unanswerable_count} unanswerable."
        )

    if context_record_count != 49:
        raise ValueError(
            "Expected exactly 49 records with retrieved contexts; "
            f"found {context_record_count}."
        )

    print("\nINPUT VALIDATION PASSED")
    print(f"Generation records: {len(records)}")
    print(f"Answerable: {answerable_count}")
    print(f"Unanswerable: {unanswerable_count}")
    print(f"Records with contexts: {context_record_count}")
    print(f"Generation dataset SHA-256: {input_hash}")
    print(f"Benchmark SHA-256: {benchmark_hash}")

    return records, input_hash, benchmark_hash


# ============================================================
# RESULT FILE AND RESUME SUPPORT
# ============================================================

def initialize_or_resume(
    records: list[dict[str, Any]],
    input_hash: str,
    benchmark_hash: str,
    lock_hash: str,
) -> dict[str, Any]:

    if OUTPUT_FILE.exists():
        with OUTPUT_FILE.open("r", encoding="utf-8") as file:
            existing = json.load(file)

        if existing.get("input_dataset_sha256") != input_hash:
            raise ValueError(
                "Existing results were created from a different "
                "generation dataset. Refusing to mix evaluations."
            )

        if existing.get("benchmark_sha256") != benchmark_hash:
            raise ValueError(
                "Existing results use a different benchmark."
            )

        if existing.get("judge_model") != JUDGE_MODEL:
            raise ValueError(
                "Existing results use a different judge model."
            )

        if existing.get("embedding_model") != EMBEDDING_MODEL:
            raise ValueError(
                "Existing results use a different embedding model."
            )

        existing_ids = {
            item.get("question_id")
            for item in existing.get("records", [])
        }

        expected_ids = {
            item.get("question_id")
            for item in records
        }

        if existing_ids != expected_ids:
            raise ValueError(
                "Existing result question IDs do not match "
                "the frozen generation dataset."
            )

        print("\nRESUMING EXISTING EVALUATION")
        return existing

    result = {
        "report": "Report 04 — RAGAS Evaluation",
        "evaluation_version": "1.0",
        "created_at_utc": utc_now(),
        "last_updated_at_utc": utc_now(),

        "judge_provider": JUDGE_PROVIDER,
        "judge_model": JUDGE_MODEL,

        "answer_generator_provider": ANSWER_GENERATOR_PROVIDER,
        "answer_generator_model": ANSWER_GENERATOR_MODEL,

        "embedding_model": EMBEDDING_MODEL,
        "ragas_version": "0.4.4",

        "input_dataset": str(INPUT_FILE.relative_to(BASE_DIR)),
        "input_dataset_sha256": input_hash,

        "benchmark": str(BENCHMARK_FILE.relative_to(BASE_DIR)),
        "benchmark_sha256": benchmark_hash,

        "environment_lock": str(LOCK_FILE.relative_to(BASE_DIR)),
        "environment_lock_sha256": lock_hash,

        "evaluation_method": (
            "RAGAS 0.4.4 collection metrics using sequential "
            "asynchronous per-record scoring."
        ),

        "metric_definitions": {
            "faithfulness": (
                "Measures whether claims in the generated answer "
                "are supported by retrieved contexts."
            ),
            "answer_relevancy": (
                "Measures relevance of the generated answer "
                "to the user's question."
            ),
            "context_precision": (
                "Reference-based assessment of the relevance "
                "and ranking of retrieved contexts."
            ),
            "context_recall": (
                "Reference-based assessment of how much relevant "
                "reference information is covered by retrieved contexts."
            ),
        },

        "records": [],
    }

    for record in records:
        answerable = parse_answerability(
            record["expected_answerability"]
        )

        contexts = extract_contexts(record)

        metric_results = {
            name: {
                "status": "pending",
                "value": None,
                "reason": None,
            }
            for name in METRIC_NAMES
        }

        if not contexts:
            metric_results["faithfulness"] = {
                "status": "skipped",
                "value": None,
                "reason": "No retrieved contexts available.",
            }

        if not answerable:
            for name in [
                "context_precision",
                "context_recall",
            ]:
                metric_results[name] = {
                    "status": "not_applicable",
                    "value": None,
                    "reason": (
                        "Unanswerable benchmark question has no "
                        "reference answer for reference-based scoring."
                    ),
                }

        elif not contexts:
            for name in [
                "context_precision",
                "context_recall",
            ]:
                metric_results[name] = {
                    "status": "skipped",
                    "value": None,
                    "reason": "No retrieved contexts available.",
                }

        result["records"].append({
            "question_id": record["question_id"],
            "category": record.get("category"),
            "expected_answerability": (
                "answerable" if answerable else "unanswerable"
            ),
            "question": record["question"],
            "generated_answer": record["generated_answer"],
            "reference_answer": (
                record.get("expected_answer")
                if answerable else None
            ),
            "retrieved_context_count": len(contexts),
            "metrics": metric_results,
        })

    save_json(result)
    return result


# ============================================================
# RAGAS EVALUATION
# ============================================================

async def score_metric(
    metric: Any,
    metric_name: str,
    question: str,
    answer: str,
    reference: str | None,
    contexts: list[str],
) -> Any:

    if metric_name == "faithfulness":
        return await metric.ascore(
            user_input=question,
            response=answer,
            retrieved_contexts=contexts,
        )

    if metric_name == "answer_relevancy":
        return await metric.ascore(
            user_input=question,
            response=answer,
        )

    if metric_name == "context_precision":
        return await metric.ascore(
            user_input=question,
            reference=reference,
            retrieved_contexts=contexts,
        )

    if metric_name == "context_recall":
        return await metric.ascore(
            user_input=question,
            retrieved_contexts=contexts,
            reference=reference,
        )

    raise ValueError(f"Unknown metric: {metric_name}")


async def run_evaluation() -> None:
    load_dotenv(ENV_FILE)

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise EnvironmentError(
            "GROQ_API_KEY was not found. "
            "Check the backend-python .env file."
        )

    records, input_hash, benchmark_hash = (
        validate_input_files()
    )

    lock_hash = sha256_file(LOCK_FILE)

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=GROQ_BASE_URL,
        timeout=120.0,
        max_retries=2,
    )

    print("\nVERIFYING GROQ JUDGE MODEL")
    available_models = await client.models.list()

    available_model_ids = {
        item.id for item in available_models.data
    }

    if JUDGE_MODEL not in available_model_ids:
        print("\nREQUESTED MODEL WAS NOT FOUND.")
        print(f"Requested: {JUDGE_MODEL}")
        print("\nAvailable Qwen models returned by Groq:")

        for model_id in sorted(available_model_ids):
            if "qwen" in model_id.lower():
                print(f"  {model_id}")

        raise RuntimeError(
            "The configured RAGAS judge model is unavailable. "
            "No evaluation scores were generated."
        )

    print(f"Confirmed judge model: {JUDGE_MODEL}")

    print("\nINITIALIZING RAGAS JUDGE")
    judge_llm = llm_factory(
        model=JUDGE_MODEL,
        provider="openai",
        client=client,
        max_tokens=900,
        reasoning_effort="none",

    )

    print("INITIALIZING LOCAL EMBEDDING MODEL")
    embeddings = HuggingFaceEmbeddings(
        model=EMBEDDING_MODEL,
        device="cpu",
        normalize_embeddings=True,
        batch_size=16,
    )

    metrics = {
        "faithfulness": Faithfulness(llm=judge_llm),

        "answer_relevancy": AnswerRelevancy(
            llm=judge_llm,
            embeddings=embeddings,
        ),

        "context_precision": ContextPrecision(
            llm=judge_llm,
        ),

        "context_recall": ContextRecall(
            llm=judge_llm,
        ),
    }

    result_data = initialize_or_resume(
        records,
        input_hash,
        benchmark_hash,
        lock_hash,
    )

    result_data["judge_configuration"] = {
        "provider": JUDGE_PROVIDER,
        "model": JUDGE_MODEL,
        "max_output_tokens": 900,
        "reasoning_effort": "none",
    }

    save_json(result_data)

    result_by_id = {
        item["question_id"]: item
        for item in result_data["records"]
    }

    source_by_id = {
        item["question_id"]: item
        for item in records
    }

    total_scored = 0
    total_skipped = 0
    total_errors = 0

    print("\n" + "=" * 75)
    print("REPORT 04 — RAGAS EVALUATION")
    print("=" * 75)
    print(f"Judge: {JUDGE_MODEL}")
    print(f"Answer generator: {ANSWER_GENERATOR_MODEL}")
    print(f"Records: {len(records)}")
    print(f"Request delay: {REQUEST_DELAY_SECONDS} seconds")
    print("=" * 75)

    try:
        for metric_name in METRIC_NAMES:
            print(f"\n\nMETRIC: {metric_name.upper()}")
            print("-" * 75)

            for index, source_record in enumerate(records, start=1):
                question_id = source_record["question_id"]

                output_record = result_by_id[question_id]
                metric_output = output_record["metrics"][metric_name]

                if metric_output["status"] in {
                    "scored",
                    "skipped",
                    "not_applicable",
                }:
                    continue

                contexts = extract_contexts(source_record)

                answerable = parse_answerability(
                    source_record["expected_answerability"]
                )

                if metric_name == "faithfulness" and not contexts:
                    metric_output.update({
                        "status": "skipped",
                        "reason": "No retrieved contexts available.",
                    })
                    save_json(result_data)
                    total_skipped += 1
                    continue

                if metric_name in {
                    "context_precision",
                    "context_recall",
                }:
                    if not answerable:
                        metric_output.update({
                            "status": "not_applicable",
                            "reason": (
                                "No reference answer exists for "
                                "an unanswerable question."
                            ),
                        })
                        save_json(result_data)
                        total_skipped += 1
                        continue

                    if not contexts:
                        metric_output.update({
                            "status": "skipped",
                            "reason": (
                                "No retrieved contexts available."
                            ),
                        })
                        save_json(result_data)
                        total_skipped += 1
                        continue

                question = source_record["question"]
                answer = source_record["generated_answer"]

                reference = (
                    source_record.get("expected_answer")
                    if answerable else None
                )

                print(
                    f"[{index:02d}/50] "
                    f"{question_id} — evaluating..."
                )

                attempt = 0

                while True:
                    try:
                        metric_result = await score_metric(
                            metric=metrics[metric_name],
                            metric_name=metric_name,
                            question=question,
                            answer=answer,
                            reference=reference,
                            contexts=contexts,
                        )

                        metric_output.update(
                            metric_result_to_dict(metric_result)
                        )

                        total_scored += 1

                        print(
                            f"  SCORE: {metric_output['value']}"
                        )

                        save_json(result_data)
                        break

                    except Exception as exc:
                        attempt += 1

                        if (
                            is_rate_limit_error(exc)
                            and attempt <= MAX_RATE_LIMIT_RETRIES
                        ):
                            wait_seconds = 30 * attempt

                            print(
                                f"  Rate limit detected. "
                                f"Retry {attempt}/"
                                f"{MAX_RATE_LIMIT_RETRIES} "
                                f"after {wait_seconds}s."
                            )

                            await asyncio.sleep(wait_seconds)
                            continue

                        metric_output.update({
                            "status": "error",
                            "value": None,
                            "reason": (
                                f"{type(exc).__name__}: {str(exc)}"
                            ),
                            "failed_at_utc": utc_now(),
                        })

                        total_errors += 1
                        save_json(result_data)

                        print(
                            f"  ERROR: {type(exc).__name__}: {exc}"
                        )

                        if is_rate_limit_error(exc):
                            print(
                                "\nSTOPPING AFTER REPEATED RATE "
                                "LIMIT ERRORS. Completed results "
                                "have been saved. Rerun this script "
                                "later to resume."
                            )
                            return

                        break

                await asyncio.sleep(REQUEST_DELAY_SECONDS)

            save_json(result_data)

    finally:
        await client.close()

    # --------------------------------------------------------
    # FINAL COUNTS
    # --------------------------------------------------------

    status_counts = {}

    for metric_name in METRIC_NAMES:
        counts = {}

        for record in result_data["records"]:
            status = record["metrics"][metric_name]["status"]
            counts[status] = counts.get(status, 0) + 1

        status_counts[metric_name] = counts

    result_data["summary"] = {
        "total_questions": len(records),
        "metric_status_counts": status_counts,
        "scored_metric_instances": total_scored,
        "skipped_instances_during_this_run": total_skipped,
        "errors_during_this_run": total_errors,
        "evaluation_completed_at_utc": utc_now(),
    }

    save_json(result_data)

    print("\n" + "=" * 75)
    print("REPORT 04 RAGAS EVALUATION RUN FINISHED")
    print("=" * 75)

    for metric_name, counts in status_counts.items():
        print(f"\n{metric_name.upper()}")

        for status, count in sorted(counts.items()):
            print(f"  {status}: {count}")

    print(f"\nResults saved to:\n{OUTPUT_FILE}")
    print("\nNo answer generation or benchmark modification was performed.")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    try:
        asyncio.run(run_evaluation())

    except KeyboardInterrupt:
        print(
            "\nEvaluation interrupted. "
            "Previously saved scores are preserved."
        )
        sys.exit(130)

    except Exception as exc:
        print(
            f"\nREPORT 04 FAILED: {type(exc).__name__}: {exc}"
        )
        sys.exit(1)