"""Notificações, dispatchers reais (`httpx`) e parsers de webhook HITL (#03 Telegram / WhatsApp)."""

from __future__ import annotations

import os

import httpx

from src.notifications.hitl import (
    CompositeNotifier,
    HITLApprovalRequest,
    InMemoryNotifier,
    NotificationChannel,
    ParsedHITLCallback,
    RecordedNotification,
    WebhookAuthError,
    WebhookPayloadError,
    build_telegram_hitl_payload,
    build_whatsapp_hitl_payload,
    parse_hitl_button_token,
)
from src.notifications.telegram import TelegramNotifier, parse_telegram_callback
from src.notifications.whatsapp import WhatsAppNotifier, parse_whatsapp_webhook


def create_composite_notifier_from_env(
    *,
    http_client: httpx.Client | None = None,
) -> CompositeNotifier:
    """Constroi `CompositeNotifier` conectando canais configurados em `.env` + fallback local."""
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    wa_url = os.environ.get("WHATSAPP_API_URL", "").strip()
    wa_token = os.environ.get("WHATSAPP_API_TOKEN", "").strip()
    wa_phone = os.environ.get("WHATSAPP_RECIPIENT_PHONE", "").strip()

    tg = (
        TelegramNotifier(bot_token=tg_token, chat_id=tg_chat, http_client=http_client)
        if tg_token and tg_chat
        else None
    )
    wa = (
        WhatsAppNotifier(
            api_url=wa_url,
            api_token=wa_token,
            recipient_phone=wa_phone,
            http_client=http_client,
        )
        if wa_url and wa_token and wa_phone
        else None
    )
    return CompositeNotifier(telegram=tg, whatsapp=wa, fallback=InMemoryNotifier())


__all__ = [
    "CompositeNotifier",
    "HITLApprovalRequest",
    "InMemoryNotifier",
    "NotificationChannel",
    "ParsedHITLCallback",
    "RecordedNotification",
    "TelegramNotifier",
    "WebhookAuthError",
    "WebhookPayloadError",
    "WhatsAppNotifier",
    "build_telegram_hitl_payload",
    "build_whatsapp_hitl_payload",
    "create_composite_notifier_from_env",
    "parse_hitl_button_token",
    "parse_telegram_callback",
    "parse_whatsapp_webhook",
]
