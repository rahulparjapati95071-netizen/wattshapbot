"""Telegram Bot API helpers for 24/7 CBSE Class 10 AI Study Coach."""

from __future__ import annotations

from dataclasses import dataclass
import html
import logging
import os
import re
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
    "English, Hindi or IT doubt, create downloadable PDFs (/pdf), search the web for latest "
    "exam patterns (/search), generate study images (/image), practice PYQs (/pyq), or send homework photos."
)

BOT_SHORT_DESCRIPTION = (
    "24/7 CBSE Class 10 AI Study Coach — doubts, PDFs, web search, images, PYQs & notes."
)


@dataclass(frozen=True)
class TelegramEvent:
    """Normalized incoming Telegram message or inline button callback."""

    chat_id: str
    event_type: str  # "text" | "image" | "callback" | "id" | "unsupported"
    text: str = ""
    file_id: str = ""
    caption: str = ""
    callback_id: str = ""


def _api_url(bot_token: str, method: str) -> str:
    return f"{TELEGRAM_API_BASE}/bot{bot_token}/{method}"


def whatsapp_md_to_telegram_html(text: str) -> str:
    """Safely convert *bold*, _italic_, and `code` markers into Telegram HTML."""
    escaped = html.escape(text or "")
    escaped = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<![\w/])_([^_\n]+)_(?![\w/])", r"<i>\1</i>", escaped)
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


def extract_telegram_event(payload: dict[str, Any]) -> TelegramEvent | None:
    """Extract normalized message or callback_query from a Telegram webhook update."""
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
        )

    msg = payload.get("message") or payload.get("edited_message")
    if not isinstance(msg, dict):
        return None

    chat_id = str((msg.get("chat") or {}).get("id", "")).strip()
    if not chat_id:
        return None

    text = str(msg.get("text", "")).strip()
    if text:
        if text.lower().split("@", 1)[0] == "/id":
            return TelegramEvent(chat_id=chat_id, event_type="id", text=text)
        return TelegramEvent(chat_id=chat_id, event_type="text", text=text)

    photos = msg.get("photo")
    if isinstance(photos, list) and photos:
        best_photo = photos[-1]
        return TelegramEvent(
            chat_id=chat_id,
            event_type="image",
            file_id=str(best_photo.get("file_id", "")),
            caption=str(msg.get("caption", "")).strip(),
        )

    return TelegramEvent(chat_id=chat_id, event_type="unsupported")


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
            if pdf_topic == "":
                reply = (
                    "What topic should I turn into a PDF? Send a command like:\n"
                    "`/pdf Photosynthesis`\n"
                    "`/pdf Quadratic Equations formulas and PYQs`"
                )
            elif pdf_topic:
                send_chat_action(token, event.chat_id, "upload_document")
                try:
                    pdf_bytes, filename = generate_study_pdf(pdf_topic, settings)
                except Exception as pdf_exc:
                    logger.exception("PDF generation failed for topic '%s': %s", pdf_topic, pdf_exc)
                    reply = (
                        f"Sorry, I could not generate a valid PDF for *{pdf_topic}* right now. "
                        "Please try again or specify a shorter chapter/topic."
                    )
                else:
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
                    reply = route_user_text(event.text, settings)
                    cmd = event.text.strip().lower().lstrip("/").split("@", 1)[0]
                    if cmd in {"hi", "hello", "hey", "start", "menu", "help", "?"}:
                        reply_markup = build_telegram_inline_keyboard(settings.web_app_url)
        elif event.event_type == "image" and event.file_id:
            image_bytes = download_telegram_file(token, event.file_id)
            reply = inspect_homework_image(image_bytes, "image/jpeg", event.caption, settings)
        else:
            reply = (
                "Right now I support text questions and homework photos.\n\n"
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
        event = extract_telegram_event(update)
        if event is not None:
            handle_telegram_event(event, bot_token=bot_token)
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
