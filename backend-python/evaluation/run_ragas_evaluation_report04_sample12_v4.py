from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Any

import httpx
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
# FAITHFULNESS STAGE DIAGNOSTICS
# ============================================================

class BatchedStageLoggedFaithfulness(Faithfulness):
    """Standard RAGAS Faithfulness with batched NLI verdict requests."""

    async def _create_statements(self, question: str, response: str):
        print("    [FAITHFULNESS STAGE 1/2] Statement generation started.")
        try:
            statements = await super()._create_statements(question, response)
            print(
                "    [FAITHFULNESS STAGE 1/2] Completed. "
                f"Statements generated: {len(statements)}"
            )
            return statements
        except Exception as exc:
            print(
                "    [FAITHFULNESS STAGE 1/2] FAILED: "
                f"{type(exc).__name__}: {exc}"
            )
            raise

    async def _create_verdicts(self, statements, context: str):
        total = len(statements)
        batch_size = FAITHFULNESS_NLI_BATCH_SIZE

        if total == 0:
            raise ValueError(
                "Faithfulness NLI received no statements to evaluate."
            )

        batch_count = (total + batch_size - 1) // batch_size
        combined_verdicts = []
        first_result = None

        print(
            "    [FAITHFULNESS STAGE 2/2] "
            f"Starting batched NLI evaluation: {total} statements, "
            f"{batch_count} batches, batch size {batch_size}."
        )

        for batch_index, start in enumerate(
            range(0, total, batch_size),
            start=1,
        ):
            batch = statements[start:start + batch_size]

            print(
                f"    [FAITHFULNESS NLI BATCH {batch_index}/{batch_count}] "
                f"Evaluating {len(batch)} statements."
            )

            if FAITHFULNESS_BATCH_DELAY_SECONDS > 0:
                print(
                    "    [FAITHFULNESS NLI] Waiting "
                    f"{FAITHFULNESS_BATCH_DELAY_SECONDS:.1f}s "
                    "before this request."
                )
                await asyncio.sleep(FAITHFULNESS_BATCH_DELAY_SECONDS)

            try:
                # The original RAGAS implementation generates each batch
                # using its standard prompt and NLIStatementOutput schema.
                batch_result = await super()._create_verdicts(
                    batch,
                    context,
                )

                returned = batch_result.statements

                if len(returned) != len(batch):
                    raise ValueError(
                        "Verdict count mismatch: "
                        f"{len(returned)} returned for {len(batch)} statements."
                    )

                if first_result is None:
                    first_result = batch_result

                combined_verdicts.extend(returned)

                print(
                    f"    [FAITHFULNESS NLI BATCH {batch_index}/{batch_count}] "
                    f"Completed: {len(returned)} verdicts."
                )

            except Exception as exc:
                print(
                    f"    [FAITHFULNESS NLI BATCH {batch_index}/{batch_count}] "
                    f"FAILED: {type(exc).__name__}: {exc}"
                )
                raise

        if first_result is None:
            raise RuntimeError("No NLI batch produced a result.")

        combined_result = type(first_result)(
            statements=combined_verdicts
        )

        if len(combined_result.statements) != total:
            raise ValueError(
                "Combined verdict count does not match original statement count."
            )

        print(
            "    [FAITHFULNESS STAGE 2/2] Completed. "
            f"Combined verdicts: {len(combined_result.statements)}"
        )

        return combined_result


# ============================================================
# FROZEN INPUTS AND REPORT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
EVALUATION_DIR = BASE_DIR / "evaluation"

INPUT_FILE = EVALUATION_DIR / "answer_generation_results_v1.json"
BENCHMARK_FILE = EVALUATION_DIR / "benchmark_questions.expanded.json"
LOCK_FILE = EVALUATION_DIR / "report04_environment_lock.txt"
ENV_FILE = BASE_DIR / ".env"

