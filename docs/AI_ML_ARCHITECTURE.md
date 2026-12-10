# AI, RAG, Image Research & ML Architecture

## 1. AI Orchestration Engine (`ai_engine/`)
* **Model Router (`model_router.py`)**: Configurable provider chain (`Gemini` primary -> `NVIDIA NIM` fallback -> `COACH_API_BASE` fallback), model names sourced from environment/settings rather than hardcoded inline.
* **Prompt Manager (`prompt_manager.py`)**: Versioned prompt templates (`prompt_versions` table + code defaults), anti-PYQ-fabrication rules (never label synthetic practice questions as official past CBSE board papers without a verified source), and prompt-injection delimiters for uploaded/retrieved text.
* **Content Generator (`content_generator.py`)**: Pydantic-validated structured JSON chapter notes containing learning objectives, explanations, definitions, terminology, step-by-step processes, equations, tables, **dynamic visual requirements JSON**, examples, common mistakes, exam tips, MCQs/short/long Q&A, and revision summary.

## 2. RAG Knowledge Engine (`rag/`)
* **Ingestion & Parsers**: Supports `PDF` (`pypdf`/`pymupdf`), `DOCX` (`python-docx`), `TXT`, `Markdown`, `CSV`, `HTML` (`beautifulsoup4`), preserving chapter, topic, subject, class, page number, heading, source URL, and academic year with SHA-256 deduplication.
* **Chunking**: Heading-aware semantic chunking keeping definitions/formulas attached to explanations.
* **Embeddings & Storage**: Abstract `EmbeddingProvider` defaulting to Gemini Embedding API (`text-embedding-004` / configurable model), stored in PostgreSQL `knowledge_chunks.embedding` (`pgvector`) + `tsvector` GIN index.
* **Hybrid Retrieval & Citations**: Vector cosine similarity + PostgreSQL full-text search + subject/chapter metadata filters + deterministic/LLM reranking + explicit citations + honest fallback when context does not establish an answer.

## 3. Automatic Educational Image Research (`image_research/`)
* **Discovery**: AI extracts per-topic visual requirements JSON (`topic`, `search_query`, `image_type`, `placement`, `required_labels`, `priority`).
* **Search Providers**: Wikimedia Commons API + Openverse API + optional Bing Image Search API (no uncontrolled scraping).
* **Validation & Licence Gate**: Mandatory open-licence check (`CC0`, `PDM`, `CC BY`, `CC BY-SA`, `GFDL`, `NCERT`/Open Govt; reject `NC`, `ND`, `All Rights Reserved`, stock watermarks), SSRF-safe download, Pillow integrity/blur/resolution checks, SVG script sanitization.
* **Vision AI Verification**: Abstract `VisionVerifier` using Gemini Flash Vision to reject mismatched diagrams (e.g., skeleton returned for human heart) and verify label clarity/scientific relevance.
* **Fallback Hierarchy**: Approved web image -> secondary provider -> existing procedural SVG/Matplotlib diagram -> AI illustration with Pillow/SVG rendered labels -> text-only explanation (never decorative filler).
* **PDF Placement**: Block-ID / section-anchored inline embedding immediately beneath the relevant topic, with figure numbers, captions, and an `Image Sources and References` attribution table.

## 4. Machine Learning & Evaluation (`ml_engine/`)
* **Low-RAM Classical & Hybrid ML**: `scikit-learn` TF-IDF + LogisticRegression / LinearSVC classifiers for subject, chapter, intent, and CBSE difficulty classification (`Basic`, `Intermediate`, `Advanced`, `CBSE Board`), seamlessly falling back to Gemini when confidence is low.
* **Feedback & Controlled Training**: Telegram feedback stored in `student_feedback`; only human-verified samples enter curated datasets; offline training pipeline enforces train/val/test split, baseline comparison, `model_registry.py` versioning, and rollback before deployment.
* **Continuous Evaluation**: 200+ question Class 10 benchmark dataset across Mathematics, Science, Social Science, English, and Hindi measuring accuracy, NCERT alignment, Recall@K/MRR, image relevance, and PyMuPDF layout quality.
