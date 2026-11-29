"""Client layer connecting Telegram/WhatsApp commands & doubts to CBSE Class 10 AI Study Coach."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import os
from pathlib import Path
import requests

from coach_formatter import days_until_board_exam, format_coach_reply

DEFAULT_API_BASE = "https://cbse-ai-study-coach-4g8s.onrender.com/api"
DEFAULT_WEB_URL = "https://cbse-ai-study-coach-cbqj.vercel.app"
REQUEST_TIMEOUT_SECONDS = 40


def load_dotenv_if_present(env_path: str | Path | None = None) -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    path = Path(env_path) if env_path else Path(__file__).resolve().with_name(".env")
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


@dataclass(frozen=True)
class CoachSettings:
    """Runtime settings for the CBSE Class 10 AI Study Coach bridge."""

    api_base: str
    web_app_url: str
    gemini_api_key: str = ""

    @classmethod
    def from_env(cls) -> "CoachSettings":
        load_dotenv_if_present()
        return cls(
            api_base=os.environ.get("COACH_API_BASE", DEFAULT_API_BASE).rstrip("/"),
            web_app_url=os.environ.get("WEB_APP_URL", DEFAULT_WEB_URL).rstrip("/"),
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        )


def build_menu_text(web_url: str) -> str:
    """Build the interactive command menu for Class 10 students."""
    days_left = days_until_board_exam()
    return (
        "*CBSE Class 10 AI Study Coach (2026–27)*\n"
        f"Board Exam Countdown (Feb 16, 2027): *{days_left} days left*\n\n"
        "*Commands:*\n"
        "• Seedha apna *NCERT doubt* bhejo (e.g. _Explain Ohm's Law_)\n"
        "• *pyq* — Repeated CBSE Board PYQ + solution\n"
        "• *quiz* — Quick Board MCQ practice question\n"
        "• *notes <chapter>* — High-yield revision notes & flashcards\n"
        "• *plan* — Today's Class 10 revision target\n"
        "• *app* — Direct links to Notes, Visual & Test Studios\n"
        "• *Photo bhejo* — Notebook / homework doubt scan\n\n"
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
        f"• Settings & Daily Email PYQs: {web_url}/settings"
    )


def ask_study_coach_api(prompt: str, settings: CoachSettings) -> str:
    """Call POST /api/ai/demo-chat on the Render backend and format the reply."""
    url = f"{settings.api_base}/ai/demo-chat"
    response = requests.post(
        url,
        json={"message": prompt},
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    data = response.json()
    raw_reply = (data.get("data") or {}).get("reply") or data.get("reply") or ""
    return format_coach_reply(str(raw_reply))


def route_user_text(user_text: str, settings: CoachSettings) -> str:
    """Map Telegram/WhatsApp slash commands or natural questions to Study Coach responses."""
    raw = (user_text or "").strip()
    normalized = raw.lstrip("/")
    if "@" in normalized.split(" ", 1)[0]:
        cmd_part, *rest = normalized.split(" ", 1)
        normalized = cmd_part.split("@", 1)[0] + (f" {rest[0]}" if rest else "")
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
        return ask_study_coach_api(prompt, settings)

    if lowered == "pyq" or lowered.startswith("pyq "):
        topic = normalized[3:].strip()
        focus = f" on '{topic}'" if topic else " from Mathematics or Science"
        prompt = (
            f"Give 1 high-probability repeated CBSE Class 10 Board PYQ{focus} (2–3 marks) "
            "with year tag, step-by-step model solution, and marking scheme tip."
        )
        return ask_study_coach_api(prompt, settings)

    if lowered == "quiz" or lowered.startswith("quiz "):
        topic = normalized[4:].strip()
        focus = f" on '{topic}'" if topic else " from CBSE Class 10 Science or Maths"
        prompt = (
            f"Give 1 CBSE Class 10 Board Section-A MCQ{focus} with 4 options (A, B, C, D), "
            "followed by the correct option and a crisp 2-line explanation."
        )
        return ask_study_coach_api(prompt, settings)

    if lowered == "notes":
        return (
            "Kis chapter ke rapid revision notes chahiye? Aise likh kar bhejein:\n"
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
        return ask_study_coach_api(prompt, settings)

    return ask_study_coach_api(raw, settings)


def inspect_homework_image(
    image_bytes: bytes,
    mime_type: str,
    caption: str,
    settings: CoachSettings,
) -> str:
    """Solve a homework photo via Gemini Vision if configured, else guide cleanly."""
    if not settings.gemini_api_key:
        return (
            "Photo mila! Homework image scan karne ke liye server par `GEMINI_API_KEY` set karein, "
            f"ya apna photo seedha Notes Studio Homework Scanner par upload karein:\n"
            f"{settings.web_app_url}/notes-studio\n\n"
            "Ya question text mein type karke bhejein — main turant step-by-step solve kar dunga!"
        )

    prompt = (
        "You are CBSE Class 10 AI Study Coach. Read the student's notebook/homework image "
        "carefully and provide an NCERT-aligned step-by-step solution, formula, and board tip "
        "in concise plain text (no raw LaTeX). "
        f"Student note: {caption or 'Solve this Class 10 question.'}"
    )
    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={settings.gemini_api_key}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type or "image/jpeg",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ]
    }
    response = requests.post(endpoint, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    candidates = response.json().get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    answer = "\n".join(str(p.get("text", "")) for p in parts if p.get("text")).strip()
    return answer or "Image clear nahi dikh rahi, kripya saaf photo ya text question bhejein."