OUTPUT_FILE = (
    EVALUATION_DIR / "ragas_evaluation_results_report04_sample12_v4.json"
)

JUDGE_PROVIDER = "Groq"
JUDGE_MODEL = "qwen/qwen3.8-27b"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

ANSWER_GENERATOR_PROVIDER = "Groq"
ANSWER_GENERATOR_MODEL = "openai/gpt-oss-120b"

EMBEDDING_MODEL = "intfloat/multilingual-e5-small"

EXPECTED_BENCHMARK_SHA256 = (
    "298a1a11e83bf09419d1e1f32b1ec8573849e31931d81ccaed16467672233636"
)

SAMPLE_IDS = [
    "FR-001",
    "DPSP-002",
    "FR-009",
    "CROSS-003",
    "CROSS-005",
    "ARTICLE-003",
    "ARTICLE-004",
    "CLAUSE-004",
    "FR-008",
    "FD-002",
    "UNANS-001",
    "UNANS-003",
]

METRIC_NAMES = [
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
]

MAX_TOTAL_API_REQUESTS = 90

FAITHFULNESS_NLI_BATCH_SIZE = 5
FAITHFULNESS_BATCH_DELAY_SECONDS = float(
    os.getenv("REPORT04_FAITHFULNESS_BATCH_DELAY_SECONDS", "65")
)

FAITHFULNESS_MAX_TOKENS = 900
OTHER_METRICS_MAX_TOKENS = 900

INSTRUCTOR_MAX_RETRIES = 0
OPENAI_MAX_RETRIES = 1

REQUEST_DELAY_SECONDS = float(
    os.getenv("REPORT04_REQUEST_DELAY_SECONDS", "3.5")
)

EVALUATION_VERSION = "report04_sample12_v4"


# ============================================================
# EXCEPTIONS AND REQUEST ACCOUNTING
# ============================================================

class RequestBudgetExceeded(RuntimeError):
    """Raised before sending a request that exceeds the hard budget."""


class RequestCounter:
    def __init__(
        self,
        initial_count: int,
        maximum: int,
        result_data: dict[str, Any],
    ) -> None:
        self.count = initial_count
        self.maximum = maximum
        self.result_data = result_data

    async def on_request(self, request: httpx.Request) -> None:
        # This event hook runs before the HTTP request is sent.
        if self.count >= self.maximum:
            raise RequestBudgetExceeded(
                f"Request budget exhausted: {self.count}/{self.maximum}. "
                "The next request was blocked before transmission."
            )

        self.count += 1

        self.result_data["api_request_budget"] = {
            "maximum_requests": self.maximum,
            "requests_used": self.count,
            "requests_remaining": self.maximum - self.count,
            "last_request_url": str(request.url),
            "last_request_started_at_utc": utc_now(),
            "openai_transport_retries": OPENAI_MAX_RETRIES,
            "instructor_retries": INSTRUCTOR_MAX_RETRIES,
        }

        # Persist the count before the request is transmitted.
        save_json(self.result_data)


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


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def save_json(data: dict[str, Any]) -> None:
    data["last_updated_at_utc"] = utc_now()

    temporary_file = OUTPUT_FILE.with_suffix(".tmp")

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )

    temporary_file.replace(OUTPUT_FILE)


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
    """
    Detect provider rate limits from structured exception information.
    Never scan serialized exception text containing model output.
    """

    pending = [exc]
    visited = set()

    rate_limit_terms = (
        "rate_limit",
        "rate limit",
        "tokens per minute",
        "requests per minute",
        "too many requests",
        "requests exceeded",
        "token throughput",
    )

    while pending:
        current = pending.pop()

        if current is None or id(current) in visited:
            continue

        visited.add(id(current))

        if getattr(current, "status_code", None) == 429:
            return True

        response = getattr(current, "response", None)

        if response is not None:
            if getattr(response, "status_code", None) == 429:
                return True

            try:
                payload = response.json()
            except Exception:
                payload = None

            if isinstance(payload, dict):
                error_data = payload.get("error", payload)

                if isinstance(error_data, dict):
                    for key in ("code", "type", "message"):
                        value = error_data.get(key)
                        if isinstance(value, str):
                            lowered = value.lower()
                            if any(term in lowered for term in rate_limit_terms):
                                return True

        body = getattr(current, "body", None)

        if isinstance(body, dict):
            error_data = body.get("error", body)

            if isinstance(error_data, dict):
                for key in ("code", "type", "message"):
                    value = error_data.get(key)
                    if isinstance(value, str):
                        lowered = value.lower()
                        if any(term in lowered for term in rate_limit_terms):
                            return True

        for attribute in ("__cause__", "__context__"):
            nested = getattr(current, attribute, None)
            if nested is not None:
                pending.append(nested)

        last_attempt = getattr(current, "last_attempt", None)

        if last_attempt is not None:
            try:
                nested = last_attempt.exception()
            except Exception:
                nested = None

            if nested is not None:
                pending.append(nested)

    return False


