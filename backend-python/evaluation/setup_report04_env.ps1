Set-Location "C:\Users\Kshitij123\Documents\MyProjects\Ethical-Kranti_FastApi-AI\backend-python"

$ErrorActionPreference = "Stop"

$EvalDir = Join-Path (Get-Location) "evaluation"
$VenvDir = Join-Path $EvalDir ".venv"
$Python = Join-Path $VenvDir "Scripts\python.exe"
$LockFile = Join-Path $EvalDir "report04_environment_lock.txt"

Write-Host "`n============================================" -ForegroundColor Cyan
Write-Host "ETHICAL KRANTI AI - REPORT 04 ENVIRONMENT" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan

if (-not (Test-Path $EvalDir)) {
    throw "Evaluation directory not found."
}

if (-not (Test-Path (Join-Path $EvalDir "answer_generation_results_v1.json"))) {
    throw "Frozen Report 03 generation dataset is missing."
}

if (Test-Path $VenvDir) {
    Write-Host "Evaluation environment already exists."
    Write-Host "It will NOT be overwritten."
} else {
    Write-Host "`nCreating isolated Python 3.13 environment..."

    py -3.13 -m venv $VenvDir

    if ($LASTEXITCODE -ne 0) {
        throw "Virtual environment creation failed."
    }
}

if (-not (Test-Path $Python)) {
    throw "Evaluation Python executable not found."
}

Write-Host "`n[1] Python version"
& $Python --version

if ($LASTEXITCODE -ne 0) {
    throw "Python verification failed."
}

Write-Host "`n[2] Updating evaluation-environment pip"

& $Python -m pip install --upgrade pip

if ($LASTEXITCODE -ne 0) {
    throw "pip upgrade failed."
}

Write-Host "`n[3] Installing pinned direct dependencies"

$Packages = @(
    "ragas==0.4.4",
    "openai",
    "sentence-transformers==6.3.0",
    "reportlab",
    "python-dotenv"
)

& $Python -m pip install $Packages

if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed. Do not run Report 04 yet."
}

Write-Host "`n[4] Verifying imports"

@'
import sys
import importlib.metadata as md

print("Python:", sys.version)
print("Executable:", sys.executable)

packages = [
    "ragas",
    "openai",
    "sentence-transformers",
    "reportlab",
    "python-dotenv",
    "numpy",
    "pydantic",
    "torch",
    "transformers",
]

print("\nInstalled package versions:")
for package in packages:
    try:
        print(f"{package}: {md.version(package)}")
    except md.PackageNotFoundError:
        print(f"{package}: MISSING")

from ragas.metrics.collections import (
    Faithfulness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
)

from ragas.llms import llm_factory
from ragas.embeddings import HuggingFaceEmbeddings
from openai import AsyncOpenAI
from sentence_transformers import SentenceTransformer
from reportlab.lib.pagesizes import A4

print("\nPASS: RAGAS metric imports")
print("PASS: RAGAS LLM factory import")
print("PASS: RAGAS embedding import")
print("PASS: OpenAI-compatible evaluator client import")
print("PASS: Sentence Transformers import")
print("PASS: ReportLab import")
print("\nREPORT 04 ENVIRONMENT IMPORT CHECK PASSED")
'@ | & $Python -

if ($LASTEXITCODE -ne 0) {
    throw "Import verification failed. Preserve the environment and report the error."
}

Write-Host "`n[5] Recording exact dependency inventory"

& $Python -m pip freeze | Set-Content -Path $LockFile -Encoding UTF8

if ($LASTEXITCODE -ne 0 -or -not (Test-Path $LockFile)) {
    throw "Dependency inventory could not be saved."
}

Write-Host "`n============================================" -ForegroundColor Green
Write-Host "REPORT 04 ENVIRONMENT CREATED" -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green

Write-Host "Python: $Python"
Write-Host "Environment: $VenvDir"
Write-Host "Dependency inventory: $LockFile"

Write-Host "`nThe existing backend .venv was not modified."
Write-Host "No Groq evaluation requests were made."
Write-Host "No benchmark or generation dataset was modified."