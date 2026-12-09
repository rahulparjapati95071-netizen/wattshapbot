"""Telegram Bot API helpers for 24/7 CBSE Class 10 AI Study Coach."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import html
import logging
import os
import re
import threading
import time
from typing import Any

import requests

from coach_client import (
    CoachSettings,
    build_menu_text,
    extract_image_prompt,
    extract_pdf_topic,
    generate_study_image,
    generate_study_pdf,
    inspect_audio_message,
    inspect_homework_file,
    inspect_homework_image,
    load_dotenv_if_present,
    route_user_text,
)
from coach_formatter import split_whatsapp_message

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


def claim_telegram_update(update_id: int | None) -> bool:
    """Return True the first time an update_id is seen; False for duplicate retries."""
    if update_id is None:
        return True
    with _SEEN_UPDATE_IDS_LOCK:
        if update_id in _SEEN_UPDATE_IDS:
            return False
        _SEEN_UPDATE_IDS[update_id] = None
        while len(_SEEN_UPDATE_IDS) > _MAX_SEEN_UPDATE_IDS:
            _SEEN_UPDATE_IDS.popitem(last=False)
        return True


def clear_seen_updates() -> None:
    """Clear the in-memory update deduplication cache (primarily for tests)."""
    with _SEEN_UPDATE_IDS_LOCK:
        _SEEN_UPDATE_IDS.clear()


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


def _derive_topic_from_reply(reply_text: str) -> str:
    """Build a concise PDF topic title from a replied-to message."""
    for raw_line in (reply_text or "").splitlines():
        cleaned = re.sub(r"^[\s•*\-#]+", "", raw_line).strip(" *_\t")
        if cleaned:
            return cleaned[:60].strip()
    return "CBSE Class 10 Study Notes"


def extract_telegram_event(payload: dict[str, Any]) -> TelegramEvent | None:
    """Extract normalized message or callback_query from a Telegram webhook update."""
    raw_update_id = payload.get("update_id")
    update_id = raw_update_id if isinstance(raw_update_id, int) else None

    callback = payload.get("callback_query")
    if isinstance(callback, dict):
        chat_id = str(((callback.get("message") or {}).get("chat") or {}).get("id", "")).strip()
        data = str(callback.get("data", "")).strip()
        callback_id = str(callback.get("id", "")).strip()
        if not chat_id:
            return None
        return TelegramEvent(
            chat_id=chat_id,
            event_type="callback",
            text=data,
            callback_id=callback_id,
            update_id=update_id,
        )

    msg = payload.get("message") or payload.get("edited_message")
    if not isinstance(msg, dict):
        return None

    chat_id = str((msg.get("chat") or {}).get("id", "")).strip()
    if not chat_id:
        return None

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
            return TelegramEvent(chat_id=chat_id, event_type="id", text=text, update_id=update_id)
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
        )

    return TelegramEvent(chat_id=chat_id, event_type="unsupported", update_id=update_id)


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


def handle_telegram_event(event: TelegramEvent, bot_token: str | None = None) -> None:
    """Process a Telegram text, callback, or photo event and send the reply."""
    load_dotenv_if_present()
    token = (bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        return

    settings = CoachSettings.from_env()
    reply_markup: dict[str, Any] | None = None

    if event.event_type == "callback":
        answer_callback_query(token, event.callback_id)

    send_chat_action(token, event.chat_id, "typing")

    try:
        if event.event_type == "id":
            reply = f"Your Telegram Chat ID: `{event.chat_id}`"
        elif event.event_type == "callback":
            reply, reply_markup = _resolve_callback(event.text, settings)
        elif event.event_type == "text":
            pdf_topic = extract_pdf_topic(event.text)
            pdf_source_context = ""
            if pdf_topic is not None and event.reply_to_text and (
                pdf_topic == "" or pdf_topic.lower() in _VAGUE_REPLY_TARGETS
            ):
                pdf_topic = _derive_topic_from_reply(event.reply_to_text)
                pdf_source_context = event.reply_to_text

            if pdf_topic == "":
                reply = (
                    "What topic should I turn into a PDF? Send a command like:\n"
                    "`/pdf Photosynthesis`\n"
                    "`/pdf Quadratic Equations formulas and PYQs`"
                )
            elif pdf_topic:
                send_chat_action(token, event.chat_id, "upload_document")
                progress_state: dict[str, int | None] = {"msg_id": None}

                def _on_pdf_progress(status_msg: str) -> None:
                    progress_state["msg_id"] = _send_or_update_progress(
                        token, event.chat_id, progress_state["msg_id"], status_msg
                    )

                try:
                    pdf_bytes, filename = (
                        generate_study_pdf(
                            pdf_topic,
                            settings,
                            source_context=pdf_source_context,
                            progress_callback=_on_pdf_progress,
                        )
                        if pdf_source_context
                        else generate_study_pdf(
                            pdf_topic,
                            settings,
                            progress_callback=_on_pdf_progress,
                        )
                    )
                except Exception as pdf_exc:
                    _delete_message_quietly(token, event.chat_id, progress_state["msg_id"])
                    logger.exception("PDF generation failed for topic '%s': %s", pdf_topic, pdf_exc)
                    reply = (
                        f"Sorry, I could not generate a valid PDF for *{pdf_topic}* right now. "
                        "Please try again or specify a shorter chapter/topic."
                    )
                else:
                    _delete_message_quietly(token, event.chat_id, progress_state["msg_id"])
                    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
                        logger.error("Refusing to deliver invalid PDF bytes for topic '%s'.", pdf_topic)
                        reply = (
                            f"Sorry, the PDF for *{pdf_topic}* failed quality validation and was not sent. "
                            "Please try again."
                        )
                    else:
                        send_telegram_document(
                            token,
                            event.chat_id,
                            pdf_bytes,
                            filename,
                            caption=f"Here is your CBSE Class 10 PDF on *{pdf_topic}*.",
                        )
                        return
            else:
                img_prompt = extract_image_prompt(event.text)
                if img_prompt == "":
                    reply = (
                        "What diagram or image should I create? Send a command like:\n"
                        "`/image Human heart labeled diagram`\n"
                        "`/image Dispersion of light through glass prism`"
                    )
                elif img_prompt:
                    send_chat_action(token, event.chat_id, "upload_photo")
                    img_bytes, mime_type, engine = generate_study_image(img_prompt, settings)
                    send_telegram_photo(
                        token,
                        event.chat_id,
                        img_bytes,
                        mime_type=mime_type,
                        caption=f"*{img_prompt}* (_Generated via {engine}_)",
                    )
                    return
                else:
                    cmd = event.text.strip().lower().lstrip("/").split("@", 1)[0].split(" ", 1)[0]
                    skip_reply_media_cmds = {
                        "hi", "hello", "hey", "start", "menu", "help", "?",
                        "app", "links", "studio", "studios", "website",
                        "pyq", "quiz", "notes", "plan", "countdown", "target", "revision",
                        "search", "web",
                    }
                    if event.reply_to_file_id and not event.reply_to_text and cmd not in skip_reply_media_cmds:
                        file_bytes = download_telegram_file(token, event.reply_to_file_id)
                        reply = inspect_homework_file(
                            file_bytes,
                            event.reply_to_mime_type or "image/jpeg",
                            event.text,
                            settings,
                            filename=event.reply_to_file_name,
                            reply_context=event.reply_to_caption,
                        )
                    elif event.reply_to_text:
                        reply = route_user_text(event.text, settings, reply_context=event.reply_to_text)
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
                if event.event_type == "audio":
                    reply = inspect_audio_message(
                        file_bytes,
                        event.mime_type or "audio/ogg",
                        event.caption,
                        settings,
                        filename=event.file_name,
                        reply_context=event.reply_to_text,
                    )
                elif (
                    event.event_type == "image"
                    and not event.file_name
                    and not event.reply_to_text
                    and (not event.mime_type or event.mime_type == "image/jpeg")
                ):
                    reply = inspect_homework_image(file_bytes, "image/jpeg", event.caption, settings)
                else:
                    reply = inspect_homework_file(
                        file_bytes,
                        event.mime_type or "image/jpeg",
                        event.caption,
                        settings,
                        filename=event.file_name,
                        reply_context=event.reply_to_text,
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

    send_telegram_message(token, event.chat_id, reply, reply_markup=reply_markup)


def _resolve_callback(data: str, settings: CoachSettings) -> tuple[str, dict[str, Any] | None]:
    """Map inline button callback_data to Study Coach responses."""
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
