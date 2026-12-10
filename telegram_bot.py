"""Telegram Bot API helpers for 24/7 CBSE Class 10 AI Study Coach."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import html
import logging
import os
import re
import threading
import time
from typing import Any
import uuid

import requests

from coach_client import (
    CoachSettings,
    ask_study_coach_api,
    build_menu_text,
    extract_image_prompt,
    extract_pdf_topic,
    extract_text_from_document_bytes,
    generate_study_image,
    generate_study_pdf,
    inspect_homework_file,
    inspect_homework_image,
    load_dotenv_if_present,
    route_user_text,
    understand_audio_with_intent,
)
from coach_formatter import split_whatsapp_message
from config import AppConfig
from database.repository import (
    claim_webhook_event,
    create_generated_document,
    get_or_create_telegram_user,
    record_student_feedback,
    record_user_activity,
    save_conversation_message,
)
from database.session import get_db_session
from security.quotas import check_and_consume_quota
from security.rate_limiter import check_rate_limit
from security.sanitizer import sanitize_untrusted_text, validate_upload_file

logger = logging.getLogger("study_coach_bot.telegram")

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT_SECONDS = 30
POLL_TIMEOUT_SECONDS = 30
TELEGRAM_CHUNK_LIMIT = 3900
TELEGRAM_MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024

_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif")
_DOCUMENT_EXTENSIONS = (".pdf", ".txt", ".md", ".csv")
_AUDIO_EXTENSIONS = (
    ".ogg", ".oga", ".opus", ".mp3", ".wav", ".m4a", ".aac",
    ".flac", ".aiff", ".webm", ".amr", ".wma",
)
_MAX_SEEN_UPDATE_IDS = 2048
_SEEN_UPDATE_IDS_LOCK = threading.Lock()
_SEEN_UPDATE_IDS: OrderedDict[int, None] = OrderedDict()
_MAX_RECENT_CHAT_CONTEXTS = 500
_RECENT_CHAT_CONTEXT_TTL_SECONDS = 1800
_RECENT_CHAT_CONTEXT_LOCK = threading.Lock()
_RECENT_CHAT_CONTEXTS: OrderedDict[str, tuple[float, str, str]] = OrderedDict()
_VAGUE_REPLY_TARGETS = {
    "this",
    "it",
    "that",
    "above",
    "this message",
    "this answer",
    "this solution",
    "this note",
    "this notes",
    "this topic",
    "this file",
    "this text",
    "this text file",
    "this document",
    "this audio",
    "this voice",
    "this photo",
    "this image",
    "that file",
    "the file",
    "uploaded file",
    "above message",
    "my file",
    "my notes",
}

BOT_COMMANDS = [
    {"command": "start", "description": "Open Study Coach Menu & Board Countdown"},
    {"command": "pyq", "description": "Repeated CBSE Class 10 Board PYQ"},
    {"command": "quiz", "description": "Quick Section-A MCQ practice"},
    {"command": "notes", "description": "High-yield notes (e.g. /notes Electricity)"},
    {"command": "pdf", "description": "Create downloadable PDF (e.g. /pdf Photosynthesis)"},
    {"command": "search", "description": "Web search for latest CBSE pattern & questions"},
    {"command": "image", "description": "Create diagram or image (e.g. /image Human Heart)"},
    {"command": "plan", "description": "Today's Class 10 revision target"},
    {"command": "app", "description": "Links to Notes, Visual & Test Studios"},
    {"command": "id", "description": "Show your Telegram Chat ID"},
]

BOT_DESCRIPTION = (
    "24/7 CBSE Class 10 AI Study Coach (2026-27 Boards). Ask any Maths, Science, SST, "
    "English, Hindi or IT doubt, send voice/audio messages in any language, create downloadable "
    "PDFs (/pdf), search the web (/search), generate study images (/image), practice PYQs (/pyq), "
    "or send homework photos."
)

BOT_SHORT_DESCRIPTION = (
    "24/7 CBSE Class 10 AI Study Coach — doubts, multilingual audio, PDFs, search, images & PYQs."
)


def claim_telegram_update(update_id: int | None, payload_bytes: bytes = b"") -> bool:
    """Return True the first time an update_id is seen; False for duplicate retries."""
    if update_id is None:
        return True
    with _SEEN_UPDATE_IDS_LOCK:
        if update_id in _SEEN_UPDATE_IDS:
            return False
        _SEEN_UPDATE_IDS[update_id] = None
        while len(_SEEN_UPDATE_IDS) > _MAX_SEEN_UPDATE_IDS:
            _SEEN_UPDATE_IDS.popitem(last=False)

    cfg = AppConfig.from_env()
    if cfg.database_configured:
        try:
            with get_db_session(cfg.database_url) as session:
                return claim_webhook_event(
                    session,
                    platform="telegram",
                    external_update_id=update_id,
                    payload_bytes=payload_bytes,
                )
        except Exception:
            logger.warning("Database webhook deduplication check failed; using memory fallback.", exc_info=True)
    return True


def clear_seen_updates() -> None:
    """Clear the in-memory update deduplication and recent-context caches (primarily for tests)."""
    with _SEEN_UPDATE_IDS_LOCK:
        _SEEN_UPDATE_IDS.clear()
    with _RECENT_CHAT_CONTEXT_LOCK:
        _RECENT_CHAT_CONTEXTS.clear()


def remember_chat_context(chat_id: str, label: str, text: str) -> None:
    """Store recent uploaded file or audio context for follow-up PDF/question commands."""
    clean_text = (text or "").strip()
    if not chat_id or not clean_text:
        return
    with _RECENT_CHAT_CONTEXT_LOCK:
        _RECENT_CHAT_CONTEXTS[chat_id] = (time.monotonic(), (label or "").strip(), clean_text[:15000])
        _RECENT_CHAT_CONTEXTS.move_to_end(chat_id)
        while len(_RECENT_CHAT_CONTEXTS) > _MAX_RECENT_CHAT_CONTEXTS:
            _RECENT_CHAT_CONTEXTS.popitem(last=False)


def get_recent_chat_context(chat_id: str) -> tuple[str, str]:
    """Return (label, text) for a chat's recent attachment if still fresh, else ('', '')."""
    if not chat_id:
        return ("", "")
    with _RECENT_CHAT_CONTEXT_LOCK:
        item = _RECENT_CHAT_CONTEXTS.get(chat_id)
        if not item:
            return ("", "")
        ts, label, text = item
        if (time.monotonic() - ts) > _RECENT_CHAT_CONTEXT_TTL_SECONDS:
            _RECENT_CHAT_CONTEXTS.pop(chat_id, None)
            return ("", "")
        return (label, text)