def package_version(name: str) -> str:
    try:
        return version(name)
    except Exception:
        return "unknown"


# ============================================================
# INPUT VALIDATION AND SAMPLE SELECTION
# ============================================================

def validate_input_files() -> tuple[
    list[dict[str, Any]], str, str, str
]:
    for path in [INPUT_FILE, BENCHMARK_FILE, LOCK_FILE]:
        if not path.is_file():
            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

    benchmark_hash = sha256_file(BENCHMARK_FILE)

    if benchmark_hash != EXPECTED_BENCHMARK_SHA256:
        raise ValueError(
            "Frozen benchmark SHA-256 mismatch. Evaluation stopped."
        )

    input_hash = sha256_file(INPUT_FILE)
    lock_hash = sha256_file(LOCK_FILE)

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    all_records = payload.get("results")

    if not isinstance(all_records, list):
        raise ValueError(
            "Generation dataset does not contain a results list."
        )

    if payload.get("run_status") != "completed":
        raise ValueError(
            f"Generation dataset status is not completed: "
            f"{payload.get('run_status')!r}"
        )

    recorded_benchmark_hash = (
        payload.get("benchmark", {}).get("sha256")
    )

    if recorded_benchmark_hash != benchmark_hash:
        raise ValueError(
            "Generation dataset benchmark hash does not match "
            "the frozen benchmark file."
        )

    if len(all_records) != 50:
        raise ValueError(
            f"Expected 50 canonical generation records; "
            f"found {len(all_records)}."
        )

    by_id = {}

    for record in all_records:
        question_id = record.get("question_id")

        if not question_id or question_id in by_id:
            raise ValueError(
                f"Missing or duplicate generation question ID: "
                f"{question_id!r}"
            )

        by_id[question_id] = record

        if record.get("status") != "success":
            raise ValueError(
                f"Generation unsuccessful for {question_id}."
            )

        if not str(record.get("generated_answer", "")).strip():
            raise ValueError(
                f"Empty generated answer for {question_id}."
            )

        if str(record.get("provider_returned", "")).lower() != (
            ANSWER_GENERATOR_PROVIDER.lower()
        ):
            raise ValueError(
                f"Unexpected answer generator provider for {question_id}."
            )

        if record.get("model_returned") != ANSWER_GENERATOR_MODEL:
            raise ValueError(
                f"Unexpected answer generator model for {question_id}."
            )

    missing_ids = [
        question_id
        for question_id in SAMPLE_IDS
        if question_id not in by_id
    ]

    if missing_ids:
        raise ValueError(
            f"Approved sample IDs missing from generation data: "
            f"{missing_ids}"
        )

    if len(set(SAMPLE_IDS)) != len(SAMPLE_IDS):
        raise ValueError("Sample selection contains duplicate IDs.")

    selected = [by_id[question_id] for question_id in SAMPLE_IDS]

    answerable_count = sum(
        parse_answerability(record["expected_answerability"])
        for record in selected
    )

    unanswerable_count = len(selected) - answerable_count

    if answerable_count != 10 or unanswerable_count != 2:
        raise ValueError(
            "Approved sample distribution changed: expected "
            f"10 answerable and 2 unanswerable; found "
            f"{answerable_count} and {unanswerable_count}."
        )

    zero_context_ids = [
        record["question_id"]
        for record in selected
        if not extract_contexts(record)
    ]

    if zero_context_ids != ["UNANS-003"]:
        raise ValueError(
            "Unexpected sample context distribution. "
            f"Zero-context IDs: {zero_context_ids}"
        )

    print("\nLOCAL INPUT VALIDATION PASSED")
    print(f"Canonical generation records: {len(all_records)}")
    print(f"Selected sample records: {len(selected)}")
    print(f"Answerable: {answerable_count}")
    print(f"Unanswerable: {unanswerable_count}")
    print(f"Zero-context sample IDs: {zero_context_ids}")
    print(f"Generation SHA-256: {input_hash}")
    print(f"Benchmark SHA-256: {benchmark_hash}")
    print(f"Environment lock SHA-256: {lock_hash}")

    print("\nAPPROVED SAMPLE")
    for record in selected:
        contexts = extract_contexts(record)
        print(
            f"  {record['question_id']:<14} "
            f"answerable={parse_answerability(record['expected_answerability'])!s:<5} "
            f"contexts={len(contexts):<2} "
            f"answer_words={len(record['generated_answer'].split())}"
        )

    return selected, input_hash, benchmark_hash, lock_hash


