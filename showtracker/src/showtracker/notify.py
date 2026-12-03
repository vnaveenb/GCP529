"""Notifiers. Telegram is the default; Console is used when no token is set."""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

log = logging.getLogger(__name__)


class Notifier(Protocol):
    def send(self, text: str) -> None: ...


class ConsoleNotifier:
    def send(self, text: str) -> None:
        print("\n" + "=" * 60 + "\n" + text + "\n" + "=" * 60, flush=True)


class TelegramNotifier:
    """Uses the Telegram Bot API. Talks to api.telegram.org only."""

    def __init__(self, token: str, chat_id: str, client: httpx.Client | None = None):
        if not token or not chat_id:
            raise ValueError("Telegram needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
        self.url = f"https://api.telegram.org/bot{token}/sendMessage"
        self.chat_id = chat_id
        self.client = client or httpx.Client(timeout=20)

    def send(self, text: str) -> None:
        # Telegram caps messages at 4096 chars.
        for chunk in _chunks(text, 4000):
            r = self.client.post(
                self.url,
                json={"chat_id": self.chat_id, "text": chunk, "disable_web_page_preview": True},
            )
            if r.status_code != 200:
                # Don't log the URL: it contains the bot token.
                log.error("Telegram send failed: %s %s", r.status_code, r.text[:300])
                r.raise_for_status()


def _chunks(text: str, n: int):
    while text:
        yield text[:n]
        text = text[n:]


def make_notifier(token: str, chat_id: str) -> Notifier:
    if token and chat_id:
        return TelegramNotifier(token, chat_id)
    log.warning("No Telegram token/chat id set; printing alerts to the console instead")
    return ConsoleNotifier()
