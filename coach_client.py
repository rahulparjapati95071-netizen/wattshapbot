"""Client layer connecting Telegram/WhatsApp commands & doubts to CBSE Class 10 AI Study Coach."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import io
import json
import logging
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote
import requests

from answer_validator import validate_and_clean_answer
from coach_formatter import days_until_board_exam, format_coach_reply
from subject_engine import build_tutor_prompt, detect_question_profile

logger = logging.getLogger("study_coach_bot.client")

DEFAULT_API_BASE = "https://cbse-ai-study-coach-4g8s.onrender.com/api"
DEFAULT_WEB_URL = "https://cbse-ai-study-coach-cbqj.vercel.app"
REQUEST_TIMEOUT_SECONDS = 40
AUDIO_TIMEOUT_SECONDS = 60
IMAGE_TIMEOUT_SECONDS = 30
GEMINI_INLINE_MAX_BYTES = 12 * 1024 * 1024

_AUDIO_EXTENSIONS = (
    ".ogg", ".oga", ".opus", ".mp3", ".wav", ".m4a", ".aac",
    ".flac", ".aiff", ".webm", ".amr", ".wma",
)
_AUDIO_MIME_ALIASES = {
    "audio/mpeg": "audio/mp3",
    "audio/x-mpeg": "audio/mp3",
    "audio/x-mp3": "audio/mp3",
    "audio/opus": "audio/ogg",
    "application/ogg": "audio/ogg",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/x-m4a": "audio/mp4",
    "audio/m4a": "audio/mp4",
    "audio/x-aac": "audio/aac",
    "audio/x-flac": "audio/flac",
    "audio/x-aiff": "audio/aiff",
}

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
        "• *Send a Photo* — Notebook / homework doubt scan\n"
        "• *Send Voice / Audio* — Ask in any language in the world\n\n"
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
    timeout_seconds: int = REQUEST_TIMEOUT_SECONDS,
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
                timeout=timeout_seconds,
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


def _call_nvidia(prompt: str, api_key: str, *, max_tokens: int = 4096) -> str:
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
                "max_tokens": max_tokens,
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
    """Generate an NCERT-aligned CBSE Class 10 reply (detect -> prompt -> generate -> validate)."""
    profile = detect_question_profile(prompt, reply_context=reply_context, has_media=False)
    if profile.needs_clarification and profile.clarification_message:
        return profile.clarification_message

    enable_search = use_search or needs_live_web_search(prompt)
    trimmed_ctx = (reply_context or "").strip()[:3500]
    request_block = (
        f'Replied-to message context:\n"""\n{trimmed_ctx}\n"""\n\nStudent follow-up request: {prompt}'
        if trimmed_ctx
        else f"Student request: {prompt}"
    )
    coach_prompt = build_tutor_prompt(prompt, profile, reply_context=reply_context, is_media=False)

    for api_key in _gemini_keys(settings):
        try:
            answer = _call_gemini([{"text": coach_prompt}], api_key, use_search=enable_search)
            if answer:
                return validate_and_clean_answer(answer, profile, question=prompt).cleaned_text
        except Exception:
            logger.warning("Gemini call failed; trying next provider.", exc_info=True)

    if settings.nvidia_api_key:
        nv_answer = _call_nvidia(coach_prompt, settings.nvidia_api_key)
        if nv_answer:
            return validate_and_clean_answer(nv_answer, profile, question=prompt).cleaned_text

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
    return validate_and_clean_answer(str(raw_reply), profile, question=prompt).cleaned_text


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
    *,
    progress_callback: Any | None = None,
    enable_web_search: bool = True,
) -> tuple[bytes, str]:
    """Generate structured CBSE Class 10 study content, enrich with verified educational visuals, and render A4 PDF."""
    from pdf_engine.core.generator import render_study_document_pdf
    from pdf_templates import clean_inline_prose, detect_document_type, detect_subject, parse_study_document

    clean_topic = (topic or "").strip()
    if not clean_topic:
        raise ValueError("PDF topic cannot be empty.")

    def _notify(msg: str) -> None:
        if callable(progress_callback):
            try:
                progress_callback(msg)
            except Exception:
                pass

    _notify("Preparing your chapter notes...")

    subject_hint = detect_subject(clean_topic)
    doc_type_hint = detect_document_type(clean_topic)
    context_block = (
        f"\nReference content from student's replied message (use this as primary source material):\n"
        f'"""\n{source_context.strip()[:3500]}\n"""\n'
        if (source_context or "").strip()
        else ""
    )

    structured_prompt = (
        f"Create a comprehensive, deeply detailed, publication-quality CBSE Class 10 (2026-27 NCERT syllabus) "
        f"{doc_type_hint} on '{clean_topic}' (Subject: {subject_hint}).\n"
        f"{context_block}"
        "Return ONLY valid JSON matching this schema (no markdown fences, no chat greetings; ensure valid complete JSON without truncation):\n"
        "{\n"
        '  "title": "Clean Formal Title (e.g. CBSE Class 10 History - Nationalism in India (Chapter 2))",\n'
        '  "subject": "Mathematics | Science | Social Science | English | Hindi | Information Technology | Artificial Intelligence | Computer Applications | Sanskrit",\n'
        '  "sub_discipline": "Optional e.g. Physics | Chemistry | Biology | History | Geography | Political Science | Economics",\n'
        '  "document_type": "Formula Sheet | Study Notes | Revision Notes | Question Bank",\n'
        '  "overview": "2-3 crisp academic overview sentences summarizing chapter scope and Board weightage.",\n'
        '  "sections": [\n'
        "    {\n"
        '      "heading": "1. Section Title",\n'
        '      "blocks": [\n'
        '        {"type": "subheading", "title": "Optional Subheading"},\n'
        '        {"type": "paragraph", "text": "..."},\n'
        '        {"type": "definition", "term": "...", "definition": "...", "example": "..."},\n'
        '        {"type": "formula", "name": "Formula Name", "latex": "x = \\\\frac{-b \\\\pm \\\\sqrt{b^2 - 4ac}}{2a}", "note": "Short variable key"},\n'
        '        {"type": "reaction", "name": "Reaction Name", "equation": "6\\\\mathrm{CO}_2 + 6\\\\mathrm{H}_2\\\\mathrm{O} \\\\rightarrow \\\\mathrm{C}_6\\\\mathrm{H}_{12}\\\\mathrm{O}_6 + 6\\\\mathrm{O}_2", "conditions": "Sunlight, Chlorophyll", "explanation": "..."},\n'
        '        {"type": "diagram", "title": "...", "diagram_key": "human_heart | photosynthesis | digestive_system | respiratory_system | excretory_system | nephron | ohms_law | concave_mirror | right_triangle | parabola | marianne_germania | europe_unification | bpt_triangle | circle_tangent | statistics_histogram | electrolysis_water | ph_scale | power_sharing | economic_sectors", "caption": "...", "labels": ["..."]},\n'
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
        "- Depth & Completeness: Cover the ENTIRE NCERT chapter thoroughly in 5-7 structured sections (never a brief 2-3 section summary). Include rich multi-point explanations, causes/effects/mechanisms, 3-5 key 'definition' cards, structured comparison 'table' or 'timeline' blocks, 1-2 'warning'/'exam_tip' boxes, and 3-5 solved Board 'qa' blocks (2M/3M/5M marking points).\n"
        "- Subject & Language: Always set 'subject' to the academic CBSE subject (e.g., 'Social Science' for History/Geography/Civics/Economics; 'Science' for Physics/Chemistry/Biology) — NEVER set 'subject' to 'Hindi' or 'English' merely because the explanation language is Hindi/English. If the student asked in Hindi or requested Hindi medium, write headings, prose, bullets, and Q&As in pure Devanagari Hindi while keeping 'subject' and 'sub_discipline' in English.\n"
        "- In 'latex' fields, put ONLY pure math expressions (NO English prose like 'To find roots'); put labels in 'name'.\n"
        "- Never use \\left, \\right, or HTML tags like <br>. Always double-escape LaTeX backslashes in JSON.\n"
        "- Mathematics: cover key NCERT concepts with 'formula' blocks (use \\frac, \\sqrt, \\pm, ^2, subscripts), a trig/stats/mensuration 'table', and solved 'qa' examples with 'steps'.\n"
        "- Science: use 'definition', 'reaction', 'formula', 'diagram' (use digestive_system, respiratory_system, human_heart, excretory_system, nephron, photosynthesis, ohms_law, concave_mirror, electrolysis_water, ph_scale when relevant), 'bullets', and 'qa' blocks. Follow Class 10 NCERT strictly: distinguish maintenance life processes (Nutrition, Respiration, Transportation, Excretion) from growth/reproduction, and describe aerobic vs anaerobic respiration via the 3-carbon pyruvate pathway and large vs small energy release (never invent '38 ATP' for Class 10).\n"
        "- Social Science: structure History/Geography/Civics/Economics with thorough NCERT sub-topics, 'timeline' (exact dates & significance), comparison 'table' (e.g. Non-Cooperation vs Civil Disobedience, Unification architects, soil types), 'diagram' (marianne_germania, europe_unification, power_sharing, economic_sectors when relevant), 'definition' cards, and 'qa' blocks formatted as numbered marking points for 3M/5M questions. For 'Nationalism in India' (भारत में राष्ट्रवाद), cover all 4 NCERT themes: First World War/Khilafat/Non-Cooperation, Differing Strands within the Movement (towns, Awadh peasants, Gudem Hills, Assam plantation workers), Civil Disobedience & Dandi Salt March + limits/Poona Pact, and Sense of Collective Belonging (crediting Abanindranath Tagore / अवनींद्रनाथ टैगोर for the 1905 Bharat Mata painting).\n"
        "- English/Hindi literature or grammar: use 'grammar', 'letter' (for writing tasks), 'bullets', 'table', and 'qa' blocks (use proper Devanagari Unicode for Hindi).\n"
        "Keep every fact, date, and equation NCERT-accurate."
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
        raw_doc = _call_nvidia(structured_prompt, settings.nvidia_api_key, max_tokens=6144)

    if not raw_doc:
        fallback_prompt = (
            f"Create formal, comprehensive, deeply detailed CBSE Class 10 study material on '{clean_topic}' "
            "covering all major NCERT sections with clear headings, key terms, dates/formulas, comparison tables, "
            "3M/5M solved board examples, and an Examiner Tip. Do not include chat greetings."
        )
        raw_doc = (
            ask_study_coach_api(fallback_prompt, settings, reply_context=source_context)
            if (source_context or "").strip()
            else ask_study_coach_api(fallback_prompt, settings)
        )

    doc = parse_study_document(clean_inline_prose(clean_topic) or "Study Notes", raw_doc)
    _notify("Finding relevant educational diagrams and checking sources...")
    try:
        from image_research.pipeline import enrich_study_document_with_visuals

        doc, _assets = enrich_study_document_with_visuals(
            doc,
            topic=clean_topic,
            enable_web_search=enable_web_search,
        )
    except Exception as exc:
        logger.warning("Visual research enrichment failed safely for '%s': %s", clean_topic, exc)

    _notify("Designing and validating your A4 PDF...")
    return render_study_document_pdf(doc, validate=True, enrich_visuals=False)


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
        rest = normalized[4:].strip()
        rest = re.sub(r"^(?:of|on|for|about)\s+", "", rest, flags=re.IGNORECASE).strip()
        return rest

    turn_match = re.match(
        r"^(?:please\s+)?(?:convert|turn|save|export)\s+(?:this(?:\s+(?:file|text|note|notes|document|audio|message))?|it)\s+"
        r"(?:to|into|as)\s+(?:an?\s+)?pdf(?:\s+(?:of|on|for|about))?\s*(.*)$",
        raw,
        re.IGNORECASE,
    )
    if turn_match:
        return (turn_match.group(1) or "").strip(" .:-")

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


def _is_audio_file(mime_type: str, filename: str = "") -> bool:
    normalized = (mime_type or "").split(";", 1)[0].strip().lower()
    lower_name = (filename or "").strip().lower()
    return (
        normalized.startswith("audio/")
        or normalized == "application/ogg"
        or lower_name.endswith(_AUDIO_EXTENSIONS)
    )


def _normalize_audio_mime_type(mime_type: str, filename: str = "") -> str:
    """Normalize Telegram audio MIME types into Gemini-accepted audio/* types."""
    cleaned = (mime_type or "").split(";", 1)[0].strip().lower()
    if cleaned in _AUDIO_MIME_ALIASES:
        return _AUDIO_MIME_ALIASES[cleaned]
    if cleaned.startswith("audio/"):
        return cleaned

    lower_name = (filename or "").strip().lower()
    ext_map = {
        ".mp3": "audio/mp3",
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
        ".flac": "audio/flac",
        ".aiff": "audio/aiff",
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
        ".oga": "audio/ogg",
        ".opus": "audio/ogg",
    }
    for ext, mapped in ext_map.items():
        if lower_name.endswith(ext):
            return mapped
    return "audio/ogg"


def _upload_gemini_media_file(file_bytes: bytes, mime_type: str, api_key: str) -> str:
    """Upload larger audio/media files via Gemini Files API and return the file URI."""
    resp = requests.post(
        f"https://generativelanguage.googleapis.com/upload/v1beta/files?uploadType=media&key={api_key}",
        headers={"Content-Type": mime_type},
        data=file_bytes,
        timeout=AUDIO_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()
    file_obj = data.get("file") or data
    uri = str(file_obj.get("uri") or "").strip()
    if not uri:
        raise ValueError("Gemini Files API did not return a file URI.")
    return uri


def _build_audio_prompt(caption: str, reply_context: str = "", filename: str = "") -> str:
    """Build a universal multilingual prompt so Gemini understands audio in any world language."""
    trimmed_ctx = (reply_context or "").strip()[:3000]
    ctx_block = (
        f'\nReplied-to message context:\n"""\n{trimmed_ctx}\n"""\n'
        if trimmed_ctx
        else ""
    )
    trimmed_caption = (caption or "").strip()
    caption_block = (
        f"Student text caption / follow-up instruction: {trimmed_caption}\n"
        if trimmed_caption
        else ""
    )
    source_label = f"audio file ({filename})" if filename else "voice/audio message"

    return (
        f"You are CBSE Class 10 AI Study Coach and a universal multilingual assistant.\n"
        f"Listen carefully to the attached {source_label}.\n\n"
        "Multilingual Understanding & Language Rules:\n"
        "1. The speaker may speak in ANY language or dialect in the world (English, Hindi, Bengali, "
        "Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Urdu, Sanskrit, Arabic, "
        "Spanish, French, German, Portuguese, Russian, Chinese, Japanese, Korean, Turkish, "
        "Indonesian, Swahili, or mixed/code-switched speech like Hinglish, etc.).\n"
        "2. Unless the speaker or the student's text caption explicitly asks to answer or translate "
        "into a different target language, ALWAYS reply in the EXACT SAME language spoken in the audio, "
        "using natural, fluent wording and proper native script.\n"
        "3. Start with 1 brief line confirming what you heard/understood (e.g. `*Heard:* \"...\"` "
        "or the natural equivalent in that language), then provide the complete answer.\n"
        "4. If the audio asks a CBSE Class 10 / academic question, solve or explain it clearly and "
        "step-by-step with accurate concepts and formulas. If it asks a general question, greeting, "
        "or translation, answer directly and helpfully.\n"
        "5. If the audio is silent, noise-only, or too unclear to understand, do NOT guess—politely "
        "say that the audio was unclear and ask for a clearer recording.\n\n"
        "Chat Formatting Rules:\n"
        "- Never return JSON, raw LaTeX ($ or $$ or \\frac), ### headings, --- rules, or **double asterisks**.\n"
        "- Use *single asterisks* for bold headings/key terms, • for bullets, numbered steps (1., 2., ...), "
        "and clean Unicode symbols (², ³, √, ×, ÷, ±, °, θ, π, →, ∴, CO₂, H₂O).\n"
        f"{ctx_block}"
        f"{caption_block}"
    )


@dataclass(frozen=True)
class AudioActionResult:
    """Normalized intent and/or direct response extracted from a voice/audio message."""

    action: str = "reply"  # "reply" | "pdf" | "image" | "search"
    target: str = ""
    transcript: str = ""
    reply_text: str = ""
    uses_attached_context: bool = False


def extract_text_from_document_bytes(
    file_bytes: bytes,
    mime_type: str,
    filename: str = "",
) -> str:
    """Extract clean plain text from an uploaded .txt/.md/.csv or PDF document."""
    if not file_bytes:
        return ""
    normalized = (mime_type or "").split(";", 1)[0].strip().lower()
    lower_name = (filename or "").strip().lower()

    if normalized.startswith("text/") or lower_name.endswith((".txt", ".md", ".csv")):
        return file_bytes.decode("utf-8", errors="replace").strip()

    if normalized == "application/pdf" or lower_name.endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(file_bytes))
            pages = [page.extract_text() or "" for page in reader.pages[:20]]
            return "\n\n".join(p.strip() for p in pages if p.strip()).strip()
        except Exception:
            logger.warning("Could not extract text from PDF %s", filename, exc_info=True)
            return ""
    return ""


def _build_audio_intent_prompt(
    caption: str,
    reply_context: str = "",
    filename: str = "",
) -> str:
    """Build a structured multimodal prompt that routes audio commands (PDF/image/search) or replies in any language."""
    trimmed_ctx = (reply_context or "").strip()[:4000]
    ctx_block = (
        f'\nAttached / replied-to context (use this when the speaker says "this", "this file", "this note", or "above"):\n'
        f'"""\n{trimmed_ctx}\n"""\n'
        if trimmed_ctx
        else ""
    )
    trimmed_caption = (caption or "").strip()
    caption_block = (
        f"Student text caption / instruction: {trimmed_caption}\n"
        if trimmed_caption
        else ""
    )
    source_label = f"audio file ({filename})" if filename else "voice/audio message"

    return (
        f"You are CBSE Class 10 AI Study Coach and a universal multilingual assistant.\n"
        f"Listen carefully to the attached {source_label} (spoken in ANY language or dialect in the world, "
        f"including regional languages or mixed/code-switched speech).\n\n"
        "Classify the speaker's intent (combining any text caption) and return ONLY valid JSON matching:\n"
        "{\n"
        '  "action": "reply | pdf | image | search",\n'
        '  "target": "Clean topic/prompt/query when action is pdf, image, or search; empty string if action is reply or if user said \'this\' without naming a topic",\n'
        '  "transcript": "Brief 1-line summary or transcription of what the speaker asked",\n'
        '  "uses_attached_context": true_or_false,\n'
        '  "reply_text": "When action is reply, write the complete helpful response in the EXACT SAME language spoken in the audio (unless the speaker/caption requested another language), starting with `*Heard:* ...` in that language. Leave empty string when action is pdf, image, or search."\n'
        "}\n\n"
        "Action Rules:\n"
        '- Choose "pdf" if the speaker (in any language) or caption asks to make/create/generate/export a PDF '
        '(e.g. "make a PDF of Class 10 chapter Life Processes", "Life Processes ka PDF banao", "turn this text file into a PDF"). '
        'Put the full clean topic in "target" (e.g. "CBSE Class 10 Science - Life Processes"), or "" if they only said "make a PDF of this".\n'
        '- Choose "image" if the speaker or caption asks to draw/create/generate a diagram, picture, or illustration. '
        'Put a clear English visual prompt in "target".\n'
        '- Choose "search" if the speaker or caption explicitly asks to search Google/web or asks for latest 2026-27 CBSE news/datesheet/sample paper updates. '
        'Put the search query in "target".\n'
        '- Choose "reply" for all questions, doubts, explanations, summaries, translations, quizzes, PYQs, or greetings.\n'
        '- Set "uses_attached_context": true if the speaker refers to an attached/earlier text file, document, photo, or previous message (e.g. "this", "this file", "these notes", "above").\n'
        '- In "reply_text", never use raw LaTeX ($ or $$ or \\\\frac), ### headings, --- rules, or **double asterisks**; '
        'use *single asterisks* for bold, • for bullets, and Unicode symbols (², ³, √, ×, ÷, ±, °, θ, π, →, CO₂, H₂O).\n'
        '- If the audio is silent or unintelligible, choose "reply" and politely ask for a clearer recording in "reply_text".\n'
        f"{ctx_block}"
        f"{caption_block}"
    )


def _parse_audio_intent_response(
    raw_answer: str,
    caption: str,
    profile: Any,
) -> AudioActionResult:
    """Parse Gemini's JSON intent response with graceful plain-text fallback."""
    cleaned = (raw_answer or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()

    parsed: dict[str, Any] | None = None
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            parsed = obj
    except Exception:
        m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                if isinstance(obj, dict):
                    parsed = obj
            except Exception:
                parsed = None

    cap_pdf = extract_pdf_topic(caption)
    cap_img = extract_image_prompt(caption)

    if parsed is not None:
        action = str(parsed.get("action") or "reply").strip().lower()
        if action not in {"reply", "pdf", "image", "search"}:
            action = "reply"
        target = str(parsed.get("target") or "").strip()
        transcript = str(parsed.get("transcript") or "").strip()
        uses_ctx = bool(parsed.get("uses_attached_context"))
        reply_raw = str(parsed.get("reply_text") or "").strip()

        if cap_pdf is not None and action == "reply":
            action = "pdf"
            if not target and cap_pdf:
                target = cap_pdf
        elif cap_img and action == "reply":
            action = "image"
            if not target:
                target = cap_img

        cleaned_reply = (
            validate_and_clean_answer(reply_raw, profile, question=caption or transcript or "Audio question").cleaned_text
            if action == "reply" and reply_raw
            else ""
        )
        return AudioActionResult(
            action=action,
            target=target,
            transcript=transcript,
            reply_text=cleaned_reply,
            uses_attached_context=uses_ctx,
        )

    # Fallback if model/mock returned plain text instead of JSON
    if cap_pdf is not None:
        return AudioActionResult(action="pdf", target=cap_pdf, uses_attached_context=(cap_pdf == ""))
    if cap_img is not None:
        return AudioActionResult(action="image", target=cap_img)

    cleaned_reply = validate_and_clean_answer(
        raw_answer,
        profile,
        question=caption or "Audio question",
    ).cleaned_text
    return AudioActionResult(action="reply", reply_text=cleaned_reply)


def _build_gemini_audio_part(
    audio_bytes: bytes,
    normalized_mime: str,
    api_key: str,
) -> dict[str, Any]:
    if len(audio_bytes) <= GEMINI_INLINE_MAX_BYTES:
        return {
            "inline_data": {
                "mime_type": normalized_mime,
                "data": base64.b64encode(audio_bytes).decode("ascii"),
            }
        }
    file_uri = _upload_gemini_media_file(audio_bytes, normalized_mime, api_key)
    return {
        "file_data": {
            "mime_type": normalized_mime,
            "file_uri": file_uri,
        }
    }


def understand_audio_with_intent(
    audio_bytes: bytes,
    mime_type: str,
    caption: str,
    settings: CoachSettings,
    filename: str = "",
    reply_context: str = "",
) -> AudioActionResult:
    """Listen to a voice/audio message in any language, detect bot commands (PDF/image/search), or answer directly."""
    from subject_engine import QuestionClassification

    if not audio_bytes:
        return AudioActionResult(
            action="reply",
            reply_text="The audio file appears to be empty. Please record or send the audio again.",
        )

    cap_pdf = extract_pdf_topic(caption)
    cap_img = extract_image_prompt(caption)

    keys = _gemini_keys(settings)
    if not keys:
        if cap_pdf is not None:
            return AudioActionResult(action="pdf", target=cap_pdf, uses_attached_context=(cap_pdf == ""))
        if cap_img:
            return AudioActionResult(action="image", target=cap_img)
        return AudioActionResult(
            action="reply",
            reply_text=(
                "Audio received! To enable voice & audio understanding in any language, set `GEMINI_API_KEY` "
                f"on the server, or ask your question as text here or on {settings.web_app_url}/ai-coach"
            ),
        )

    normalized_mime = _normalize_audio_mime_type(mime_type, filename)
    prompt = _build_audio_intent_prompt(caption, reply_context=reply_context, filename=filename)
    profile = QuestionClassification(
        subject="Auto-Detect from Attached File",
        language="Auto",
        confidence="medium",
    )

    last_exc: Exception | None = None
    for api_key in keys:
        try:
            media_part = _build_gemini_audio_part(audio_bytes, normalized_mime, api_key)
            raw = _call_gemini(
                [{"text": prompt}, media_part],
                api_key,
                json_mode=True,
                timeout_seconds=AUDIO_TIMEOUT_SECONDS,
            )
            if raw:
                return _parse_audio_intent_response(raw, caption=caption, profile=profile)
        except Exception as exc:
            last_exc = exc
            logger.warning("Gemini audio intent call failed; trying next key.", exc_info=True)

    if last_exc:
        raise last_exc
    return AudioActionResult(
        action="reply",
        reply_text="I could not understand the audio clearly. Please send a clearer voice message or type your question.",
    )


def inspect_audio_message(
    audio_bytes: bytes,
    mime_type: str,
    caption: str,
    settings: CoachSettings,
    filename: str = "",
    reply_context: str = "",
) -> str:
    """Understand a Telegram voice note or audio file in any language and generate a reply."""
    from subject_engine import QuestionClassification

    if not audio_bytes:
        return "The audio file appears to be empty. Please record or send the audio again."

    keys = _gemini_keys(settings)
    if not keys:
        return (
            "Audio received! To enable voice & audio understanding in any language, set `GEMINI_API_KEY` "
            f"on the server, or ask your question as text here or on {settings.web_app_url}/ai-coach"
        )

    normalized_mime = _normalize_audio_mime_type(mime_type, filename)
    prompt = _build_audio_prompt(caption, reply_context=reply_context, filename=filename)
    profile = QuestionClassification(
        subject="Auto-Detect from Attached File",
        language="Auto",
        confidence="medium",
    )

    last_exc: Exception | None = None
    for api_key in keys:
        try:
            media_part = _build_gemini_audio_part(audio_bytes, normalized_mime, api_key)
            answer = _call_gemini(
                [{"text": prompt}, media_part],
                api_key,
                timeout_seconds=AUDIO_TIMEOUT_SECONDS,
            )
            if answer:
                return validate_and_clean_answer(
                    answer,
                    profile,
                    question=caption or "Audio question",
                ).cleaned_text
        except Exception as exc:
            last_exc = exc
            logger.warning("Gemini audio inspection failed; trying next key.", exc_info=True)

    if last_exc:
        raise last_exc
    return "I could not understand the audio clearly. Please send a clearer voice message or type your question."


def inspect_homework_file(
    file_bytes: bytes,
    mime_type: str,
    caption: str,
    settings: CoachSettings,
    filename: str = "",
    reply_context: str = "",
) -> str:
    """Solve or explain an uploaded homework image, PDF, audio, or text file with clean formatting."""
    normalized_mime = (mime_type or "image/jpeg").split(";", 1)[0].strip().lower()
    if _is_audio_file(normalized_mime, filename):
        return inspect_audio_message(
            file_bytes,
            normalized_mime or "audio/ogg",
            caption,
            settings,
            filename=filename,
            reply_context=reply_context,
        )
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
    effective_caption = (caption or "").strip() or "Solve or explain this Class 10 question step by step."
    profile = detect_question_profile(effective_caption, reply_context=reply_context, has_media=True)
    prompt = build_tutor_prompt(
        effective_caption,
        profile,
        reply_context=reply_context,
        is_media=True,
        media_desc=file_desc,
    )
    last_exc: Exception | None = None
    for api_key in keys:
        try:
            active_part = (
                {
                    "inline_data": {
                        "mime_type": normalized_mime,
                        "data": base64.b64encode(file_bytes).decode("ascii"),
                    }
                }
                if len(file_bytes) <= GEMINI_INLINE_MAX_BYTES
                else {
                    "file_data": {
                        "mime_type": normalized_mime,
                        "file_uri": _upload_gemini_media_file(file_bytes, normalized_mime, api_key),
                    }
                }
            )
            parts = [{"text": prompt}, active_part]
            answer = _call_gemini(parts, api_key)
            if answer:
                return validate_and_clean_answer(answer, profile, question=effective_caption).cleaned_text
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