# ============================================================
# RESULT INITIALIZATION AND RESUME VALIDATION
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

        expected_metadata = {
            "evaluation_version": EVALUATION_VERSION,
            "input_dataset_sha256": input_hash,
            "benchmark_sha256": benchmark_hash,
            "environment_lock_sha256": lock_hash,
            "judge_model": JUDGE_MODEL,
            "embedding_model": EMBEDDING_MODEL,
            "sample_question_ids": SAMPLE_IDS,
        }

        for key, expected_value in expected_metadata.items():
            if key == "sample_question_ids":
                actual_value = existing.get("evaluation_design", {}).get(key)
            else:
                actual_value = existing.get(key)

            if actual_value != expected_value:
                raise ValueError(
                    f"Existing sample result metadata mismatch: {key}. "
                    "Refusing to mix evaluations."
                )

        existing_judge_config = existing.get("judge_configuration", {})

        if (
            existing_judge_config.get("faithfulness_nli_batch_size")
            != FAITHFULNESS_NLI_BATCH_SIZE
        ):
            raise ValueError(
                "Existing v2 checkpoint batch-size mismatch. "
                "Refusing to mix evaluations."
            )

        if (
            existing_judge_config.get("faithfulness_batch_delay_seconds")
            != FAITHFULNESS_BATCH_DELAY_SECONDS
        ):
            raise ValueError(
                "Existing v2 checkpoint batch-delay mismatch. "
                "Refusing to mix evaluations."
            )

        if (
            existing_judge_config.get("faithfulness_max_output_tokens")
            != FAITHFULNESS_MAX_TOKENS
        ):
            raise ValueError(
                "Existing v3 checkpoint Faithfulness token-budget mismatch. "
                "Refusing to mix evaluations."
            )

        existing_request_budget = existing.get("request_budget", {})
        if (
            existing_request_budget.get("maximum_completion_requests")
            != MAX_TOTAL_API_REQUESTS
        ):
            raise ValueError(
                "Existing v2 checkpoint request-budget mismatch. "
                "Refusing to mix evaluations."
            )

        existing_ids = [
            item.get("question_id")
            for item in existing.get("records", [])
        ]

        if existing_ids != SAMPLE_IDS:
            raise ValueError(
                "Existing result records do not match the approved "
                "sample IDs and order."
            )

        print("\nRESUMING THE EXISTING REPORT 04 SAMPLE")
        return existing

    result = {
        "report": "Report 04 â€” RAGAS Evaluation (12-question sample)",
        "evaluation_version": EVALUATION_VERSION,
        "created_at_utc": utc_now(),
        "last_updated_at_utc": utc_now(),

        "evaluation_design": {
            "sample_size": 12,
            "sampling_method": "Purposive, stratified diagnostic sample",
            "answerable_questions": 10,
            "unanswerable_questions": 2,
            "sample_question_ids": SAMPLE_IDS,
            "sampling_note": (
                "This is a selected diagnostic sample from the frozen "
                "50-question benchmark. It is not a random sample and "
                "must not be interpreted as statistically representative "
                "of the full benchmark."
            ),
        },

        "judge_provider": JUDGE_PROVIDER,
        "judge_model": JUDGE_MODEL,

        "answer_generator_provider": ANSWER_GENERATOR_PROVIDER,
        "answer_generator_model": ANSWER_GENERATOR_MODEL,

        "embedding_model": EMBEDDING_MODEL,
        "package_versions": {
            "ragas": package_version("ragas"),
            "instructor": package_version("instructor"),
            "openai": package_version("openai"),
            "httpx": package_version("httpx"),
        },

        "input_dataset": str(INPUT_FILE.relative_to(BASE_DIR)),
        "input_dataset_sha256": input_hash,

        "benchmark": str(BENCHMARK_FILE.relative_to(BASE_DIR)),
        "benchmark_sha256": benchmark_hash,

        "environment_lock": str(LOCK_FILE.relative_to(BASE_DIR)),
        "environment_lock_sha256": lock_hash,

        "evaluation_method": (
            "RAGAS 0.4.4 collection metrics using sequential "
            "asynchronous per-record scoring. Existing saved answers "
            "and retrieved contexts are reused without answer generation. "
            "Standard RAGAS Faithfulness statement generation, NLI prompts, "
            "output schema, and score calculation are preserved; NLI "
            "verdict requests are split into batches of 10 statements."
        ),

        "judge_configuration": {
            "provider": JUDGE_PROVIDER,
            "model": JUDGE_MODEL,
            "faithfulness_max_output_tokens": FAITHFULNESS_MAX_TOKENS,
            "other_metrics_max_output_tokens": OTHER_METRICS_MAX_TOKENS,
            "reasoning_effort": "none",
            "instructor_max_retries": INSTRUCTOR_MAX_RETRIES,
            "openai_transport_max_retries": OPENAI_MAX_RETRIES,
            "request_delay_seconds": REQUEST_DELAY_SECONDS,
            "faithfulness_nli_batch_size": FAITHFULNESS_NLI_BATCH_SIZE,
            "faithfulness_batch_delay_seconds": (
                FAITHFULNESS_BATCH_DELAY_SECONDS
            ),
        },

        "request_budget": {
            "maximum_completion_requests": MAX_TOTAL_API_REQUESTS,
            "note": (
                "A pre-send HTTP request hook counts actual outbound "
                "judge HTTP requests. The next request is blocked when "
                "the cumulative budget is exhausted."
            ),
        },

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
            for name in ["context_precision", "context_recall"]:
                metric_results[name] = {
                    "status": "not_applicable",
                    "value": None,
                    "reason": (
                        "Unanswerable question has no reference answer "
                        "for reference-based scoring."
                    ),
                }

        elif not contexts:
            for name in ["context_precision", "context_recall"]:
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
                record.get("expected_answer") if answerable else None
            ),
            "retrieved_context_count": len(contexts),
            "retrieved_contexts": contexts,
            "retrieved_contexts_sha256": [
                sha256_text(context) for context in contexts
            ],
            "metrics": metric_results,
        })

    result["api_request_budget"] = {
        "maximum_requests": MAX_TOTAL_API_REQUESTS,
        "requests_used": 0,
        "requests_remaining": MAX_TOTAL_API_REQUESTS,
        "openai_transport_retries": OPENAI_MAX_RETRIES,
        "instructor_retries": INSTRUCTOR_MAX_RETRIES,
    }

    save_json(result)
    return result


