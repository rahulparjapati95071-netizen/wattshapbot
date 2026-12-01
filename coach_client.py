"""Client layer connecting Telegram/WhatsApp commands & doubts to CBSE Class 10 AI Study Coach."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote
import requests

from coach_formatter import days_until_board_exam, format_coach_reply

logger = logging.getLogger("study_coach_bot.client")

DEFAULT_API_BASE = "https://cbse-ai-study-coach-4g8s.onrender.com/api"
DEFAULT_WEB_URL = "https://cbse-ai-study-coach-cbqj.vercel.app"
REQUEST_TIMEOUT_SECONDS = 40
IMAGE_TIMEOUT_SECONDS = 30

LIVE_WEB_SEARCH_REGEX = re.compile(
    r"\b(latest|recent|current|update|updates|pattern|blueprint|marking\s*scheme|"
    r"sample\s*paper|datesheet|date\s*sheet|time\s*table|timetable|syllabus|"
    r"circular|notification|news|result|results|2026|2027|"
    r"search\s*web|web\s*search|google\s*search|online\s*search)\b",
    re.IGNORECASE,
)


def needs_live_web_search(text: str) -> bool:
    """Return True when the student asks for latest CBSE news, patterns, or web search."""
    return bool(text and LIVE_WEB_SEARCH_REGEX.search(text))


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def load_dotenv_if_present(env_path: str | Path | None = None) -> None:
    """Load key=value pairs from .env (and local freellmapi-keys.env if no path given)."""
    if env_path is not None:
        _load_env_file(Path(env_path))
        return
    _load_env_file(Path(__file__).resolve().with_name(".env"))
    _load_env_file(Path.home() / "freellmapi-keys.env")


@dataclass(frozen=True)
class CoachSettings:
    """Runtime settings for the CBSE Class 10 AI Study Coach bridge."""

    api_base: str
    web_app_url: str
    gemini_api_key: str = ""
    google_backup_key: str = ""
    nvidia_api_key: str = ""
    freellm_api_url: str = ""
    freellm_api_key: str = ""

    @classmethod
    def from_env(cls) -> "CoachSettings":
        load_dotenv_if_present()
        primary_gemini = (
            os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_KEY") or ""
        ).strip()
        return cls(
            api_base=os.environ.get("COACH_API_BASE", DEFAULT_API_BASE).rstrip("/"),
            web_app_url=os.environ.get("WEB_APP_URL", DEFAULT_WEB_URL).rstrip("/"),
            gemini_api_key=primary_gemini,
            google_backup_key=os.environ.get("GOOGLE_KEY", "").strip(),
            nvidia_api_key=os.environ.get("NVIDIA_KEY", "").strip(),
            freellm_api_url=os.environ.get("FREELLM_API_URL", "").strip().rstrip("/"),
            freellm_api_key=os.environ.get("FREELLM_API_KEY", "").strip(),
        )


def build_menu_text(web_url: str) -> str:
    """Build the interactive command menu for Class 10 students."""
    days_left = days_until_board_exam()
    return (
        "*CBSE Class 10 AI Study Coach (2026–27)*\n"
        f"Board Exam Countdown (Feb 16, 2027): *{days_left} days left*\n\n"
        "*Commands:*\n"
        "• Send any *NCERT doubt* directly (e.g. _Explain Ohm's Law_)\n"
        "• *pyq* — Repeated CBSE Board PYQ + solution\n"
        "• *quiz* — Quick Board MCQ practice question\n"
        "• *notes <chapter>* — High-yield revision notes & flashcards\n"
        "• *pdf <topic>* — Create & download a formatted PDF file\n"
        "• *search <query>* — Live web search for latest pattern & questions\n"
        "• *image <prompt>* — Create a study diagram or illustration\n"
        "• *plan* — Today's Class 10 revision target\n"
        "• *app* — Direct links to Notes, Visual & Test Studios\n"
        "• *Send a Photo* — Notebook / homework doubt scan\n\n"
        f"Full Web App: {web_url}"
    )


def build_app_links_text(web_url: str) -> str:
    """Return direct links to all CBSE Class 10 AI Study Coach studios."""
    return (
        "*CBSE Class 10 AI Study Coach — All Studios*\n\n"
        f"• Home Dashboard: {web_url}/dashboard\n"
        f"• AI Tutor Studio (PDF/Voice/Export): {web_url}/ai-coach\n"
        f"• Notes & Flashcards Studio: {web_url}/notes-studio\n"
        f"• AI Visual & Video Diagrams: {web_url}/visual-studio\n"
        f"• Board Tests & 10-Yr PYQ Bank: {web_url}/tests\n"
        f"• Revision & Daily Planner: {web_url}/revision\n"
        f"• Settings: {web_url}/settings"
    )


def _call_gemini(
    parts: list[dict[str, Any]],
    api_key: str,
    use_search: bool = False,
    json_mode: bool = False,
) -> str:
    """Call Gemini Flash models with fallback (optionally with Google Search or JSON output)."""
    payload: dict[str, Any] = {"contents": [{"parts": parts}]}
    if use_search:
        payload["tools"] = [{"google_search": {}}]
    if json_mode:
        payload["generationConfig"] = {
            "responseMimeType": "application/json",
            "temperature": 0.2,
            "maxOutputTokens": 8192,
        }

    last_exc: Exception | None = None
    for model_name in ("gemini-2.5-flash", "gemini-flash-lite-latest"):
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={api_key}"
        )
        try:
            response = requests.post(
                endpoint,
                json=payload,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            data = response.json()
            candidates = data.get("candidates") or []
            if not candidates:
                continue

            cand = candidates[0]
            resp_parts = (cand.get("content") or {}).get("parts") or []
            text = "\n".join(str(p.get("text", "")) for p in resp_parts if p.get("text")).strip()

            if use_search and text:
                chunks = ((cand.get("groundingMetadata") or {}).get("groundingChunks")) or []
                sources: list[str] = []
                seen_urls: set[str] = set()
                for chunk in chunks:
                    web = chunk.get("web") or {}
                    uri = str(web.get("uri", "")).strip()
                    title = str(web.get("title", "")).strip() or uri
                    if uri and uri not in seen_urls:
                        seen_urls.add(uri)
                        sources.append(f"• {title}: {uri}")
                    if len(sources) >= 3:
                        break
                if sources:
                    text = f"{text}\n\n*Sources:*\n" + "\n".join(sources)

            if text:
                return text
        except Exception as exc:
            last_exc = exc
            logger.warning("Gemini model %s failed: %s", model_name, exc)

    if last_exc:
        raise last_exc
    return ""


def _call_nvidia(prompt: str, api_key: str) -> str:
    """Call NVIDIA NIM chat completions as a free LLM fallback."""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    try:
        resp = requests.post(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            headers=headers,
            json={
                "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "max_tokens": 2048,
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        msg = ((resp.json().get("choices") or [{}])[0]).get("message") or {}
        return str(msg.get("content") or "").strip()
    except Exception:
        logger.warning("NVIDIA NIM fallback failed.", exc_info=True)
    return ""


def _gemini_keys(settings: CoachSettings) -> list[str]:
    keys: list[str] = []
    for k in (settings.gemini_api_key, settings.google_backup_key):
        if k and k not in keys:
            keys.append(k)
    return keys


def ask_study_coach_api(
    prompt: str,
    settings: CoachSettings,
    use_search: bool = False,
    reply_context: str = "",
) -> str:
    """Generate an NCERT-aligned CBSE Class 10 reply (Gemini + Search, NVIDIA, or Render)."""
    enable_search = use_search or needs_live_web_search(prompt)
    trimmed_ctx = (reply_context or "").strip()[:3500]
    request_block = (
        f'Replied-to message context:\n"""\n{trimmed_ctx}\n"""\n\nStudent follow-up request: {prompt}'
        if trimmed_ctx
        else f"Student request: {prompt}"
    )
    coach_prompt = (
        "You are CBSE Class 10 AI Study Coach (2026-27 NCERT syllabus). "
        "Reply in clear, concise, student-friendly English (unless the student explicitly "
        "writes in Hindi or asks for Hindi). Never return JSON, raw LaTeX ($ or $$ or backslash "
        "commands like \\frac, \\text, \\parallel, \\triangle), ### headings, --- dividers, or "
        "**double asterisks**. Use ONLY plain Telegram-friendly formatting (*single asterisks* "
        "for bold headings/key terms, • bullet points, fractions like AD/DB, and Unicode symbols "
        "like CO₂, H₂O, ∥, △, ∠, ⊥, →, ², √, ∴, °, θ, π). Include a brief Examiner Tip when helpful.\n\n"
        f"{request_block}"
    )

    for api_key in _gemini_keys(settings):
        try:
            answer = _call_gemini([{"text": coach_prompt}], api_key, use_search=enable_search)
            if answer:
                return format_coach_reply(answer)
        except Exception:
            logger.warning("Gemini call failed; trying next provider.", exc_info=True)

    if settings.nvidia_api_key:
        nv_answer = _call_nvidia(coach_prompt, settings.nvidia_api_key)
        if nv_answer:
            return format_coach_reply(nv_answer)

    url = f"{settings.api_base}/ai/demo-chat"
    english_prompt = (
        f"{request_block}\n\n"
        "[Instruction: Reply in clear CBSE Class 10 English unless the student asked in Hindi. "
        "Do not use Hinglish.]"
    )
    response = requests.post(
        url,
        json={"message": english_prompt},
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    data = response.json()
    raw_reply = (data.get("data") or {}).get("reply") or data.get("reply") or ""
    return format_coach_reply(str(raw_reply))


def _decode_data_url_image(data_url: str) -> tuple[bytes, str] | None:
    match = re.match(r"^data:(image/(?:png|jpeg|jpg|webp));base64,(.+)$", data_url.strip(), re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    mime = match.group(1).lower().replace("image/jpg", "image/jpeg")
    return base64.b64decode(match.group(2)), mime


def generate_study_image(prompt: str, settings: CoachSettings) -> tuple[bytes, str, str]:
    """Generate a raster image (PNG/JPEG) via FreeLLM, Gemini, Web App Studio, or Pollinations."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise ValueError("Image prompt cannot be empty.")

    # 1. Local/configured FreeLLMAPI image router
    if settings.freellm_api_url:
        try:
            headers = {"Content-Type": "application/json"}
            if settings.freellm_api_key:
                headers["Authorization"] = f"Bearer {settings.freellm_api_key}"
            resp = requests.post(
                f"{settings.freellm_api_url}/images/generations",
                headers=headers,
                json={"prompt": clean_prompt, "model": "auto"},
                timeout=12,
            )
            if resp.ok:
                item = ((resp.json().get("data") or [{}])[0])
                if item.get("b64_json"):
                    return base64.b64decode(item["b64_json"]), "image/jpeg", "FreeLLM AI"
                if item.get("url"):
                    img_resp = requests.get(item["url"], timeout=IMAGE_TIMEOUT_SECONDS)
                    if img_resp.ok and img_resp.content:
                        mime = img_resp.headers.get("content-type", "image/jpeg").split(";")[0]
                        return img_resp.content, mime, "FreeLLM AI"
        except Exception:
            logger.warning("FreeLLM image router unavailable; trying next provider.", exc_info=True)

    # 2. Gemini native image generation models
    for api_key in _gemini_keys(settings):
        for model_name in ("gemini-2.5-flash-image", "gemini-3.1-flash-image"):
            try:
                resp = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}",
                    json={
                        "contents": [{"parts": [{"text": clean_prompt}]}],
                        "generationConfig": {"responseModalities": ["IMAGE"]},
                    },
                    timeout=IMAGE_TIMEOUT_SECONDS,
                )
                if resp.ok:
                    parts = (((resp.json().get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
                    for p in parts:
                        inline = p.get("inlineData") or p.get("inline_data")
                        if inline and inline.get("data"):
                            mime = str(inline.get("mimeType") or inline.get("mime_type") or "image/png")
                            return base64.b64decode(inline["data"]), mime, model_name
            except Exception:
                logger.warning("Gemini image model %s failed.", model_name, exc_info=True)

    # 3. Study Coach Web App Visual Studio endpoint (raster outputs only)
    try:
        resp = requests.post(
            f"{settings.api_base}/media/image",
            json={"prompt": clean_prompt, "tool": "ai-illustration-generator"},
            timeout=15,
        )
        if resp.ok:
            image_url = str((resp.json().get("data") or resp.json()).get("url") or "").strip()
            decoded = _decode_data_url_image(image_url)
            if decoded:
                return decoded[0], decoded[1], "Study Coach Visual Studio"
            if image_url.startswith("http"):
                img_resp = requests.get(image_url, timeout=IMAGE_TIMEOUT_SECONDS)
                ctype = img_resp.headers.get("content-type", "").lower()
                if img_resp.ok and ctype.startswith("image/") and "svg" not in ctype:
                    return img_resp.content, ctype.split(";")[0], "Study Coach Visual Studio"
    except Exception:
        logger.warning("Web app /media/image fallback unavailable.", exc_info=True)

    # 4. Pollinations FLUX (free, works from both local PC and Render cloud)
    enhanced = (
        f"CBSE Class 10 educational textbook diagram or clear illustration of {clean_prompt}, "
        "high detail, clean visual, bright readable layout"
    )
    poll_url = (
        f"https://image.pollinations.ai/prompt/{quote(enhanced)}"
        "?width=1024&height=768&nologo=true"
    )
    poll_resp = requests.get(poll_url, timeout=IMAGE_TIMEOUT_SECONDS)
    poll_resp.raise_for_status()
    mime = poll_resp.headers.get("content-type", "image/jpeg").split(";")[0]
    return poll_resp.content, mime, "Pollinations AI"


def generate_study_pdf(
    topic: str,
    settings: CoachSettings,
    source_context: str = "",
) -> tuple[bytes, str]:
    """Generate structured CBSE Class 10 study content and render a premium A4 PDF."""
    from pdf_generator import build_study_pdf
    from pdf_templates import detect_document_type, detect_subject

    clean_topic = (topic or "").strip()
    if not clean_topic:
        raise ValueError("PDF topic cannot be empty.")

    subject_hint = detect_subject(clean_topic)
    doc_type_hint = detect_document_type(clean_topic)
    context_block = (
        f"\nReference content from student's replied message (use this as primary source material):\n"
        f'"""\n{source_context.strip()[:3500]}\n"""\n'
        if (source_context or "").strip()
        else ""
    )

    structured_prompt = (
        f"Create a concise, complete, publication-quality CBSE Class 10 (2026-27 NCERT syllabus) "
        f"{doc_type_hint} on '{clean_topic}' (Subject: {subject_hint}).\n"
        f"{context_block}"
        "Return ONLY valid JSON matching this schema (no markdown fences, no chat greetings, keep fields concise so JSON completes without truncation):\n"
        "{\n"
        '  "title": "Clean Formal Title (e.g. CBSE Class 10 Mathematics - Complete Formula Sheet)",\n'
        '  "subject": "Mathematics | Science | Social Science | English | Hindi | Information Technology | Computer Applications | Sanskrit",\n'
        '  "sub_discipline": "Optional e.g. Physics | Chemistry | Biology | History | Geography | Political Science | Economics",\n'
        '  "document_type": "Formula Sheet | Study Notes | Revision Notes | Question Bank",\n'
        '  "overview": "1-2 crisp academic overview sentences.",\n'
        '  "sections": [\n'
        "    {\n"
        '      "heading": "1. Section Title",\n'
        '      "blocks": [\n'
        '        {"type": "subheading", "title": "Optional Subheading"},\n'
        '        {"type": "paragraph", "text": "..."},\n'
        '        {"type": "definition", "term": "...", "definition": "...", "example": "..."},\n'
        '        {"type": "formula", "name": "Formula Name", "latex": "x = \\\\frac{-b \\\\pm \\\\sqrt{b^2 - 4ac}}{2a}", "note": "Short variable key"},\n'
        '        {"type": "reaction", "name": "Reaction Name", "equation": "6\\\\mathrm{CO}_2 + 6\\\\mathrm{H}_2\\\\mathrm{O} \\\\rightarrow \\\\mathrm{C}_6\\\\mathrm{H}_{12}\\\\mathrm{O}_6 + 6\\\\mathrm{O}_2", "conditions": "Sunlight, Chlorophyll", "explanation": "..."},\n'
        '        {"type": "diagram", "title": "...", "diagram_key": "human_heart | photosynthesis | digestive_system | respiratory_system | excretory_system | nephron | ohms_law | concave_mirror | right_triangle | parabola | marianne_germania | europe_unification", "caption": "...", "labels": ["..."]},\n'
        '        {"type": "table", "caption": "...", "headers": ["Col1", "Col2"], "rows": [["a", "b"]]},\n'
        '        {"type": "timeline", "title": "...", "events": [{"year": "1919", "event": "..."}]},\n'
        '        {"type": "grammar", "rule": "...", "structure": "...", "examples": ["..."]},\n'
        '        {"type": "letter", "title": "Formal Letter Format", "sender": "...", "date": "...", "receiver": "...", "subject": "...", "salutation": "...", "body": ["..."], "sign_off": "..."},\n'
        '        {"type": "bullets", "items": ["..."]},\n'
        '        {"type": "qa", "marks": "3M", "question": "...", "formula": "", "steps": ["..."], "answer": "..."},\n'
        '        {"type": "warning", "title": "Common Mistake", "content": "..."},\n'
        '        {"type": "exam_tip", "title": "Examiner Tip", "content": "..."}\n'
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "Strict rules:\n"
        "- In 'latex' fields, put ONLY pure math expressions (NO English prose like 'To find roots'); put labels in 'name'.\n"
        "- Never use \\left, \\right, or HTML tags like <br>. Always double-escape LaTeX backslashes in JSON.\n"
        "- Mathematics: cover key NCERT concepts with 'formula' blocks (use \\frac, \\sqrt, \\pm, ^2, subscripts), a trig/stats/mensuration 'table', and solved 'qa' examples with 'steps'.\n"
        "- Science: use 'definition', 'reaction', 'formula', 'diagram' (use digestive_system, respiratory_system, human_heart, excretory_system, nephron, photosynthesis, ohms_law, concave_mirror when relevant), 'bullets', and 'qa' blocks. Follow Class 10 NCERT strictly: distinguish maintenance life processes (Nutrition, Respiration, Transportation, Excretion) from growth/reproduction, and describe aerobic vs anaerobic respiration via the 3-carbon pyruvate pathway and large vs small energy release (never invent '38 ATP' for Class 10).\n"
        "- Social Science: structure History/Geography/Civics/Economics with 'timeline' (key dates & significance), comparison 'table' (e.g. Unification architects, soil types), 'diagram' (marianne_germania or europe_unification when relevant), 'definition' cards, and 'qa' blocks formatted as numbered marking points for 3M/5M questions.\n"
        "- English/Hindi: use 'grammar', 'letter' (for writing tasks), 'bullets', 'table', and 'qa' blocks (use proper Devanagari Unicode for Hindi).\n"
        "Keep every equation mathematically accurate and JSON compact."
    )

    raw_doc = ""
    for api_key in _gemini_keys(settings):
        try:
            raw_doc = _call_gemini([{"text": structured_prompt}], api_key, json_mode=True)
            if raw_doc:
                break
        except Exception:
            logger.warning("Structured JSON Gemini PDF call failed; trying next provider.", exc_info=True)

    if not raw_doc and settings.nvidia_api_key:
        raw_doc = _call_nvidia(structured_prompt, settings.nvidia_api_key)

    if not raw_doc:
        fallback_prompt = (
            f"Create formal, complete CBSE Class 10 study material on '{clean_topic}' "
            "with clear headings, formulas, tables, solved examples, and an Examiner Tip. "
            "Do not include chat greetings."
        )
        raw_doc = (
            ask_study_coach_api(fallback_prompt, settings, reply_context=source_context)
            if (source_context or "").strip()
            else ask_study_coach_api(fallback_prompt, settings)
        )

    return build_study_pdf(clean_topic, raw_doc)


def _strip_slash_and_mention(user_text: str) -> str:
    normalized = (user_text or "").strip().lstrip("/")
    if "@" in normalized.split(" ", 1)[0]:
        cmd_part, *rest = normalized.split(" ", 1)
        normalized = cmd_part.split("@", 1)[0] + (f" {rest[0]}" if rest else "")
    return normalized.strip()


def extract_pdf_topic(user_text: str) -> str | None:
    """Return topic if user asked to create a PDF, empty string if bare /pdf, else None."""
    raw = (user_text or "").strip()
    if not raw:
        return None
    normalized = _strip_slash_and_mention(raw)
    lowered = normalized.lower()

    if raw.startswith("/") and (lowered == "pdf" or lowered.startswith("pdf ")):
        return normalized[3:].strip()
    if lowered == "pdf":
        return ""
    if lowered.startswith("pdf "):
        return normalized[4:].strip()

    match = re.match(
        r"^(?:please\s+)?(?:make|create|generate|prepare|give|build|export)\s+(?:an?\s+)?"
        r"(?:(.*?)\s+)?pdf(?:\s+(?:file|notes|document))?(?:\s+(?:of|on|for|about))?\s*(.*)$",
        raw,
        re.IGNORECASE,
    )
    if match:
        prefix = (match.group(1) or "").strip(" .:-")
        suffix = (match.group(2) or "").strip(" .:-")
        combined = " ".join(part for part in (prefix, suffix) if part).strip()
        return combined or ""
    return None


def extract_image_prompt(user_text: str) -> str | None:
    """Return prompt if user asked to create an image/diagram, empty string if bare /image, else None."""
    raw = (user_text or "").strip()
    if not raw:
        return None
    normalized = _strip_slash_and_mention(raw)
    lowered = normalized.lower()

    if raw.startswith("/") and (lowered in {"image", "img"} or lowered.startswith(("image ", "img "))):
        return normalized.split(" ", 1)[1].strip() if " " in normalized else ""
    if lowered in {"image", "img"}:
        return ""
    if lowered.startswith(("image ", "img ")):
        return normalized.split(" ", 1)[1].strip()

    match = re.match(
        r"^(?:please\s+)?(?:(?:create|make|generate|draw|show)\s+(?:an?\s+)?"
        r"(?:image|picture|photo|diagram|illustration)(?:\s+(?:of|for|on|about))?\s+|"
        r"draw\s+(?:an?\s+)?)(.+)$",
        raw,
        re.IGNORECASE,
    )
    if match:
        return match.group(1).strip(" .:-")
    return None


def _ask_coach(
    prompt: str,
    settings: CoachSettings,
    *,
    use_search: bool = False,
    reply_context: str = "",
) -> str:
    kwargs: dict[str, Any] = {}
    if use_search:
        kwargs["use_search"] = True
    if (reply_context or "").strip():
        kwargs["reply_context"] = reply_context.strip()
    return ask_study_coach_api(prompt, settings, **kwargs)


def route_user_text(
    user_text: str,
    settings: CoachSettings,
    reply_context: str = "",
) -> str:
    """Map Telegram/WhatsApp slash commands or natural questions to Study Coach responses."""
    raw = (user_text or "").strip()
    normalized = _strip_slash_and_mention(raw)
    lowered = normalized.lower().strip()

    if not raw or lowered in {"hi", "hello", "hey", "start", "menu", "help", "?"}:
        return build_menu_text(settings.web_app_url)

    if lowered in {"app", "links", "studio", "studios", "website"}:
        return build_app_links_text(settings.web_app_url)

    if lowered in {"plan", "countdown", "target", "revision"}:
        days_left = days_until_board_exam()
        prompt = (
            f"Today is {days_left} days before CBSE Class 10 Board Exam (Feb 16, 2027). "
            "Give a short, practical today's revision target covering Maths, Science, and SST "
            "plus 1 spaced-repetition tip in crisp bullet points."
        )
        return _ask_coach(prompt, settings, reply_context=reply_context)

    if lowered == "pyq" or lowered.startswith("pyq "):
        topic = normalized[3:].strip()
        focus = f" on '{topic}'" if topic else " from Mathematics or Science"
        prompt = (
            f"Give 1 high-probability repeated CBSE Class 10 Board PYQ{focus} (2–3 marks) "
            "with year tag, step-by-step model solution, and marking scheme tip."
        )
        return _ask_coach(prompt, settings, reply_context=reply_context)

    if lowered == "quiz" or lowered.startswith("quiz "):
        topic = normalized[4:].strip()
        focus = f" on '{topic}'" if topic else " from CBSE Class 10 Science or Maths"
        prompt = (
            f"Give 1 CBSE Class 10 Board Section-A MCQ{focus} with 4 options (A, B, C, D), "
            "followed by the correct option and a crisp 2-line explanation."
        )
        return _ask_coach(prompt, settings, reply_context=reply_context)

    if lowered == "notes":
        if (reply_context or "").strip():
            prompt = (
                "Create 10-minute high-yield CBSE Class 10 revision notes based on the "
                "replied-to message with key formulas/definitions, 2 quick recall flashcards, "
                "and 1 board tip."
            )
            return _ask_coach(prompt, settings, reply_context=reply_context)
        return (
            "Which chapter do you want rapid revision notes for? Send a command like:\n"
            "`/notes Quadratic Equations`\n"
            "`/notes Carbon and its Compounds`\n"
            "`/notes Nationalism in India`"
        )

    if lowered.startswith("notes "):
        topic = normalized[6:].strip()
        prompt = (
            f"Create 10-minute high-yield CBSE Class 10 revision notes for '{topic}' "
            "with key formulas/definitions, 2 quick recall flashcards, and 1 board tip."
        )
        return _ask_coach(prompt, settings, reply_context=reply_context)

    if lowered in {"search", "web"}:
        return (
            "What do you want me to search on the web? Send a query like:\n"
            "`/search CBSE Class 10 2026-27 latest exam pattern`\n"
            "`/search CBSE Class 10 Science sample paper questions`"
        )

    if lowered.startswith(("search ", "web ")):
        query = normalized.split(" ", 1)[1].strip()
        prompt = (
            f"Search the web for the latest, accurate CBSE Class 10 information on: '{query}'. "
            "Highlight any latest exam pattern, competency/case-based question weightage, or recent updates."
        )
        return _ask_coach(prompt, settings, use_search=True, reply_context=reply_context)

    return _ask_coach(raw, settings, reply_context=reply_context)


def inspect_homework_file(
    file_bytes: bytes,
    mime_type: str,
    caption: str,
    settings: CoachSettings,
    filename: str = "",
    reply_context: str = "",
) -> str:
    """Solve or explain an uploaded homework image, PDF, or text file with clean formatting."""
    normalized_mime = (mime_type or "image/jpeg").split(";", 1)[0].strip().lower()
    if normalized_mime.startswith("text/") or filename.lower().endswith((".txt", ".md", ".csv")):
        text_body = file_bytes.decode("utf-8", errors="replace").strip()
        if not text_body:
            return "The uploaded text file is empty. Please send a file with your question or notes."
        file_label = f"Uploaded file ({filename})" if filename else "Uploaded text file"
        prompt = (
            f"{file_label} content:\n\"\"\"\n{text_body[:15000]}\n\"\"\"\n\n"
            f"Student instruction: {caption or 'Explain or solve this Class 10 study material step by step.'}"
        )
        return _ask_coach(prompt, settings, reply_context=reply_context)

    keys = _gemini_keys(settings)
    if not keys:
        return (
            "File received! To enable direct homework photo and file scanning, set `GEMINI_API_KEY` "
            f"on the server, or upload your photo in Notes Studio Homework Scanner:\n"
            f"{settings.web_app_url}/notes-studio\n\n"
            "Or type your question here as text and I will solve it step by step!"
        )

    file_desc = f"file ({filename}, {normalized_mime})" if filename else (
        "PDF document" if normalized_mime == "application/pdf" else "notebook/homework image"
    )
    trimmed_ctx = (reply_context or "").strip()[:2500]
    ctx_block = f'\nReplied-to context:\n"""\n{trimmed_ctx}\n"""\n' if trimmed_ctx else ""
    prompt = (
        f"You are CBSE Class 10 AI Study Coach. Read the student's {file_desc} "
        "carefully and provide an NCERT-aligned step-by-step solution, key formulas, and a brief "
        "Examiner Tip in clear, concise English (unless the note asks for another language). "
        "CRITICAL FORMATTING RULES: Never return JSON. Never output raw LaTeX ($ or $$ or "
        "backslash commands like \\text, \\frac, \\parallel, \\triangle, \\angle, \\sqrt, \\cdot). "
        "Never use ### headings, --- horizontal rules, or **double asterisks**. "
        "Write clean Telegram-friendly chat text using *single asterisks* only for bold headings/terms, "
        "• for bullets, plain fractions like AD/DB, and Unicode symbols (∥, △, ∠, ⊥, ≅, ², ³, √, "
        "×, ÷, ±, °, θ, π, →, ∴, CO₂, H₂O)."
        f"{ctx_block}\n"
        f"Student note: {caption or 'Solve or explain this Class 10 question step by step.'}"
    )
    parts = [
        {"text": prompt},
        {
            "inline_data": {
                "mime_type": normalized_mime,
                "data": base64.b64encode(file_bytes).decode("ascii"),
            }
        },
    ]

    last_exc: Exception | None = None
    for api_key in keys:
        try:
            answer = _call_gemini(parts, api_key)
            if answer:
                return format_coach_reply(answer)
        except Exception as exc:
            last_exc = exc
            logger.warning("Gemini file inspection failed; trying next key.", exc_info=True)

    if last_exc:
        raise last_exc
    return "The file isn't clear enough. Please send a clearer photo/file or type the question."


def inspect_homework_image(
    image_bytes: bytes,
    mime_type: str,
    caption: str,
    settings: CoachSettings,
    reply_context: str = "",
) -> str:
    """Solve a homework photo via Gemini Vision if configured, else guide cleanly."""
    return inspect_homework_file(
        image_bytes,
        mime_type or "image/jpeg",
        caption,
        settings,
        reply_context=reply_context,
    )
