"""24/7 FastAPI webhook server for Telegram Bot & Meta WhatsApp Cloud API."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
import logging
import os
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from api import api_router
from coach_client import (
    CoachSettings,
    build_menu_text,
    inspect_homework_image,
    load_dotenv_if_present,
    route_user_text,
)
from coach_formatter import days_until_board_exam
from config import AppConfig
from database.session import check_database_health, init_database
from jobs.celery_app import check_redis_health, is_celery_enabled
from jobs.tasks import enqueue_telegram_event
from security.auth import verify_telegram_webhook_secret
from telegram_bot import (
    claim_telegram_update,
    configure_telegram_webhook,
    extract_telegram_event,
    handle_telegram_event,
)
from whatsapp_cloud import (
    IncomingMessage,
    download_media,
    extract_incoming_messages,
    send_text_message,
    verify_webhook_signature,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("study_coach_bot")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize DB (when configured) and register Telegram webhook on startup."""
    load_dotenv_if_present()
    cfg = AppConfig.from_env()
    if cfg.database_configured:
        try:
            init_database(cfg.database_url)
            logger.info("Database schema initialized.")
        except Exception:
            logger.exception("Database initialization failed on startup.")

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    base_url = (
        os.environ.get("TELEGRAM_WEBHOOK_BASE_URL")
        or os.environ.get("RENDER_EXTERNAL_URL")
        or ""
    ).strip().rstrip("/")
    secret_token = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()

    if bot_token and base_url:
        try:
            configure_telegram_webhook(bot_token, f"{base_url}/telegram/webhook", secret_token)
            logger.info("Registered Telegram webhook at %s/telegram/webhook", base_url)
        except Exception:
            logger.exception("Failed auto-registering Telegram webhook on startup.")
    yield


app = FastAPI(title="CBSE Class 10 AI Study Coach — 24/7 Bot", lifespan=lifespan)
app.include_router(api_router)


def _process_single_message(msg: IncomingMessage) -> None:
    """Resolve an incoming WhatsApp message and reply via Meta Cloud API."""
    access_token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not access_token or not phone_number_id:
        logger.error("Missing WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID.")
        return

    settings = CoachSettings.from_env()
    try:
        if msg.msg_type == "text":
            reply = route_user_text(msg.text, settings)
        elif msg.msg_type == "image" and msg.media_id:
            image_bytes = download_media(msg.media_id, access_token)
            reply = inspect_homework_image(image_bytes, msg.mime_type, msg.caption, settings)
        else:
            reply = (
                "Right now I support text questions and homework photos.\n\n"
                + build_menu_text(settings.web_app_url)
            )
    except Exception:
        logger.exception("Failed generating study coach reply for %s", msg.sender)
        reply = (
            "The AI server is busy or waking up right now. Please try again in 30 seconds, "
            f"or use the web app: {settings.web_app_url}/ai-coach"
        )

    try:
        send_text_message(phone_number_id, access_token, msg.sender, reply)
    except Exception:
        logger.exception("Failed sending WhatsApp reply to %s", msg.sender)


@app.get("/")
@app.get("/health")
def health() -> dict[str, Any]:
    """Health check endpoint for Render and uptime monitors."""
    return {
        "status": "ok",
        "service": "cbse-class10-study-coach-bot",
        "days_to_boards": days_until_board_exam(),
        "telegram_configured": bool(os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()),
        "whatsapp_configured": bool(os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()),
        "database": check_database_health(),
        "redis": check_redis_health(),
    }


@app.get("/webhook", response_class=PlainTextResponse)
def verify_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> str:
    """Verify Meta WhatsApp Cloud API webhook subscription."""
    expected_token = os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()
    if hub_mode == "subscribe" and expected_token and hub_verify_token == expected_token:
        return hub_challenge
    raise HTTPException(status_code=403, detail="Webhook verification failed.")


@app.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Accept incoming Meta WhatsApp webhook events and process replies asynchronously."""
    raw_body = await request.body()
    app_secret = os.environ.get("WHATSAPP_APP_SECRET", "").strip()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not verify_webhook_signature(raw_body, signature, app_secret):
        raise HTTPException(status_code=403, detail="Invalid webhook signature.")

    payload = await request.json()
    for msg in extract_incoming_messages(payload):
        background_tasks.add_task(_process_single_message, msg)

    return {"status": "accepted"}


@app.post("/telegram/webhook")
async def receive_telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    """Accept incoming Telegram Bot updates and process replies asynchronously."""
    cfg = AppConfig.from_env()
    expected_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()
    provided_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "").strip()
    if not verify_telegram_webhook_secret(
        provided_secret,
        expected_secret,
        require_secret=cfg.require_webhook_secret,
    ):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret.")

    raw_body = await request.body()
    payload = json.loads(raw_body.decode("utf-8")) if raw_body else await request.json()
    event = extract_telegram_event(payload)
    if event is not None and claim_telegram_update(event.update_id, payload_bytes=raw_body):
        if is_celery_enabled():
            enqueue_telegram_event(event)
        else:
            background_tasks.add_task(handle_telegram_event, event)

    return {"status": "ok"}