# ============================================================
# METRIC SCORING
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


def calculate_status_counts(
    result_data: dict[str, Any],
) -> dict[str, dict[str, int]]:
    output = {}

    for metric_name in METRIC_NAMES:
        counts: dict[str, int] = {}

        for record in result_data["records"]:
            status = record["metrics"][metric_name]["status"]
            counts[status] = counts.get(status, 0) + 1

        output[metric_name] = counts

    return output


# ============================================================
# EVALUATION EXECUTION
# ============================================================

async def run_evaluation() -> None:
    load_dotenv(ENV_FILE)

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise EnvironmentError(
            "GROQ_API_KEY was not found in the backend .env file."
        )

    records, input_hash, benchmark_hash, lock_hash = (
        validate_input_files()
    )

    result_data = initialize_or_resume(
        records,
        input_hash,
        benchmark_hash,
        lock_hash,
    )

    used_before_run = int(
        result_data.get("api_request_budget", {}).get(
            "requests_used", 0
        )
    )

    if used_before_run >= MAX_TOTAL_API_REQUESTS:
        raise RequestBudgetExceeded(
            f"Stored request count is already {used_before_run}/"
            f"{MAX_TOTAL_API_REQUESTS}. No additional requests allowed."
        )

    counter = RequestCounter(
        initial_count=used_before_run,
        maximum=MAX_TOTAL_API_REQUESTS,
        result_data=result_data,
    )

    http_client = httpx.AsyncClient(
        timeout=120.0,
        event_hooks={"request": [counter.on_request]},
    )

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=GROQ_BASE_URL,
        timeout=120.0,
        max_retries=OPENAI_MAX_RETRIES,
        http_client=http_client,
    )

    try:
        print("\nINITIALIZING LOCAL EMBEDDINGS")
        embeddings = HuggingFaceEmbeddings(
            model=EMBEDDING_MODEL,
            device="cpu",
            normalize_embeddings=True,
            batch_size=16,
        )

        print("INITIALIZING RAGAS JUDGES")

        faithfulness_llm = llm_factory(
            model=JUDGE_MODEL,
            provider="openai",
            client=client,
            max_tokens=FAITHFULNESS_MAX_TOKENS,
            reasoning_effort="none",
            max_retries=INSTRUCTOR_MAX_RETRIES,
        )

        standard_judge_llm = llm_factory(
            model=JUDGE_MODEL,
            provider="openai",
            client=client,
            max_tokens=OTHER_METRICS_MAX_TOKENS,
            reasoning_effort="none",
            max_retries=INSTRUCTOR_MAX_RETRIES,
        )

        metrics = {
            "faithfulness": BatchedStageLoggedFaithfulness(llm=faithfulness_llm),

            "answer_relevancy": AnswerRelevancy(
                llm=standard_judge_llm,
                embeddings=embeddings,
            ),

            "context_precision": ContextPrecision(
                llm=standard_judge_llm,
            ),

            "context_recall": ContextRecall(
                llm=standard_judge_llm,
            ),
        }

        result_by_id = {
            item["question_id"]: item
            for item in result_data["records"]
        }

        source_by_id = {
            item["question_id"]: item
            for item in records
        }

        print("\n" + "=" * 76)
        print("REPORT 04 â€” RAGAS SAMPLE EVALUATION")
        print("=" * 76)
        print(f"Judge: {JUDGE_MODEL}")
        print(f"Sample size: {len(records)}")
        print(f"Faithfulness output tokens: {FAITHFULNESS_MAX_TOKENS}")
        print(f"Faithfulness NLI batch size: {FAITHFULNESS_NLI_BATCH_SIZE}")
        print(
            "Faithfulness batch delay: "
            f"{FAITHFULNESS_BATCH_DELAY_SECONDS:.1f}s"
        )
        print(f"Other metric output tokens: {OTHER_METRICS_MAX_TOKENS}")
        print(f"Instructor retries: {INSTRUCTOR_MAX_RETRIES}")
        print(f"OpenAI retries: {OPENAI_MAX_RETRIES}")
        print(f"Request budget: {counter.count}/{counter.maximum}")
        print(f"Request delay: {REQUEST_DELAY_SECONDS}s")
        print("=" * 76)

        stop_evaluation = False

        for metric_name in METRIC_NAMES:
            if stop_evaluation:
                break

            print(f"\n\nMETRIC: {metric_name.upper()}")
            print("-" * 76)

            for index, question_id in enumerate(SAMPLE_IDS, start=1):
                source_record = source_by_id[question_id]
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
                        continue

                    if not contexts:
                        metric_output.update({
                            "status": "skipped",
                            "reason": "No retrieved contexts available.",
                        })
                        save_json(result_data)
                        continue

                question = source_record["question"]
                answer = source_record["generated_answer"]
                reference = (
                    source_record.get("expected_answer")
                    if answerable else None
                )

                print(
                    f"[{index:02d}/12] {question_id} â€” evaluating"
                )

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

                    save_json(result_data)

                    print(
                        f"  SCORE: {metric_output['value']}"
                    )

                except RequestBudgetExceeded as exc:
                    result_data["execution_status"] = (
                        "paused_request_budget_exhausted"
                    )
                    result_data["execution_stop_reason"] = str(exc)
                    save_json(result_data)

                    print(f"\nREQUEST BUDGET STOP: {exc}")
                    stop_evaluation = True
                    break

                except Exception as exc:
                    metric_output.update({
                        "status": "error",
                        "value": None,
                        "reason": f"{type(exc).__name__}: {exc}",
                        "failed_at_utc": utc_now(),
                    })

                    save_json(result_data)

                    print(
                        f"  ERROR: {type(exc).__name__}: {exc}"
                    )

                    if is_rate_limit_error(exc):
                        result_data["execution_status"] = (
                            "paused_rate_limit"
                        )
                        result_data["execution_stop_reason"] = (
                            f"{type(exc).__name__}: {exc}"
                        )
                        save_json(result_data)

                        print(
                            "\nRATE LIMIT DETECTED. Stopping immediately. "
                            "Completed results are checkpointed. "
                            "Do not resume until the provider limit resets."
                        )

                        stop_evaluation = True
                        break

                result_data["api_request_budget"] = {
                    "maximum_requests": counter.maximum,
                    "requests_used": counter.count,
                    "requests_remaining": (
                        counter.maximum - counter.count
                    ),
                    "openai_transport_retries": OPENAI_MAX_RETRIES,
                    "instructor_retries": INSTRUCTOR_MAX_RETRIES,
                }
                save_json(result_data)

                await asyncio.sleep(REQUEST_DELAY_SECONDS)

        status_counts = calculate_status_counts(result_data)

        result_data["summary"] = {
            "total_questions": len(records),
            "metric_status_counts": status_counts,
            "scored_metric_instances": sum(
                counts.get("scored", 0)
                for counts in status_counts.values()
            ),
            "error_metric_instances": sum(
                counts.get("error", 0)
                for counts in status_counts.values()
            ),
            "skipped_metric_instances": sum(
                counts.get("skipped", 0)
                for counts in status_counts.values()
            ),
            "not_applicable_metric_instances": sum(
                counts.get("not_applicable", 0)
                for counts in status_counts.values()
            ),
            "evaluation_updated_at_utc": utc_now(),
        }

        result_data["api_request_budget"] = {
            "maximum_requests": counter.maximum,
            "requests_used": counter.count,
            "requests_remaining": counter.maximum - counter.count,
            "openai_transport_retries": OPENAI_MAX_RETRIES,
            "instructor_retries": INSTRUCTOR_MAX_RETRIES,
        }

        if stop_evaluation:
            result_data.setdefault(
                "execution_status",
                "paused",
            )
        else:
            all_terminal = all(
                metric["status"] in {
                    "scored",
                    "skipped",
                    "not_applicable",
                    "error",
                }
                for record in result_data["records"]
                for metric in record["metrics"].values()
            )

            has_metric_errors = any(
                metric["status"] == "error"
                for record in result_data["records"]
                for metric in record["metrics"].values()
            )

            if not all_terminal:
                result_data["execution_status"] = "incomplete"
            elif has_metric_errors:
                result_data["execution_status"] = "completed_with_errors"
            else:
                result_data["execution_status"] = "completed"

        save_json(result_data)

        print("\n" + "=" * 76)
        print("REPORT 04 SAMPLE RUN STATUS")
        print("=" * 76)

        for metric_name, counts in status_counts.items():
            print(f"\n{metric_name.upper()}")
            for status, count in sorted(counts.items()):
                print(f"  {status}: {count}")

        print(
            f"\nActual judge HTTP requests: "
            f"{counter.count}/{counter.maximum}"
        )
        print(f"Execution status: {result_data['execution_status']}")
        print(f"Output: {OUTPUT_FILE}")

    finally:
        await client.close()


