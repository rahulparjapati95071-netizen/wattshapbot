# Educational Image Research & PDF Integration Guide

## End-to-End Pipeline
`SEARCH WEB -> LICENCE CHECK -> DOWNLOAD -> INTEGRITY & HASH CHECK -> VISION AI VERIFY -> DB & STORAGE CACHE -> INLINE PDF PLACEMENT -> PYMUPDF VALIDATION`

## Modules (`image_research/`)
* `visual_planner.py`: Extracts AI-specified `DiagramBlock` requirements plus curated NCERT chapter visuals (up to 10 visuals per PDF).
* `search_router.py` / `wikimedia_client.py` / `openverse_client.py`: Queries Wikimedia Commons API, Openverse API, and optional Bing Image Search API (no uncontrolled scraping).
* `licence_manager.py`: Strictly enforces open licences (`CC0`, `PDM`, `CC BY`, `CC BY-SA`, `GFDL`, `Open Educational`); rejects `NC`, `ND`, `All Rights Reserved`, and stock watermarks.
* `image_validator.py`: Validates Pillow decode integrity, min resolution (`360x200`), aspect ratio, Laplacian blur threshold, SVG script sanitization, SHA-256 content hashing, and Pillow legend label overlays.
* `image_ranker.py`: Combines deterministic topic/chapter scoring with `GeminiVisionVerifier` to reject mismatched images (e.g., human skeleton for human heart).
* `image_cache.py`: Caches verified assets locally and persists `educational_images` metadata + `StorageAdapter` objects.

## Fallback Hierarchy
1. Approved Wikimedia Commons / Openverse image
2. Secondary approved open provider
3. Procedural SVG / Matplotlib diagram (`diagram_renderer.py`)
4. AI illustration with Pillow-rendered labels
5. Text-only explanation (never irrelevant decorative images)