@dataclass(frozen=True)
class TelegramEvent:
    """Normalized incoming Telegram message or inline button callback."""

    chat_id: str
    event_type: str  # "text" | "image" | "document" | "audio" | "callback" | "id" | "unsupported"
    text: str = ""
    file_id: str = ""
    mime_type: str = ""
    file_name: str = ""
    file_size: int = 0
    caption: str = ""
    callback_id: str = ""
    reply_to_text: str = ""
    reply_to_file_id: str = ""
    reply_to_mime_type: str = ""
    reply_to_file_name: str = ""
    reply_to_caption: str = ""
    update_id: int | None = None
    telegram_user_id: int | None = None
    telegram_username: str = ""
    first_name: str = ""
    last_name: str = ""
    language_code: str = ""


def _api_url(bot_token: str, method: str) -> str:
    return f"{TELEGRAM_API_BASE}/bot{bot_token}/{method}"


def whatsapp_md_to_telegram_html(text: str) -> str:
    """Safely convert *bold*, _italic_, inline `code`, and ```pre``` blocks into Telegram HTML."""
    escaped = html.escape(text or "")
    placeholders: dict[str, str] = {}

    def _stash(tag_html: str) -> str:
        token = f"\x00CODE{len(placeholders)}\x00"
        placeholders[token] = tag_html
        return token

    escaped = re.sub(
        r"```(?:[a-zA-Z0-9_-]+\n)?(.*?)```",
        lambda m: _stash(f"<pre>{m.group(1).strip(chr(10))}</pre>"),
        escaped,
        flags=re.DOTALL,
    )
    escaped = re.sub(
        r"`([^`\n]+)`",
        lambda m: _stash(f"<code>{m.group(1)}</code>"),
        escaped,
    )
    escaped = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<!\w)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\w)", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<![\w/])_(?!\s)([^_\n]+?)(?<!\s)_(?![\w/])", r"<i>\1</i>", escaped)
    for token, tag_html in placeholders.items():
        escaped = escaped.replace(token, tag_html)
    return escaped


def build_telegram_inline_keyboard(web_app_url: str) -> dict[str, Any]:
    """Build inline keyboard buttons for Telegram Study Coach menu."""
    return {
        "inline_keyboard": [
            [
                {"text": "📚 Repeated PYQ", "callback_data": "cmd:pyq"},
                {"text": "📝 Quick Quiz", "callback_data": "cmd:quiz"},
            ],
            [
                {"text": "📄 Make PDF", "callback_data": "cmd:pdf_help"},
                {"text": "🌐 Web Search", "callback_data": "cmd:search_help"},
            ],
            [
                {"text": "🎨 Create Image", "callback_data": "cmd:image_help"},
                {"text": "🎯 Today's Plan", "callback_data": "cmd:plan"},
            ],
            [
                {"text": "📖 Notes Prompt", "callback_data": "cmd:notes_help"},
                {"text": "🌐 Open Study App", "url": web_app_url},
            ],
        ]
    }


def _extract_media_from_message(msg: dict[str, Any]) -> tuple[str, str, str, str, int]:
    """Return (event_type, file_id, mime_type, file_name, file_size) for photo, audio, or document."""
    photos = msg.get("photo")
    if isinstance(photos, list) and photos:
        best_photo = photos[-1]
        return (
            "image",
            str(best_photo.get("file_id", "")),
            "image/jpeg",
            "",
            int(best_photo.get("file_size") or 0),
        )

    voice = msg.get("voice")
    if isinstance(voice, dict) and voice.get("file_id"):
        mime_type = str(voice.get("mime_type", "")).split(";", 1)[0].strip().lower() or "audio/ogg"
        return (
            "audio",
            str(voice.get("file_id", "")),
            mime_type,
            "",
            int(voice.get("file_size") or 0),
        )

    audio = msg.get("audio")
    if isinstance(audio, dict) and audio.get("file_id"):
        file_name = str(audio.get("file_name", "")).strip()
        mime_type = str(audio.get("mime_type", "")).split(";", 1)[0].strip().lower() or "audio/mpeg"
        return (
            "audio",
            str(audio.get("file_id", "")),
            mime_type,
            file_name,
            int(audio.get("file_size") or 0),
        )

    doc = msg.get("document")
    if isinstance(doc, dict):
        file_id = str(doc.get("file_id", ""))
        file_name = str(doc.get("file_name", "")).strip()
        mime_type = str(doc.get("mime_type", "")).split(";", 1)[0].strip().lower()
        file_size = int(doc.get("file_size") or 0)
        lower_name = file_name.lower()

        if mime_type.startswith("image/") or lower_name.endswith(_IMAGE_EXTENSIONS):
            if not mime_type.startswith("image/"):
                if lower_name.endswith(".png"):
                    mime_type = "image/png"
                elif lower_name.endswith(".webp"):
                    mime_type = "image/webp"
                else:
                    mime_type = "image/jpeg"
            return ("image", file_id, mime_type, file_name, file_size)

        if (
            mime_type.startswith("audio/")
            or mime_type == "application/ogg"
            or lower_name.endswith(_AUDIO_EXTENSIONS)
        ):
            if not mime_type or mime_type == "application/octet-stream":
                mime_type = "audio/ogg"
            return ("audio", file_id, mime_type, file_name, file_size)

        if (
            mime_type == "application/pdf"
            or mime_type.startswith("text/")
            or lower_name.endswith(_DOCUMENT_EXTENSIONS)
        ):
            if not mime_type or mime_type == "application/octet-stream":
                mime_type = "application/pdf" if lower_name.endswith(".pdf") else "text/plain"
            return ("document", file_id, mime_type, file_name, file_size)

    return ("", "", "", "", 0)