# ============================================================
# LOCAL PREFLIGHT â€” NO API REQUESTS
# ============================================================

def run_dry_run() -> None:
    records, input_hash, benchmark_hash, lock_hash = (
        validate_input_files()
    )

    print("\n" + "=" * 76)
    print("REPORT 04 SAMPLE â€” DRY RUN")
    print("=" * 76)
    print("No API client created.")
    print("No API requests sent.")
    print("No result file created or modified.")
    print(f"Selected questions: {len(records)}")
    print(f"Expected output: {OUTPUT_FILE}")
    print(f"RAGAS installed: {package_version('ragas')}")
    print(f"Instructor installed: {package_version('instructor')}")
    print(f"OpenAI installed: {package_version('openai')}")
    print(f"httpx installed: {package_version('httpx')}")
    print(f"Faithfulness max tokens: {FAITHFULNESS_MAX_TOKENS}")
    print(f"Faithfulness NLI batch size: {FAITHFULNESS_NLI_BATCH_SIZE}")
    print(
        "Faithfulness batch delay: "
        f"{FAITHFULNESS_BATCH_DELAY_SECONDS:.1f}s"
    )
    print(f"Other metric max tokens: {OTHER_METRICS_MAX_TOKENS}")
    print(f"Instructor retries: {INSTRUCTOR_MAX_RETRIES}")
    print(f"OpenAI retries: {OPENAI_MAX_RETRIES}")
    print(f"Maximum judge HTTP requests: {MAX_TOTAL_API_REQUESTS}")
    print(f"Generation SHA-256: {input_hash}")
    print(f"Benchmark SHA-256: {benchmark_hash}")
    print(f"Environment lock SHA-256: {lock_hash}")
    print("=" * 76)
    print("DRY RUN PASSED.")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Report 04 RAGAS 12-question sample evaluation."
    )

    parser.add_argument(
        "--execute",
        action="store_true",
        help="Explicitly authorize the Groq API evaluation run.",
    )

    arguments = parser.parse_args()

    try:
        if arguments.execute:
            asyncio.run(run_evaluation())
        else:
            run_dry_run()

    except KeyboardInterrupt:
        print(
            "\nEvaluation interrupted. "
            "Previously checkpointed results are preserved."
        )
        sys.exit(130)

    except Exception as exc:
        print(
            f"\nREPORT 04 FAILED: {type(exc).__name__}: {exc}"
        )
        sys.exit(1)
