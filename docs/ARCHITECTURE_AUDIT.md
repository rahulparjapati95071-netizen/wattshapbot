# Architecture Audit — CBSE Class 10 AI Study Coach

**Audit Date:** 2026-12-10  
**Repository:** `whatsapp-stock-bot` (`origin`: `https://github.com/rahulparjapati95071-netizen/wattshapbot.git`)  
**Baseline Commit:** `6c26566` (`baseline-pre-upgrade` tag / `backup/pre-upgrade` branch)  
**Baseline Tests:** `65 passed, 1 warning` via `pytest -q` (external APIs mocked in unit/integration tests)

---

## 1. Verified Existing Technology Stack & Production State

| Layer | Verified Implementation |
| :--- | :--- |
| **Runtime & Server** | Python (`3.12.7` in `render.yaml`, `3.14` in local `.venv`), FastAPI `>=0.115.0`, Uvicorn `>=0.32.0` (`app.py`) |
| **Bot Interface** | Telegram Bot API via `requests` (`telegram_bot.py`) + Meta WhatsApp Cloud API (`whatsapp_cloud.py`) |
| **AI Providers** | Google Gemini (`gemini-2.5-flash`, `gemini-flash-lite-latest`, `gemini-2.5-flash-image`, `gemini-3.1-flash-image`), NVIDIA NIM (`nemotron-3.5-lightning-30b-a3b`), Study Coach API (`COACH_API_BASE/ai/demo-chat`), Pollinations AI, optional FreeLLM |
| **PDF & Visuals** | `fpdf2 >= 2.8.0`, `uharfbuzz >= 0.40.0`, `pypdf >= 5.0.0`, `matplotlib >= 3.9.0`, `Pillow`, `pymupdf` (installed in `.venv` but omitted from `requirements.txt`), bundled `NotoSans` + `NotoSansDevanagari` TTF fonts |
| **Live Telegram Bot** | `@cbse_class10_coach_bot` (ID `9216728613`), webhook `https://wattshapbot.onrender.com/telegram/webhook`, 10 commands registered, `pending_update_count = 0` |
| **Live Health Checks** | `https://wattshapbot.onrender.com/health` (`200 ok`), `https://cbse-ai-study-coach-4g8s.onrender.com/api/health` (`200 online`), `https://cbse-ai-study-coach-cbqj.vercel.app` (`200`) |

---

## 2. Directory & Module Inventory (Verified)

