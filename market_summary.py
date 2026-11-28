"""Fetch stock market snapshots and headlines, then format a WhatsApp briefing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import requests
import yfinance as yf

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_TIMEOUT_SECONDS = 15
MAX_MESSAGE_CHARS = 1800


@dataclass(frozen=True)
class QuoteSnapshot:
    """Normalized snapshot for a single ticker."""

    name: str
    symbol: str
    price: float | None
    change: float | None
    change_pct: float | None
    as_of: str | None


def load_config(config_path: Path) -> dict[str, Any]:
    """Load non-secret market and news feed configuration from JSON."""
    with config_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def compute_change(latest: float, previous: float | None) -> tuple[float | None, float | None]:
    """Compute absolute and percentage change from previous close."""
    if previous is None or previous == 0:
        return None, None
    delta = latest - previous
    pct = (delta / previous) * 100.0
    return delta, pct


def fetch_quote(name: str, symbol: str) -> QuoteSnapshot:
    """Fetch the latest closing price and daily change for a Yahoo Finance symbol."""
    try:
        history = yf.Ticker(symbol).history(period="5d", auto_adjust=False)
        if history is None or history.empty or "Close" not in history:
            return QuoteSnapshot(name, symbol, None, None, None, None)

        closes = history["Close"].dropna()
        if closes.empty:
            return QuoteSnapshot(name, symbol, None, None, None, None)

        latest_price = float(closes.iloc[-1])
        previous_price = float(closes.iloc[-2]) if len(closes) >= 2 else None
        delta, pct = compute_change(latest_price, previous_price)

        last_index = closes.index[-1]
        as_of = last_index.strftime("%d %b") if hasattr(last_index, "strftime") else None
        return QuoteSnapshot(name, symbol, latest_price, delta, pct, as_of)
    except Exception:
        return QuoteSnapshot(name, symbol, None, None, None, None)


def parse_rss_headlines(xml_text: str, limit: int) -> list[str]:
    """Extract up to `limit` unique headline titles from an RSS XML payload."""
    if limit <= 0 or not xml_text.strip():
        return []

    root = ET.fromstring(xml_text)
    headlines: list[str] = []
    seen: set[str] = set()

    for item in root.findall(".//item/title"):
        title = (item.text or "").strip()
        if not title or title in seen:
            continue
        seen.add(title)
        headlines.append(title)
        if len(headlines) >= limit:
            break

    return headlines


def fetch_headlines(
    feed_urls: list[str],
    limit: int = 3,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> list[str]:
    """Fetch top market headlines from configured RSS feeds with graceful fallback."""
    collected: list[str] = []
    seen: set[str] = set()

    for url in feed_urls:
        if len(collected) >= limit:
            break
        try:
            response = requests.get(
                url,
                timeout=timeout,
                headers={"User-Agent": "whatsapp-stock-bot/1.0"},
            )
            response.raise_for_status()
            for title in parse_rss_headlines(response.text, limit - len(collected)):
                if title not in seen:
                    seen.add(title)
                    collected.append(title)
        except Exception:
            continue

    return collected


def format_quote_line(quote: QuoteSnapshot) -> str:
    """Format a single quote snapshot into a concise WhatsApp line."""
    if quote.price is None:
        return f"• {quote.name}: N/A"

    price_str = f"{quote.price:,.2f}"
    if quote.change is None or quote.change_pct is None:
        return f"• {quote.name}: {price_str}"

    arrow = "🟢" if quote.change >= 0 else "🔴"
    sign = "+" if quote.change >= 0 else ""
    date_tag = f" ({quote.as_of})" if quote.as_of else ""
    return f"• {quote.name}: {price_str} ({arrow} {sign}{quote.change_pct:.2f}%){date_tag}"


def truncate_message(text: str, max_chars: int = MAX_MESSAGE_CHARS) -> str:
    """Keep the message within CallMeBot URL length safety limits."""
    if len(text) <= max_chars:
        return text
    suffix = "\n...(truncated)"
    return text[: max_chars - len(suffix)].rstrip() + suffix


def build_briefing(config: dict[str, Any], now_ist: datetime | None = None) -> str:
    """Gather all configured market sections and headlines into a WhatsApp message."""
    timestamp = now_ist or datetime.now(IST)
    lines: list[str] = [
        f"*Good Morning Market Brief* ({timestamp.strftime('%d %b %Y, %I:%M %p IST')})",
        "",
    ]

    sections = list(config.get("sections", []))
    custom_tickers = config.get("custom_tickers") or []
    if custom_tickers:
        sections.append({"title": "Watchlist", "items": custom_tickers})

    for section in sections:
        title = section.get("title", "Markets")
        items = section.get("items") or []
        if not items:
            continue
        lines.append(f"*{title}*")
        for item in items:
            snapshot = fetch_quote(item["name"], item["symbol"])
            lines.append(format_quote_line(snapshot))
        lines.append("")

    max_headlines = int(config.get("max_headlines", 3))
    headlines = fetch_headlines(config.get("news_feeds") or [], limit=max_headlines)
    if headlines:
        lines.append("*Top Headlines*")
        for headline in headlines:
            lines.append(f"• {headline}")

    return truncate_message("\n".join(lines).strip())