def _derive_topic_from_reply(reply_text: str, fallback_filename: str = "") -> str:
    """Build a concise PDF topic title from replied-to content or filename."""
    for raw_line in (reply_text or "").splitlines():
        cleaned = re.sub(r"^[\s•*\-#]+", "", raw_line).strip(" *_\t")
        if cleaned:
            return cleaned[:60].strip()
    if fallback_filename:
        stem = os.path.splitext(os.path.basename(fallback_filename))[0]
        cleaned_name = re.sub(r"[_\-]+", " ", stem).strip()
        if cleaned_name:
            return cleaned_name[:60].strip()
    return "CBSE Class 10 Study Notes"


def _has_keyword_overlap(topic: str, context_text: str) -> bool:
    """Return True if topic shares meaningful words with recent uploaded context."""
    stop = {"class", "10", "10th", "cbse", "chapter", "ch", "notes", "pdf", "study", "the", "and", "for", "of", "in"}
    topic_words = {w for w in re.findall(r"[a-zA-Z\u0900-\u097f]{3,}", (topic or "").lower()) if w not in stop}
    if not topic_words:
        return False
    ctx_low = (context_text or "").lower()
    return any(w in ctx_low for w in topic_words)


def _send_pdf_reply(
    token: str,
    chat_id: str,
    pdf_topic: str,
    settings: CoachSettings,
    source_context: str = "",
) -> str | None:
    """Generate and deliver an A4 PDF; return an error/help message string if not delivered."""
    if pdf_topic == "":
        return (
            "What topic should I turn into a PDF? Send a command like:\n"
            "`/pdf Photosynthesis`\n"
            "`/pdf Quadratic Equations formulas and PYQs`"
        )

    send_chat_action(token, chat_id, "upload_document")
    progress_state: dict[str, int | None] = {"msg_id": None}

    def _on_pdf_progress(status_msg: str) -> None:
        progress_state["msg_id"] = _send_or_update_progress(
            token, chat_id, progress_state["msg_id"], status_msg
        )

    try:
        pdf_bytes, filename = (
            generate_study_pdf(
                pdf_topic,
                settings,
                source_context=source_context,
                progress_callback=_on_pdf_progress,
            )
            if (source_context or "").strip()
            else generate_study_pdf(
                pdf_topic,
                settings,
                progress_callback=_on_pdf_progress,
            )
        )
    except Exception as pdf_exc:
        _delete_message_quietly(token, chat_id, progress_state["msg_id"])
        logger.exception("PDF generation failed for topic '%s': %s", pdf_topic, pdf_exc)
        return (
            f"Sorry, I could not generate a valid PDF for *{pdf_topic}* right now. "
            "Please try again or specify a shorter chapter/topic."
        )

    _delete_message_quietly(token, chat_id, progress_state["msg_id"])
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
        logger.error("Refusing to deliver invalid PDF bytes for topic '%s'.", pdf_topic)
        return (
            f"Sorry, the PDF for *{pdf_topic}* failed quality validation and was not sent. "
            "Please try again."
        )

    send_telegram_document(
        token,
        chat_id,
        pdf_bytes,
        filename,
        caption=f"Here is your CBSE Class 10 PDF on *{pdf_topic}*.",
    )
    return None


def _send_image_reply(
    token: str,
    chat_id: str,
    img_prompt: str,
    settings: CoachSettings,
) -> str | None:
    """Generate and send a study diagram/image; return help string if prompt is empty."""
    if img_prompt == "":
        return (
            "What diagram or image should I create? Send a command like:\n"
            "`/image Human heart labeled diagram`\n"
            "`/image Dispersion of light through glass prism`"
        )
    send_chat_action(token, chat_id, "upload_photo")
    img_bytes, mime_type, engine = generate_study_image(img_prompt, settings)
    send_telegram_photo(
        token,
        chat_id,
        img_bytes,
        mime_type=mime_type,
        caption=f"*{img_prompt}* (_Generated via {engine}_)",
    )
    return None