### Root Modules
* `app.py` (155 lines): FastAPI server, lifespan Telegram webhook registration, `/health`, Meta WhatsApp `/webhook` GET/POST, Telegram `/telegram/webhook` POST using `BackgroundTasks`.
* `telegram_bot.py` (1,118 lines): `TelegramEvent` normalization (text, photo, document, voice/audio, callback, `/id`, reply-to & quote extraction), inline keyboard menu, HTML formatter (`whatsapp_md_to_telegram_html`), chunking (`3900` chars), progress status messages, local `getUpdates` polling (`run_polling`), in-memory `_SEEN_UPDATE_IDS` (max 2,048) and `_RECENT_CHAT_CONTEXTS` (max 500, 30-min TTL).
* `coach_client.py` (1,179 lines): `CoachSettings.from_env()`, command routing (`route_user_text`, `extract_pdf_topic`, `extract_image_prompt`), Gemini REST client + Google Search grounding, NVIDIA NIM fallback, `COACH_API_BASE/ai/demo-chat` fallback, image generation fallback chain, structured JSON PDF prompt + `generate_study_pdf`, multilingual audio intent classification (`understand_audio_with_intent`), homework file/photo inspection (`inspect_homework_file`, `inspect_homework_image`).
* `subject_engine.py` (818 lines): Keyword-based subject/sub-discipline/language/question-type classifier (`detect_question_profile`) and subject-specific prompt builder (`build_tutor_prompt`).
* `answer_validator.py` (198 lines): Strips `<thinking>`/`<internal_check>` tags and self-correction phrases, deduplicates paragraphs, prunes empty headings, applies NCERT Class 10 guards (e.g., `38 ATP`, 1848 German Dukes), checks residual LaTeX.
* `coach_formatter.py` (502 lines): LaTeX-to-Unicode converter (`latex_to_unicode`), Markdown pipe table formatter, message splitter (`split_whatsapp_message`), IST board exam countdown (`BOARD_EXAM_DATE = 2027-02-16`).
* `pdf_generator.py` (18 lines): Re-exports `pdf_engine.core.generator` and `pdf_validator` APIs.
* `pdf_templates.py` (769 lines): Block dataclasses (`ParagraphBlock`, `BulletBlock`, `DefinitionBlock`, `FormulaBlock`, `ReactionBlock`, `TableBlock`, `TimelineBlock`, `GrammarRuleBlock`, `LetterFormatBlock`, `DiagramBlock`, `QABlock`, `ExamTipBlock`, `WarningBlock`, `RevisionBoxBlock`), `detect_subject`, `detect_sub_discipline`, `detect_document_type`, and `parse_study_document`.
* `math_renderer.py` (486 lines): `\ce{...}` chemistry expansion, Matplotlib mathtext SVG/PNG rendering, Unicode fallback.
* `diagram_renderer.py` (641 lines): Procedural SVG & Matplotlib educational diagram engine (human heart, digestive, respiratory, nephron, photosynthesis, Ohm's law, concave mirror, right triangle, BPT, circle tangent, parabola, histogram, etc.) + raster image decoder.
* `whatsapp_cloud.py` (164 lines): Meta WhatsApp Cloud API HMAC-SHA256 verification and messaging helpers.

### `pdf_engine/`
* `core/design_system.py`, `core/font_manager.py` (with HarfBuzz Devanagari `/ActualText` span patch), `core/page_manager.py` (Cover + Dynamic TOC + running headers/footers), `core/layout_manager.py` (cards, tables, diagrams, equations), `core/academic_validator.py`, `core/pdf_validator.py` (PyMuPDF margin/clipping/blank-page validator with `pypdf` fallback), `core/generator.py`.
* `templates/`: `base.py`, `mathematics.py`, `science.py`, `sst.py`, `english.py`, `hindi.py`, `generic.py`.

### `image_research/`
* `types.py`, `chapter_detector.py`, `visual_planner.py` (static `_CHAPTER_VISUAL_PLANS`, `MAX_VISUALS_PER_PDF = 5`), `image_search.py` (Wikimedia Commons API, Openverse API, optional Bing Image Search API), `image_license.py`, `image_download.py` (SSRF protection, 6 MB limit), `image_validation.py` (Pillow format/dimension/aspect/Laplacian blur/watermark checks + SVG script sanitization), `image_relevance.py` (0–100 keyword/chapter/resolution/source heuristic), `image_cache.py` (disk `data/image_cache/index.json`, 14-day TTL), `diagram_fallback.py`, `pipeline.py` (16s research budget, inline `DiagramBlock` insertion + `Image Sources and References` table).

### `tests/`
* `test_coach_bot.py`, `test_image_research.py`, `test_pdf_engine.py`, `test_subject_engine_and_validation.py` (65 tests passing).

---

## 3. Identified Duplications, Limitations & Deployment Risks

1. **No Persistent Database**: Zero SQL/ORM layer. Update deduplication (`_SEEN_UPDATE_IDS`) and chat attachment context (`_RECENT_CHAT_CONTEXTS`) exist only in process RAM; image cache uses ephemeral container disk.
2. **Ephemeral Background Execution**: `app.py` uses FastAPI `BackgroundTasks` on a `plan: free` Render service, risking dropped PDF/AI jobs on container sleep, restart, or OOM.
3. **Security Gaps**: `TELEGRAM_WEBHOOK_SECRET` is empty in `.env` and optional in `app.py`; `WHATSAPP_APP_SECRET` is optional; no per-user rate limit, daily quota, or prompt-injection sanitizer for uploaded/retrieved documents.
4. **Duplicated Classification Logic**: Subject/chapter/discipline detection is split across `subject_engine.py`, `pdf_templates.py`, and `image_research/chapter_detector.py`.
5. **Large File Bug in Vision Inspection**: `coach_client.py` uploads >12 MB audio via Gemini Files API, whereas `inspect_homework_file` always base64-inlines PDFs/images regardless of size (up to 20 MB Telegram limit), risking payload failures.
6. **Missing `pymupdf` in `requirements.txt`**: Local `.venv` runs strict PyMuPDF bounding-box validation, but Render deploys without `pymupdf` and degrades to `pypdf` checks.
7. **Image Research Gaps vs. Target**: Static 5-visual cap (`_CHAPTER_VISUAL_PLANS`), no AI-generated per-topic visual requirements JSON for arbitrary topics, no Vision AI verification (keyword heuristic only), no persistent `educational_images` DB table.
8. **Missing Capabilities**: No RAG (`pgvector` + FTS + citations), no ML evaluation/benchmark framework, no student feedback capture, no REST APIs for the Next.js web app.
