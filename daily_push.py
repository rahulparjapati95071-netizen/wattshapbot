"""Scheduled 6:00 AM & 6:00 PM IST Class 10 PYQ + Board Countdown push (Telegram/WhatsApp)."""

from __future__ import annotations

import argparse
import os
import sys

from coach_client import CoachSettings, ask_study_coach_api, load_dotenv_if_present
from coach_formatter import days_until_board_exam
from telegram_bot import build_telegram_inline_keyboard, send_telegram_message
from whatsapp_cloud import send_template_message, send_text_message


def build_daily_pyq_message(settings: CoachSettings) -> str:
    """Generate a daily CBSE Class 10 Board countdown + repeated PYQ briefing."""
    days_left = days_until_board_exam()
    prompt = (
        "Give 1 most repeated CBSE Class 10 Board PYQ (Science or Maths, 3 marks) "
        "with a short step-by-step solution and 1 examiner marking tip."
    )
    pyq_body = ask_study_coach_api(prompt, settings)
    return (
        f"*CBSE Class 10 Daily Board Booster* ({days_left} Days to Boards)\n\n"
        f"{pyq_body}\n\n"
        f"Practice more PYQs & Mock Tests: {settings.web_app_url}/tests"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Daily CBSE Class 10 PYQ Push")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Print daily message only.")
    mode.add_argument("--send", action="store_true", help="Send to configured channels.")
    parser.add_argument(
        "--channel",
        choices=("auto", "telegram", "whatsapp", "all"),
        default="auto",
        help="Target channel (auto sends to whichever channel secrets are configured).",
    )
    return parser.parse_args(argv)


def _send_telegram(message: str, settings: CoachSettings) -> bool:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return False

    send_telegram_message(
        bot_token=bot_token,
        chat_id=chat_id,
        text=message,
        reply_markup=build_telegram_inline_keyboard(settings.web_app_url),
    )
    print(f"Daily Class 10 PYQ push sent to Telegram ({chat_id}).")
    return True


def _send_whatsapp(message: str) -> bool:
    access_token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    recipient = os.environ.get("DEFAULT_RECIPIENT_PHONE", "").strip()
    template_name = os.environ.get("WHATSAPP_TEMPLATE_NAME", "").strip()
    template_lang = os.environ.get("WHATSAPP_TEMPLATE_LANG", "en").strip() or "en"

    if not access_token or not phone_number_id or not recipient:
        return False

    if template_name:
        send_template_message(
            phone_number_id=phone_number_id,
            access_token=access_token,
            to=recipient,
            template_name=template_name,
            language_code=template_lang,
            body_params=[str(days_until_board_exam()), message[:900]],
        )
    else:
        send_text_message(phone_number_id, access_token, recipient, message)
    print("Daily Class 10 PYQ push sent to WhatsApp.")
    return True


def main(argv: list[str] | None = None) -> int:
    """Generate and optionally send the scheduled Class 10 Board booster."""
    load_dotenv_if_present()
    args = parse_args(argv)
    settings = CoachSettings.from_env()
    message = build_daily_pyq_message(settings)

    if args.dry_run:
        print(message)
        return 0

    sent_any = False
    if args.channel in ("auto", "telegram", "all"):
        sent_any = _send_telegram(message, settings) or sent_any
    if args.channel in ("auto", "whatsapp", "all"):
        sent_any = _send_whatsapp(message) or sent_any

    if not sent_any:
        print(
            "Error: Configure TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID or "
            "Meta WhatsApp Cloud API secrets.",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
