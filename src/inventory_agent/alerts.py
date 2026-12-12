"""Alert delivery with per-product idempotency.

Notifiers: console (demo/CI), file (n8n/report handoff), Telegram (real
delivery when the operator supplies bot credentials via environment).
"""
import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Optional


class ConsoleNotifier:
    def __init__(self):
        self.sent = []

    def send(self, text: str) -> None:
        self.sent.append(text)
        print(text)


class FileNotifier:
    """Append alerts to a text file an automation (n8n/cron) can pick up."""

    def __init__(self, path):
        self.path = Path(path)
        self.sent = []

    def send(self, text: str) -> None:
        self.sent.append(text)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(text.rstrip() + "\n---\n")


class TelegramNotifier:
    """Needs TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID env vars.

    The opener is injectable so delivery is unit-tested without a live bot.
    """

    def __init__(self, token=None, chat_id=None, opener=None, timeout=10):
        self.token = token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")
        if not self.token or not self.chat_id:
            raise ValueError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required")
        self.opener = opener or urllib.request.urlopen
        self.timeout = timeout
        self.sent = []

    def send(self, text: str) -> None:
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        data = json.dumps({"chat_id": self.chat_id, "text": text}).encode()
        request = urllib.request.Request(url, data, {"Content-Type": "application/json"})
        with self.opener(request, timeout=self.timeout) as response:
            body = response.read()
        payload = json.loads(body) if body else {}
        if payload.get("ok") is False:
            raise RuntimeError(f"Telegram rejected the alert: {payload.get('description', 'unknown error')}")
        self.sent.append(text)


def make_notifier(kind: str = None):
    """Build a notifier from ``ALERT_NOTIFIER`` (console|file|telegram)."""
    kind = (kind or os.getenv("ALERT_NOTIFIER") or "console").strip().lower()
    if kind == "console":
        return ConsoleNotifier()
    if kind == "file":
        return FileNotifier(os.getenv("ALERT_FILE", "reports/alerts.txt"))
    if kind == "telegram":
        return TelegramNotifier()
    raise ValueError(f"unknown ALERT_NOTIFIER {kind!r} (expected console, file or telegram)")


class AlertManager:
    def __init__(self, store, notifier, window_hours: int = 24):
        self.store, self.notifier, self.window = store, notifier, window_hours * 3600

    def maybe_send(self, asin: str, text: str, now: Optional[float] = None) -> bool:
        """Send unless the same product was alerted inside the window (idempotency)."""
        now = time.time() if now is None else now
        last = self.store.last_alert(asin)
        if last is not None and now - last < self.window:
            return False
        self.notifier.send(text)
        self.store.record_alert(asin, now)
        return True
