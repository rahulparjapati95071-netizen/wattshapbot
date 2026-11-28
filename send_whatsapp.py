"""CLI entrypoint to generate and send the morning stock summary via CallMeBot."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

import requests

from market_summary import build_briefing, load_config

CALLMEBOT_ENDPOINT = "https://api.callmebot.com/whatsapp.php"
DEFAULT_CONFIG_PATH = Path(__file__).with_name("config.json")
DEFAULT_ENV_PATH = Path(__file__).with_name(".env")


def load_dotenv(env_path: Path) -> None:
    """Populate missing environment variables from a local .env file if present."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def normalize_phone(raw_phone: str) -> str:
    """Return digits-only phone number required by CallMeBot."""
    digits = "".join(ch for ch in raw_phone if ch.isdigit())
    if len(digits) < 10:
        raise ValueError("WHATSAPP_PHONE must include country code and digits (e.g. 919507114920).")
    return digits


def send_callmebot_message(phone: str, api_key: str, message: str, timeout: int = 20) -> str:
    """Send a WhatsApp message using CallMeBot's HTTP API."""
    response = requests.get(
        CALLMEBOT_ENDPOINT,
        params={
            "phone": normalize_phone(phone),
            "text": message,
            "apikey": api_key.strip(),
        },
        timeout=timeout,
    )
    response.raise_for_status()
    return response.text


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Morning Stock Market WhatsApp Briefing")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Print briefing without sending.")
    mode.add_argument("--send", action="store_true", help="Send briefing via CallMeBot.")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to market config JSON file.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the briefing generator and optionally send via CallMeBot."""
    load_dotenv(DEFAULT_ENV_PATH)
    args = parse_args(argv)
    config = load_config(args.config)
    message = build_briefing(config)

    if args.dry_run:
        print(message)
        return 0

    phone = os.environ.get("WHATSAPP_PHONE", "").strip()
    api_key = os.environ.get("CALLMEBOT_API_KEY", "").strip()
    if not phone or not api_key:
        print(
            "Error: WHATSAPP_PHONE and CALLMEBOT_API_KEY environment variables are required.",
            file=sys.stderr,
        )
        return 1

    result = send_callmebot_message(phone, api_key, message)
    print("WhatsApp briefing sent successfully.")
    if result.strip():
        print(result.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