def extract_telegram_event(payload: dict[str, Any]) -> TelegramEvent | None:
    """Extract normalized message or callback_query from a Telegram webhook update."""
    raw_update_id = payload.get("update_id")
    update_id = raw_update_id if isinstance(raw_update_id, int) else None

    callback = payload.get("callback_query")
    if isinstance(callback, dict):
        chat_id = str(((callback.get("message") or {}).get("chat") or {}).get("id", "")).strip()
        data = str(callback.get("data", "")).strip()
        callback_id = str(callback.get("id", "")).strip()
        from_user = callback.get("from") if isinstance(callback.get("from"), dict) else {}
        tg_uid = from_user.get("id") if isinstance(from_user.get("id"), int) else None
        if not chat_id:
            return None
        return TelegramEvent(
            chat_id=chat_id,
            event_type="callback",
            text=data,
            callback_id=callback_id,
            update_id=update_id,
            telegram_user_id=tg_uid,
            telegram_username=str(from_user.get("username") or "").strip(),
            first_name=str(from_user.get("first_name") or "").strip(),
            last_name=str(from_user.get("last_name") or "").strip(),
            language_code=str(from_user.get("language_code") or "").strip(),
        )

    msg = payload.get("message") or payload.get("edited_message")
    if not isinstance(msg, dict):
        return None

    chat_id = str((msg.get("chat") or {}).get("id", "")).strip()
    if not chat_id:
        return None
    from_user = msg.get("from") if isinstance(msg.get("from"), dict) else {}
    tg_uid = from_user.get("id") if isinstance(from_user.get("id"), int) else None
    tg_uname = str(from_user.get("username") or "").strip()
    tg_first = str(from_user.get("first_name") or "").strip()
    tg_last = str(from_user.get("last_name") or "").strip()
    tg_lang = str(from_user.get("language_code") or "").strip()

    reply_to_text = ""
    reply_to_file_id = ""
    reply_to_mime_type = ""
    reply_to_file_name = ""
    reply_to_caption = ""

    reply_msg = msg.get("reply_to_message")
    if isinstance(reply_msg, dict):
        r_text = str(reply_msg.get("text") or "").strip()
        r_caption = str(reply_msg.get("caption") or "").strip()
        quote_text = str((msg.get("quote") or {}).get("text") or "").strip()
        r_kind, r_fid, r_mime, r_fname, _ = _extract_media_from_message(reply_msg)
        if r_kind and r_fid:
            reply_to_file_id = r_fid
            reply_to_mime_type = r_mime
            reply_to_file_name = r_fname
            reply_to_caption = r_caption
        base_reply_text = r_text or ("" if r_fid else r_caption)
        if quote_text:
            if not base_reply_text:
                base_reply_text = f'Highlighted quote: "{quote_text}"'
            elif quote_text != base_reply_text:
                base_reply_text = f'Highlighted quote: "{quote_text}"\n\nFull message:\n{base_reply_text}'
        reply_to_text = base_reply_text

    text = str(msg.get("text", "")).strip()
    if text:
        if text.lower().split("@", 1)[0] == "/id":
            return TelegramEvent(
                chat_id=chat_id,
                event_type="id",
                text=text,
                update_id=update_id,
                telegram_user_id=tg_uid,
                telegram_username=tg_uname,
                first_name=tg_first,
                last_name=tg_last,
                language_code=tg_lang,
            )
        return TelegramEvent(
            chat_id=chat_id,
            event_type="text",
            text=text,
            reply_to_text=reply_to_text,
            reply_to_file_id=reply_to_file_id,
            reply_to_mime_type=reply_to_mime_type,
            reply_to_file_name=reply_to_file_name,
            reply_to_caption=reply_to_caption,
            update_id=update_id,
            telegram_user_id=tg_uid,
            telegram_username=tg_uname,
            first_name=tg_first,
            last_name=tg_last,
            language_code=tg_lang,
        )

    media_kind, file_id, mime_type, file_name, file_size = _extract_media_from_message(msg)
    if media_kind and file_id:
        return TelegramEvent(
            chat_id=chat_id,
            event_type=media_kind,
            file_id=file_id,
            mime_type=mime_type,
            file_name=file_name,
            file_size=file_size,
            caption=str(msg.get("caption", "")).strip(),
            reply_to_text=reply_to_text,
            reply_to_file_id=reply_to_file_id,
            reply_to_mime_type=reply_to_mime_type,
            reply_to_file_name=reply_to_file_name,
            reply_to_caption=reply_to_caption,
            update_id=update_id,
            telegram_user_id=tg_uid,
            telegram_username=tg_uname,
            first_name=tg_first,
            last_name=tg_last,
            language_code=tg_lang,
        )

    return TelegramEvent(
        chat_id=chat_id,
        event_type="unsupported",
        update_id=update_id,
        telegram_user_id=tg_uid,
        telegram_username=tg_uname,
        first_name=tg_first,
        last_name=tg_last,
        language_code=tg_lang,
    )


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
    reply_markup: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Send formatted HTML message chunks to a Telegram chat or channel."""
    url = _api_url(bot_token, "sendMessage")
    chunks = split_whatsapp_message(text, max_chars=TELEGRAM_CHUNK_LIMIT)
    responses: list[dict[str, Any]] = []

    for idx, chunk in enumerate(chunks):
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": whatsapp_md_to_telegram_html(chunk),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup and idx == len(chunks) - 1:
            payload["reply_markup"] = reply_markup

        resp = requests.post(url, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
        if resp.status_code == 400:
            # Fallback to plain text if Telegram rejects any HTML formatting edge case.
            fallback_payload = {
                "chat_id": chat_id,
                "text": chunk,
                "disable_web_page_preview": True,
            }
            if reply_markup and idx == len(chunks) - 1:
                fallback_payload["reply_markup"] = reply_markup
            resp = requests.post(url, json=fallback_payload, timeout=REQUEST_TIMEOUT_SECONDS)
        resp.raise_for_status()
        responses.append(resp.json())

    return responses


def send_telegram_document(
    bot_token: str,
    chat_id: str,
    document_bytes: bytes,
    filename: str,
    caption: str = "",
) -> dict[str, Any]:
    """Send a generated PDF or document file to a Telegram chat."""
    url = _api_url(bot_token, "sendDocument")
    data: dict[str, Any] = {"chat_id": chat_id}
    if caption:
        data["caption"] = whatsapp_md_to_telegram_html(caption)
        data["parse_mode"] = "HTML"

    resp = requests.post(
        url,
        data=data,
        files={"document": (filename, document_bytes, "application/pdf")},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()


def send_telegram_photo(
    bot_token: str,
    chat_id: str,
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    caption: str = "",
) -> dict[str, Any]:
    """Send a generated diagram or illustration photo to a Telegram chat."""
    url = _api_url(bot_token, "sendPhoto")
    ext = "png" if "png" in mime_type.lower() else "jpg"
    data: dict[str, Any] = {"chat_id": chat_id}
    if caption:
        data["caption"] = whatsapp_md_to_telegram_html(caption)[:1000]
        data["parse_mode"] = "HTML"

    resp = requests.post(
        url,
        data=data,
        files={"photo": (f"study_visual.{ext}", image_bytes, mime_type)},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()


def send_chat_action(bot_token: str, chat_id: str, action: str = "typing") -> None:
    """Show typing indicator in Telegram while generating an AI reply."""
    try:
        requests.post(
            _api_url(bot_token, "sendChatAction"),
            json={"chat_id": chat_id, "action": action},
            timeout=5,
        )
    except Exception:
        pass


def _send_or_update_progress(
    bot_token: str,
    chat_id: str,
    message_id: int | None,
    text: str,
) -> int | None:
    """Send or edit a single concise progress status message without spamming chat."""
    try:
        if message_id is None:
            resp = requests.post(
                _api_url(bot_token, "sendMessage"),
                json={"chat_id": chat_id, "text": text, "disable_notification": True},
                timeout=3,
            )
            if resp.ok:
                return (resp.json().get("result") or {}).get("message_id")
        else:
            requests.post(
                _api_url(bot_token, "editMessageText"),
                json={"chat_id": chat_id, "message_id": message_id, "text": text},
                timeout=3,
            )
    except Exception:
        pass
    return message_id


def _delete_message_quietly(bot_token: str, chat_id: str, message_id: int | None) -> None:
    """Best-effort cleanup of temporary progress message once PDF is delivered."""
    if message_id is None:
        return
    try:
        requests.post(
            _api_url(bot_token, "deleteMessage"),
            json={"chat_id": chat_id, "message_id": message_id},
            timeout=2,
        )
    except Exception:
        pass


def answer_callback_query(bot_token: str, callback_id: str) -> None:
    """Acknowledge Telegram inline button clicks so the loading spinner stops."""
    if not callback_id:
        return
    try:
        requests.post(
            _api_url(bot_token, "answerCallbackQuery"),
            json={"callback_query_id": callback_id},
            timeout=5,
        )
    except Exception:
        pass


def download_telegram_file(bot_token: str, file_id: str) -> bytes:
    """Download an uploaded Telegram photo using Bot API getFile."""
    info_resp = requests.get(
        _api_url(bot_token, "getFile"),
        params={"file_id": file_id},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    info_resp.raise_for_status()
    file_path = info_resp.json()["result"]["file_path"]

    file_url = f"{TELEGRAM_API_BASE}/file/bot{bot_token}/{file_path}"
    data_resp = requests.get(file_url, timeout=REQUEST_TIMEOUT_SECONDS)
    data_resp.raise_for_status()
    return data_resp.content


def configure_telegram_profile(bot_token: str) -> None:
    """Register Telegram slash commands, description, and short description."""
    requests.post(
        _api_url(bot_token, "setMyCommands"),
        json={"commands": BOT_COMMANDS},
        timeout=REQUEST_TIMEOUT_SECONDS,
    ).raise_for_status()
    requests.post(
        _api_url(bot_token, "setMyDescription"),
        json={"description": BOT_DESCRIPTION},
        timeout=REQUEST_TIMEOUT_SECONDS,
    ).raise_for_status()
    requests.post(
        _api_url(bot_token, "setMyShortDescription"),
        json={"short_description": BOT_SHORT_DESCRIPTION},
        timeout=REQUEST_TIMEOUT_SECONDS,
    ).raise_for_status()


def configure_telegram_webhook(
    bot_token: str,
    webhook_url: str,
    secret_token: str = "",
) -> dict[str, Any]:
    """Register Telegram webhook and slash command menu on startup."""
    payload: dict[str, Any] = {"url": webhook_url}
    if secret_token:
        payload["secret_token"] = secret_token

    resp = requests.post(
        _api_url(bot_token, "setWebhook"),
        json=payload,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    configure_telegram_profile(bot_token)
    return resp.json()


def _resolve_numeric_tg_id(event: TelegramEvent) -> int | None:
    if event.telegram_user_id is not None:
        return event.telegram_user_id
    try:
        return int(event.chat_id)
    except (TypeError, ValueError):
        return None


def _detect_quota_feature(event: TelegramEvent) -> str | None:
    if event.event_type == "id":
        return None
    if event.event_type == "audio":
        return "voice"
    if event.event_type in {"image", "document"}:
        if extract_pdf_topic(event.caption) is not None:
            return "pdf"
        if extract_image_prompt(event.caption) is not None:
            return "image"
        return "ai"
    if event.event_type == "text":
        low = event.text.strip().lower().lstrip("/").split("@", 1)[0].split(" ", 1)[0]
        if low in {"hi", "hello", "hey", "start", "menu", "help", "?", "app", "links", "studio", "studios", "website"}:
            return None
        if extract_pdf_topic(event.text) is not None:
            return "pdf"
        if extract_image_prompt(event.text) is not None:
            return "image"
        return "ai"
    return None


def _register_and_check_limits(
    event: TelegramEvent,
    cfg: AppConfig,
) -> tuple[uuid.UUID | None, str | None]:
    """Register/fetch Telegram user, enforce rate limits and daily quotas, and log incoming turn."""
    tg_id = _resolve_numeric_tg_id(event)
    actor_key = f"tg:{tg_id if tg_id is not None else event.chat_id}"

    rl = check_rate_limit(actor_key, limit=cfg.rate_limit_per_minute, window_seconds=60, redis_url=cfg.redis_url)
    if not rl.allowed:
        return None, (
            f"You are sending requests very quickly. Please wait {rl.retry_after_seconds} seconds "
            "and try again."
        )

    feature = _detect_quota_feature(event)
    user_uuid: uuid.UUID | None = None
    user_plan = "free"

    if cfg.database_configured and tg_id is not None:
        try:
            with get_db_session(cfg.database_url) as session:
                user, _ = get_or_create_telegram_user(
                    session,
                    telegram_user_id=tg_id,
                    telegram_username=event.telegram_username or None,
                    first_name=event.first_name or None,
                    last_name=event.last_name or None,
                    preferred_language=event.language_code or None,
                )
                user_uuid = user.id
                user_plan = user.subscription_plan
                if feature:
                    qres = check_and_consume_quota(
                        feature=feature,
                        user_id=user_uuid,
                        plan=user_plan,
                        session=session,
                        config=cfg,
                    )
                    if not qres.allowed:
                        return user_uuid, (
                            f"{qres.reason} Please try again tomorrow or review your usage on {cfg.web_app_url}."
                        )
                record_user_activity(
                    session,
                    user_id=user_uuid,
                    activity_type=f"telegram_{event.event_type}",
                    command=(event.text.split(" ", 1)[0][:64] if event.text.startswith("/") else None),
                    metadata={"chat_id": event.chat_id},
                )
                if event.event_type in {"text", "callback"} and event.text:
                    save_conversation_message(
                        session,
                        user_id=user_uuid,
                        conversation_id=event.chat_id,
                        message_type="user_text",
                        message_text=sanitize_untrusted_text(event.text, max_chars=8000),
                        retention_days=cfg.conversation_retention_days,
                    )
        except Exception:
            logger.warning("DB user/quota persistence skipped safely.", exc_info=True)
    elif feature and cfg.app_env == "production":
        qres = check_and_consume_quota(
            feature=feature,
            actor_key=actor_key,
            plan=user_plan,
            config=cfg,
        )
        if not qres.allowed:
            return None, qres.reason

    return user_uuid, None


def _persist_assistant_output(
    cfg: AppConfig,
    user_uuid: uuid.UUID | None,
    event: TelegramEvent,
    *,
    reply_text: str = "",
    pdf_info: tuple[str, bytes] | None = None,
) -> None:
    if not cfg.database_configured or user_uuid is None:
        return
    try:
        with get_db_session(cfg.database_url) as session:
            if reply_text:
                save_conversation_message(
                    session,
                    user_id=user_uuid,
                    conversation_id=event.chat_id,
                    message_type="assistant_text",
                    message_text=reply_text[:15000],
                    retention_days=cfg.conversation_retention_days,
                )
            if pdf_info is not None:
                pdf_topic, pdf_bytes = pdf_info
                create_generated_document(
                    session,
                    user_id=user_uuid,
                    title=pdf_topic,
                    subject="CBSE Class 10",
                    file_hash=hashlib.sha256(pdf_bytes).hexdigest(),
                    generation_status="completed",
                )
    except Exception:
        logger.warning("Failed persisting assistant output to database.", exc_info=True)


def handle_telegram_event(event: TelegramEvent, bot_token: str | None = None) -> None:
    """Process a Telegram text, callback, or photo event and send the reply."""
    load_dotenv_if_present()
    token = (bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        return

    cfg = AppConfig.from_env()
    settings = CoachSettings.from_env()
    reply_markup: dict[str, Any] | None = None

    if event.event_type == "callback":
        answer_callback_query(token, event.callback_id)

    if event.event_type in {"image", "document", "audio"}:
        ok_file, file_err = validate_upload_file(
            filename=event.file_name,
            file_size=event.file_size,
            max_bytes=cfg.max_upload_bytes,
        )
        if not ok_file:
            send_telegram_message(token, event.chat_id, file_err)
            return

    user_uuid, guard_err = _register_and_check_limits(event, cfg)
    if guard_err:
        send_telegram_message(token, event.chat_id, guard_err)
        return

    send_chat_action(token, event.chat_id, "typing")

    try:
        if event.event_type == "id":
            reply = f"Your Telegram Chat ID: `{event.chat_id}`"
        elif event.event_type == "callback":
            reply, reply_markup = _resolve_callback(event.text, settings, user_uuid=user_uuid, cfg=cfg)
        elif event.event_type == "text":
            safe_reply_ctx = sanitize_untrusted_text(event.reply_to_text, max_chars=4000)
            pdf_topic = extract_pdf_topic(event.text)
            pdf_source_context = ""
            if pdf_topic is not None:
                is_vague = pdf_topic == "" or pdf_topic.lower() in _VAGUE_REPLY_TARGETS
                if safe_reply_ctx:
                    if is_vague:
                        pdf_topic = _derive_topic_from_reply(safe_reply_ctx)
                        pdf_source_context = safe_reply_ctx
                    elif _has_keyword_overlap(pdf_topic, safe_reply_ctx):
                        pdf_source_context = safe_reply_ctx
                elif event.reply_to_file_id:
                    replied_bytes = download_telegram_file(token, event.reply_to_file_id)
                    replied_text = sanitize_untrusted_text(
                        extract_text_from_document_bytes(
                            replied_bytes,
                            event.reply_to_mime_type,
                            event.reply_to_file_name,
                        ),
                        max_chars=12000,
                    )
                    if not replied_text and event.reply_to_mime_type.startswith("image/"):
                        replied_text = inspect_homework_image(
                            replied_bytes,
                            event.reply_to_mime_type,
                            "Extract all text, questions, and formulas accurately.",
                            settings,
                        )
                    pdf_source_context = replied_text or sanitize_untrusted_text(event.reply_to_caption, max_chars=2000)
                    if is_vague:
                        pdf_topic = _derive_topic_from_reply(
                            pdf_source_context,
                            fallback_filename=event.reply_to_file_name,
                        )
                else:
                    recent_label, recent_text = get_recent_chat_context(event.chat_id)
                    if recent_text and (is_vague or _has_keyword_overlap(pdf_topic, f"{recent_label}\n{recent_text}")):
                        pdf_source_context = sanitize_untrusted_text(recent_text, max_chars=12000)
                        if is_vague:
                            pdf_topic = _derive_topic_from_reply(recent_text, fallback_filename=recent_label)

                err_reply = _send_pdf_reply(
                    token,
                    event.chat_id,
                    pdf_topic,
                    settings,
                    source_context=pdf_source_context,
                )
                if err_reply is None:
                    _persist_assistant_output(
                        cfg,
                        user_uuid,
                        event,
                        reply_text=f"Generated PDF: {pdf_topic}",
                    )
                    return
                reply = err_reply
            else:
                img_prompt = extract_image_prompt(event.text)
                if img_prompt is not None:
                    err_reply = _send_image_reply(token, event.chat_id, img_prompt, settings)
                    if err_reply is None:
                        _persist_assistant_output(cfg, user_uuid, event, reply_text=f"Generated image: {img_prompt}")
                        return
                    reply = err_reply
                else:
                    cmd = event.text.strip().lower().lstrip("/").split("@", 1)[0].split(" ", 1)[0]
                    skip_reply_media_cmds = {
                        "hi", "hello", "hey", "start", "menu", "help", "?",
                        "app", "links", "studio", "studios", "website",
                        "pyq", "quiz", "notes", "plan", "countdown", "target", "revision",
                        "search", "web",
                    }
                    if event.reply_to_file_id and not safe_reply_ctx and cmd not in skip_reply_media_cmds:
                        file_bytes = download_telegram_file(token, event.reply_to_file_id)
                        reply = inspect_homework_file(
                            file_bytes,
                            event.reply_to_mime_type or "image/jpeg",
                            event.text,
                            settings,
                            filename=event.reply_to_file_name,
                            reply_context=sanitize_untrusted_text(event.reply_to_caption, max_chars=2000),
                        )
                    elif safe_reply_ctx:
                        reply = route_user_text(event.text, settings, reply_context=safe_reply_ctx)
                    else:
                        reply = route_user_text(event.text, settings)
                    if cmd in {"hi", "hello", "hey", "start", "menu", "help", "?"}:
                        reply_markup = build_telegram_inline_keyboard(settings.web_app_url)
        elif event.event_type in {"image", "document", "audio"} and event.file_id:
            if event.file_size > TELEGRAM_MAX_DOWNLOAD_BYTES:
                if event.event_type == "audio":
                    reply = (
                        "That audio file exceeds Telegram's 20 MB bot download limit. "
                        "Please send a shorter voice message or smaller audio file."
                    )
                else:
                    reply = (
                        "That file exceeds Telegram's 20 MB bot download limit. "
                        "Please send a smaller PDF/image or a clear photo of the page."
                    )
            else:
                file_bytes = download_telegram_file(token, event.file_id)
                safe_reply_ctx = sanitize_untrusted_text(event.reply_to_text, max_chars=4000)
                if event.event_type == "audio":
                    replied_file_text = ""
                    if not safe_reply_ctx and event.reply_to_file_id:
                        replied_bytes = download_telegram_file(token, event.reply_to_file_id)
                        replied_file_text = sanitize_untrusted_text(
                            extract_text_from_document_bytes(
                                replied_bytes,
                                event.reply_to_mime_type,
                                event.reply_to_file_name,
                            )
                            or event.reply_to_caption,
                            max_chars=12000,
                        )
                    recent_label, recent_text = get_recent_chat_context(event.chat_id)
                    effective_ctx = safe_reply_ctx or replied_file_text or sanitize_untrusted_text(recent_text, max_chars=4000)
                    audio_res = understand_audio_with_intent(
                        file_bytes,
                        event.mime_type or "audio/ogg",
                        event.caption,
                        settings,
                        filename=event.file_name,
                        reply_context=effective_ctx,
                    )
                    if audio_res.action == "pdf":
                        pdf_topic = (audio_res.target or "").strip()
                        is_vague = (
                            pdf_topic == ""
                            or pdf_topic.lower() in _VAGUE_REPLY_TARGETS
                            or audio_res.uses_attached_context
                        )
                        explicit_ctx = safe_reply_ctx or replied_file_text
                        pdf_source_context = ""
                        if explicit_ctx:
                            pdf_source_context = explicit_ctx
                            if not pdf_topic or pdf_topic.lower() in _VAGUE_REPLY_TARGETS:
                                pdf_topic = _derive_topic_from_reply(
                                    explicit_ctx,
                                    fallback_filename=event.reply_to_file_name,
                                )
                        elif recent_text and (
                            is_vague or _has_keyword_overlap(pdf_topic, f"{recent_label}\n{recent_text}")
                        ):
                            pdf_source_context = sanitize_untrusted_text(recent_text, max_chars=12000)
                            if not pdf_topic or pdf_topic.lower() in _VAGUE_REPLY_TARGETS:
                                pdf_topic = _derive_topic_from_reply(recent_text, fallback_filename=recent_label)

                        err_reply = _send_pdf_reply(
                            token,
                            event.chat_id,
                            pdf_topic,
                            settings,
                            source_context=pdf_source_context,
                        )
                        if err_reply is None:
                            _persist_assistant_output(cfg, user_uuid, event, reply_text=f"Generated PDF: {pdf_topic}")
                            return
                        reply = err_reply
                    elif audio_res.action == "image":
                        err_reply = _send_image_reply(token, event.chat_id, audio_res.target, settings)
                        if err_reply is None:
                            _persist_assistant_output(cfg, user_uuid, event, reply_text=f"Generated image: {audio_res.target}")
                            return
                        reply = err_reply
                    elif audio_res.action == "search":
                        query = (audio_res.target or audio_res.transcript or event.caption).strip()
                        reply = ask_study_coach_api(
                            query,
                            settings,
                            use_search=True,
                            reply_context=effective_ctx,
                        )
                    else:
                        reply = audio_res.reply_text or "I could not understand the audio clearly. Please try again."
                        remember_chat_context(
                            event.chat_id,
                            audio_res.transcript or event.file_name or "Voice message",
                            reply,
                        )
                else:
                    extracted_doc_text = sanitize_untrusted_text(
                        extract_text_from_document_bytes(
                            file_bytes,
                            event.mime_type or "",
                            event.file_name,
                        ),
                        max_chars=15000,
                    )
                    if extracted_doc_text:
                        remember_chat_context(
                            event.chat_id,
                            event.file_name or "Uploaded document",
                            extracted_doc_text,
                        )

                    cap_pdf = extract_pdf_topic(event.caption)
                    cap_img = extract_image_prompt(event.caption) if cap_pdf is None else None
                    if cap_pdf is not None:
                        is_vague = cap_pdf == "" or cap_pdf.lower() in _VAGUE_REPLY_TARGETS
                        source_ctx = extracted_doc_text or safe_reply_ctx
                        if not source_ctx and event.event_type == "image":
                            source_ctx = inspect_homework_image(
                                file_bytes,
                                event.mime_type or "image/jpeg",
                                "Extract all text, questions, and formulas accurately.",
                                settings,
                            )
                        pdf_topic = (
                            _derive_topic_from_reply(source_ctx, fallback_filename=event.file_name)
                            if is_vague
                            else cap_pdf
                        )
                        err_reply = _send_pdf_reply(
                            token,
                            event.chat_id,
                            pdf_topic,
                            settings,
                            source_context=source_ctx,
                        )
                        if err_reply is None:
                            _persist_assistant_output(cfg, user_uuid, event, reply_text=f"Generated PDF: {pdf_topic}")
                            return
                        reply = err_reply
                    elif cap_img is not None:
                        err_reply = _send_image_reply(token, event.chat_id, cap_img, settings)
                        if err_reply is None:
                            _persist_assistant_output(cfg, user_uuid, event, reply_text=f"Generated image: {cap_img}")
                            return
                        reply = err_reply
                    elif (
                        event.event_type == "image"
                        and not event.file_name
                        and not safe_reply_ctx
                        and (not event.mime_type or event.mime_type == "image/jpeg")
                    ):
                        reply = inspect_homework_image(file_bytes, "image/jpeg", event.caption, settings)
                        remember_chat_context(event.chat_id, "Homework photo", reply)
                    else:
                        reply = inspect_homework_file(
                            file_bytes,
                            event.mime_type or "image/jpeg",
                            event.caption,
                            settings,
                            filename=event.file_name,
                            reply_context=safe_reply_ctx,
                        )
                        if not extracted_doc_text:
                            remember_chat_context(
                                event.chat_id,
                                event.file_name or "Uploaded file",
                                reply,
                            )
        else:
            reply = (
                "Right now I support text questions, voice/audio messages (in any language), "
                "homework photos, image files, PDFs, and text files.\n\n"
                + build_menu_text(settings.web_app_url)
            )
            reply_markup = build_telegram_inline_keyboard(settings.web_app_url)
    except Exception:
        logger.exception("Failed handling Telegram event for chat %s", event.chat_id)
        reply = (
            "The AI server is busy or waking up right now. Please try again in 30 seconds, "
            f"or use the web app: {settings.web_app_url}/ai-coach"
        )

    _persist_assistant_output(cfg, user_uuid, event, reply_text=reply)
    send_telegram_message(token, event.chat_id, reply, reply_markup=reply_markup)


def _resolve_callback(
    data: str,
    settings: CoachSettings,
    *,
    user_uuid: uuid.UUID | None = None,
    cfg: AppConfig | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """Map inline button callback_data to Study Coach responses."""
    if data in {"fb:up", "fb:down"} or data.startswith("fb:cat:"):
        if cfg and cfg.database_configured and user_uuid is not None:
            try:
                with get_db_session(cfg.database_url) as session:
                    if data == "fb:up":
                        record_student_feedback(session, user_id=user_uuid, feedback_type="thumbs_up", rating=5)
                    elif data == "fb:down":
                        record_student_feedback(session, user_id=user_uuid, feedback_type="thumbs_down", rating=2)
                    else:
                        cat = data.split("fb:cat:", 1)[1].strip()[:64]
                        record_student_feedback(
                            session,
                            user_id=user_uuid,
                            feedback_type="issue_report",
                            rating=2,
                            error_category=cat,
                        )
            except Exception:
                logger.warning("Failed storing feedback callback.", exc_info=True)
        if data == "fb:up":
            return "Thank you! Glad this study material helped.", None
        if data == "fb:down":
            return (
                "Thanks for letting me know. Tap what needs improvement:",
                {
                    "inline_keyboard": [
                        [
                            {"text": "Incorrect Answer", "callback_data": "fb:cat:incorrect_answer"},
                            {"text": "Missing Diagram", "callback_data": "fb:cat:missing_diagram"},
                        ],
                        [
                            {"text": "Formatting Issue", "callback_data": "fb:cat:poor_formatting"},
                            {"text": "Unclear Explanation", "callback_data": "fb:cat:poor_explanation"},
                        ],
                    ]
                },
            )
        return "Feedback logged for human review. Thank you for helping improve CBSE Study Coach!", None
    mapping = {
        "cmd:pyq": "/pyq",
        "cmd:quiz": "/quiz",
        "cmd:plan": "/plan",
    }
    if data in mapping:
        return route_user_text(mapping[data], settings), None

    if data == "cmd:notes_help":
        return (
            "Which chapter do you want rapid revision notes for? Send a command like:\n"
            "`/notes Quadratic Equations`\n"
            "`/notes Carbon and its Compounds`\n"
            "`/notes Nationalism in India`",
            None,
        )

    if data == "cmd:pdf_help":
        return (
            "Send `/pdf <topic>` or write _Make a PDF of <topic>_ to get a formatted A4 PDF:\n"
            "`/pdf Photosynthesis`\n"
            "`/pdf Electricity important formulas and PYQs`",
            None,
        )

    if data == "cmd:search_help":
        return (
            "Send `/search <query>` (or ask directly about latest CBSE patterns/questions):\n"
            "`/search CBSE Class 10 2026-27 latest exam pattern`\n"
            "`/search CBSE Class 10 Science sample paper questions`",
            None,
        )

    if data == "cmd:image_help":
        return (
            "Send `/image <description>` or write _Create an image of <topic>_:\n"
            "`/image Human heart labeled diagram`\n"
            "`/image Ray diagram for concave mirror`",
            None,
        )

    if data == "cmd:photo_help":
        return (
            "Send a clear photo of your notebook or textbook question directly in this chat "
            "(with an optional caption like _Solve Q3_).\n\n"
            f"Or open the Homework Scanner: {settings.web_app_url}/notes-studio",
            None,
        )

    return build_menu_text(settings.web_app_url), build_telegram_inline_keyboard(settings.web_app_url)


def fetch_and_handle_updates(
    bot_token: str,
    offset: int | None = None,
    timeout: int = POLL_TIMEOUT_SECONDS,
) -> int | None:
    """Fetch one batch of Telegram updates via getUpdates and return the next offset."""
    params: dict[str, Any] = {"timeout": timeout}
    if offset is not None:
        params["offset"] = offset

    resp = requests.get(
        _api_url(bot_token, "getUpdates"),
        params=params,
        timeout=timeout + 10,
    )
    resp.raise_for_status()
    updates = resp.json().get("result") or []

    next_offset = offset
    for update in updates:
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            next_offset = update_id + 1
            if not claim_telegram_update(update_id):
                continue
        try:
            event = extract_telegram_event(update)
            if event is not None:
                handle_telegram_event(event, bot_token=bot_token)
        except Exception:
            logger.exception("Failed processing Telegram update_id=%s", update_id)
    return next_offset


def run_polling(bot_token: str | None = None) -> None:
    """Run local long-polling mode so the bot works without a public webhook URL."""
    logging.basicConfig(level=logging.INFO)
    load_dotenv_if_present()
    token = (bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in environment or .env")

    # Clear webhook (if any) before polling while preserving pending student messages.
    requests.post(
        _api_url(token, "deleteWebhook"),
        json={"drop_pending_updates": False},
        timeout=REQUEST_TIMEOUT_SECONDS,
    ).raise_for_status()
    configure_telegram_profile(token)
    logger.info("Telegram polling started. Press Ctrl+C to stop.")

    offset: int | None = None
    while True:
        try:
            offset = fetch_and_handle_updates(token, offset=offset)
        except KeyboardInterrupt:
            logger.info("Telegram polling stopped.")
            break
        except Exception:
            logger.exception("Polling error; retrying in 3 seconds.")
            time.sleep(3)


if __name__ == "__main__":
    import sys

    if "--setup-profile" in sys.argv:
        load_dotenv_if_present()
        _tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not _tok:
            raise SystemExit("TELEGRAM_BOT_TOKEN is missing.")
        configure_telegram_profile(_tok)
        print("Telegram bot commands and profile configured.")
    else:
        run_polling()
