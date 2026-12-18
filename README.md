# ⚖️ Ethical Kranti AI

### Constitutional Intelligence. Evidence-Grounded Research.

An AI-powered Indian constitutional research platform combining **Retrieval-Augmented Generation (RAG)**, semantic search, vector databases, and Large Language Models to support evidence-grounded constitutional research.

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React-Frontend-61DAFB?logo=react&logoColor=black" alt="React">
  <img src="https://img.shields.io/badge/RAG-Implemented-7C3AED" alt="RAG">
  <img src="https://img.shields.io/badge/Chroma-Vector%20Database-4B32C3" alt="Chroma">
  <img src="https://img.shields.io/badge/LLM-Groq%20%7C%20Gemini-orange" alt="LLM providers">
</p>

<p align="center">
  <a href="#-overview">Overview</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-features">Features</a> •
  <a href="#-technology-stack">Technology</a> •
  <a href="#-evaluation-framework">Evaluation</a> •
  <a href="#-installation-and-setup">Setup</a> •
  <a href="#-roadmap">Roadmap</a>
</p>

---

## 📌 Overview

Ethical Kranti AI is designed to make Indian constitutional research more accessible through an AI-assisted research pipeline.

Instead of relying exclusively on an LLM's internal knowledge, the application retrieves relevant constitutional provisions from an indexed document collection and supplies that evidence to the language model before generating a response.

The system combines:

- A React-based frontend.
- A Python FastAPI backend.
- Constitution document processing and article extraction.
- Semantic embeddings and Chroma vector storage.
- Context-aware retrieval.
- Groq and Gemini LLM integration.
- Source-aware answer generation.
- Automated backend testing.
- Benchmark-driven retrieval and answer evaluation.

### 🎯 Current research scope

**Primary knowledge source:** Constitution of India.

The current implementation focuses on constitutional provisions, including Fundamental Rights, Directive Principles of State Policy, Fundamental Duties, article-specific questions, clause-specific queries, and multi-article research.

> **Important:** This project is an educational and engineering research application. AI-generated legal responses must be checked against authoritative legal sources and are not a substitute for qualified legal advice.

---

## 🧭 Contents

| Section | Description |
|---|---|
| [Architecture](#-architecture) | System architecture and RAG workflow |
| [Features](#-features) | Application capabilities |
| [RAG implementation](#-rag-implementation) | Document processing and retrieval |
| [Technology stack](#-technology-stack) | Frameworks and tools |
| [API reference](#-api-reference) | Backend endpoints |
| [Evaluation](#-evaluation-framework) | Benchmarks and reports |
| [Testing](#-testing) | Automated backend tests |
| [Setup](#-installation-and-setup) | Local installation |
| [Project structure](#-project-structure) | Repository organization |
| [Roadmap](#-roadmap) | Planned improvements |

---

## 🏗️ Architecture

### High-level system architecture

```mermaid
flowchart TD
    U([User])
    FE[React Frontend]
    API[FastAPI Backend]
    ROUTE[Research API Route]
    SERVICE[Research Service]
    RETRIEVAL[RAG Retrieval Pipeline]
    EMB[Embedding Service]
    DB[(Chroma Vector Store)]
    CONTEXT[Retrieved Constitutional Evidence]
    LLM[LLM Service]
    GROQ[Groq API]
    GEMINI[Gemini API]
    RESPONSE[Generated Research Response]

    U --> FE
    FE --> API
    API --> ROUTE
    ROUTE --> SERVICE
    SERVICE --> RETRIEVAL
    RETRIEVAL --> EMB
    EMB --> DB
    DB --> CONTEXT
    CONTEXT --> LLM
    LLM --> GROQ
    LLM --> GEMINI
    GROQ --> RESPONSE
    GEMINI --> RESPONSE
    RESPONSE --> API
    API --> FE
    FE --> U
```

### Document ingestion pipeline

```mermaid
flowchart TD
    A[Constitution PDF] --> B[Document Loading]
    B --> C[Article Parsing]
    C --> D[Text Chunking]
    D --> E[Embedding Generation]
    E --> F[(Chroma Vector Database)]
    F --> G[Semantic Retrieval]
    G --> H[Retrieved Evidence]
```

### Research request lifecycle

```mermaid
sequenceDiagram
    actor User
    participant UI as React Frontend
    participant API as FastAPI
    participant RAG as Retrieval Pipeline
    participant DB as Chroma
    participant LLM as LLM Provider

    User->>UI: Submit legal research query
    UI->>API: POST /api/research
    API->>RAG: Process research query
    RAG->>DB: Retrieve relevant chunks
    DB-->>RAG: Matching constitutional evidence
    RAG->>LLM: Query with retrieved context
    LLM-->>RAG: Generated answer
    RAG-->>API: Answer and source information
    API-->>UI: Research response
    UI-->>User: Display results
```

---

## ✨ Features

<details>
<summary><strong>01. Constitution-focused AI research</strong></summary>

- Research questions concerning constitutional provisions.
- Article-specific and clause-specific queries.
- Multi-article constitutional research.
- Fundamental Rights, DPSP and Fundamental Duties coverage.
- Context-based LLM response generation.

</details>

<details>
<summary><strong>02. Retrieval-Augmented Generation</strong></summary>

- PDF document loading.
- Constitutional article parsing.
- Text chunking.
- Embedding generation.
- Chroma vector database integration.
- Semantic retrieval.
- Retrieved-context-based answer generation.

</details>

<details>
<summary><strong>03. LLM integration</strong></summary>

- Groq API integration.
- Gemini API integration.
- Configurable provider selection.
- Dedicated LLM service layer.
- Context-aware legal research prompts.

</details>

<details>
<summary><strong>04. Source-aware research</strong></summary>

- Retrieved document metadata.
- Source-aware answer generation.
- Evidence-grounded response instructions.
- Distinction between retrieved material and independently verified legal citations.
- Abstention-oriented handling of unsupported questions.

</details>

<details>
<summary><strong>05. Backend testing and evaluation</strong></summary>

- Research API tests.
- Retrieval tests.
- Vector-store tests.
- Source-handling tests.
- RAG edge-case tests.
- Retrieval and generation evaluation scripts.
- RAGAS evaluation workflow.
