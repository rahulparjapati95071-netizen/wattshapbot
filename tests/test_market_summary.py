"""Unit tests for market summary generation and WhatsApp delivery."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from market_summary import (
    IST,
    QuoteSnapshot,
    build_briefing,
    compute_change,
    format_quote_line,
    parse_rss_headlines,
    truncate_message,
)
from send_whatsapp import main, normalize_phone, send_callmebot_message


def test_compute_change_positive_negative_and_missing():
    delta, pct = compute_change(110.0, 100.0)
    assert delta == pytest.approx(10.0)
    assert pct == pytest.approx(10.0)

    delta_neg, pct_neg = compute_change(95.0, 100.0)
    assert delta_neg == pytest.approx(-5.0)
    assert pct_neg == pytest.approx(-5.0)

    assert compute_change(100.0, None) == (None, None)
    assert compute_change(100.0, 0.0) == (None, None)


def test_parse_rss_headlines_deduplicates_and_limits():
    xml_payload = """<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0">
      <channel>
        <item><title>Nifty ends higher led by banks</title></item>
        <item><title>Nifty ends higher led by banks</title></item>
        <item><title>Fed holds rates steady</title></item>
        <item><title>Gold rises on global cues</title></item>
      </channel>
    </rss>
    """
    titles = parse_rss_headlines(xml_payload, limit=2)
    assert titles == [
        "Nifty ends higher led by banks",
        "Fed holds rates steady",
    ]


def test_format_quote_line_variants():
    up = QuoteSnapshot("NIFTY 50", "^NSEI", 24123.45, 120.5, 0.502, "27 Nov")
    down = QuoteSnapshot("NASDAQ", "^IXIC", 18900.1, -95.0, -0.5, "27 Nov")
    missing = QuoteSnapshot("Test", "TST", None, None, None, None)

    assert format_quote_line(up) == "• NIFTY 50: 24,123.45 (🟢 +0.50%) (27 Nov)"
    assert format_quote_line(down) == "• NASDAQ: 18,900.10 (🔴 -0.50%) (27 Nov)"
    assert format_quote_line(missing) == "• Test: N/A"


def test_truncate_message_respects_limit():
    short = "hello"
    assert truncate_message(short, max_chars=20) == "hello"

    long_text = "x" * 100
    truncated = truncate_message(long_text, max_chars=30)
    assert len(truncated) <= 30
    assert truncated.endswith("...(truncated)")


def test_build_briefing_with_mocked_sources():
    config = {
        "sections": [
            {
                "title": "Indian Markets",
                "items": [{"name": "NIFTY 50", "symbol": "^NSEI"}],
            }
        ],
        "custom_tickers": [{"name": "Reliance", "symbol": "RELIANCE.NS"}],
        "news_feeds": ["https://example.com/rss"],
        "max_headlines": 2,
    }
    fixed_time = datetime(2026, 11, 29, 6, 0, tzinfo=IST)

    with (
        patch("market_summary.fetch_quote") as mock_quote,
        patch("market_summary.fetch_headlines", return_value=["Markets rally"]),
    ):
        mock_quote.side_effect = [
            QuoteSnapshot("NIFTY 50", "^NSEI", 24000.0, 100.0, 0.42, "28 Nov"),
            QuoteSnapshot("Reliance", "RELIANCE.NS", 1300.0, -10.0, -0.76, "28 Nov"),
        ]
        message = build_briefing(config, now_ist=fixed_time)

    assert "*Good Morning Market Brief* (29 Nov 2026, 06:00 AM IST)" in message
    assert "*Indian Markets*" in message
    assert "*Watchlist*" in message
    assert "*Top Headlines*" in message
    assert "• Markets rally" in message


def test_normalize_phone_and_send_callmebot():
    assert normalize_phone("+91 95071-14920") == "919507114920"
    with pytest.raises(ValueError):
        normalize_phone("12345")

    mock_response = Mock()
    mock_response.text = "Message queued"
    mock_response.raise_for_status = Mock()

    with patch("send_whatsapp.requests.get", return_value=mock_response) as mock_get:
        resp = send_callmebot_message("+91 9507114920", "secret_key", "Hello")

    assert resp == "Message queued"
    mock_get.assert_called_once()
    _, kwargs = mock_get.call_args
    assert kwargs["params"]["phone"] == "919507114920"
    assert kwargs["params"]["apikey"] == "secret_key"
    assert kwargs["params"]["text"] == "Hello"


def test_cli_dry_run_and_missing_env(tmp_path: Path, monkeypatch, capsys):
    cfg = tmp_path / "config.json"
    cfg.write_text('{"sections": [], "news_feeds": []}', encoding="utf-8")

    with patch("send_whatsapp.build_briefing", return_value="Sample Brief"):
        exit_code = main(["--dry-run", "--config", str(cfg)])
        assert exit_code == 0
        assert "Sample Brief" in capsys.readouterr().out

        monkeypatch.delenv("WHATSAPP_PHONE", raising=False)
        monkeypatch.delenv("CALLMEBOT_API_KEY", raising=False)
        monkeypatch.setattr("send_whatsapp.DEFAULT_ENV_PATH", tmp_path / "missing.env")
        fail_code = main(["--send", "--config", str(cfg)])
        assert fail_code == 1
