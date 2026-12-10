# RAG & Vector Knowledge Base Guide

## Overview
The `rag/` package grounds answers in verified NCERT and CBSE Class 10 educational sources using PostgreSQL + `pgvector` (`Vector(768)`) and PostgreSQL Full-Text Search (`tsvector`).

## Supported Formats
* `.pdf` (via `pypdf`, preserving page numbers)
* `.docx` (via `python-docx`, heading-aware)
* `.md` / `.markdown` (heading-aware)
* `.txt`, `.csv`, `.html` / `.htm` (via `beautifulsoup4`, stripping scripts/styles)

## Starter Class 10 Knowledge Pack
Located at `knowledge_base/class10/` across all 5 subjects:
* `mathematics/`, `science/`, `social_science/`, `english/`, `hindi/`

## CLI Ingestion Usage
```powershell
cd C:\Users\it\whatsapp-stock-bot
.\.venv\Scripts\python.exe -m rag.ingestion --path ./knowledge_base/class10/science/ --subject Science
```
* SHA-256 file hashing prevents duplicate ingestion on repeated runs.
* Use `--offline` for deterministic hash embeddings during local testing without API keys.
* Queries sanitize retrieved text against prompt injection and cite exact source titles, chapters, and page numbers. When context is absent, the pipeline explicitly states that the source material does not establish the answer.
