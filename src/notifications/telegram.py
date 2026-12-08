"""Dispatcher real `TelegramNotifier` (`httpx`) e parser autenticado `parse_telegram_callback`."""

from __future__ import annotations

import hmac
from collections.abc import Mapping
from typing import Any

import httpx

from src.domain.enums import HITLChannel
from src.notifications.hitl import (
    HITLApprovalRequest,
    NotificationChannel,
    ParsedHITLCallback,
    WebhookAuthError,
    WebhookPayloadError,
    build_telegram_hitl_payload,
    parse_hitl_button_token,
)

TELEGRAM_SECRET_HEADER = "x-telegram-bot-api-secret-token"


class TelegramNotifier(NotificationChannel):
    """Envia mensagens e botões inline HITL via Telegram Bot API (`httpx`)."""

    def __init__(
        self,
        *,
        bot_token: str,
        chat_id: str,
        api_base_url: str = "https://api.telegram.org",
        timeout_sec: float = 15.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        cleaned_token = bot_token.strip()
        cleaned_chat = chat_id.strip()
        if not cleaned_token or not cleaned_chat:
            raise ValueError("TelegramNotifier exige bot_token e chat_id não-vazios.")
        self.bot_token = cleaned_token
        self.chat_id = cleaned_chat
        self.api_base_url = api_base_url.rstrip("/")
        self.timeout_sec = timeout_sec
        self._client = http_client
        self._owns_client = http_client is None

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout_sec)
        return self._client

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()

    def _endpoint(self, method: str) -> str:
        return f"{self.api_base_url}/bot{self.bot_token}/{method}"

    def send_hitl_request(
        self,
        request: HITLApprovalRequest,
        *,
        channels: list[HITLChannel] | None = None,
    ) -> dict[HITLChannel, dict[str, Any]]:
        if channels is not None and HITLChannel.TELEGRAM not in channels:
            return {}
        payload = build_telegram_hitl_payload(request, chat_id=self.chat_id)
        resp = self._http().post(self._endpoint("sendMessage"), json=payload)
        resp.raise_for_status()
        return {HITLChannel.TELEGRAM: payload}

    def send_alert(
        self,
        *,
        episode_id: str,
        title: str,
        message: str,
        channels: list[HITLChannel] | None = None,
    ) -> None:
        if channels is not None and HITLChannel.TELEGRAM not in channels:
            return
        payload = {
            "chat_id": self.chat_id,
            "text": f"[{title}] Ep {episode_id}: {message}",
        }
        resp = self._http().post(self._endpoint("sendMessage"), json=payload)
        resp.raise_for_status()

    def answer_callback_query(self, callback_query_id: str, *, text: str = "Recebido") -> None:
        """Confirma toque do botão inline na Telegram Bot API (`answerCallbackQuery`)."""
        resp = self._http().post(
            self._endpoint("answerCallbackQuery"),
            json={"callback_query_id": callback_query_id, "text": text},
        )
        resp.raise_for_status()


def _header_case_insensitive(headers: Mapping[str, str], target_lower: str) -> str | None:
    for key, val in headers.items():
        if key.lower() == target_lower:
            return val
    return None


def parse_telegram_callback(
    payload: Mapping[str, Any],
    *,
    headers: Mapping[str, str],
    expected_secret_token: str,
) -> ParsedHITLCallback:
    """Valida `X-Telegram-Bot-Api-Secret-Token` e converte `callback_query` em decisão HITL."""
    secret = expected_secret_token.strip()
    if not secret:
        raise WebhookAuthError("TELEGRAM_WEBHOOK_SECRET não configurado no servidor.")

    received = _header_case_insensitive(headers, TELEGRAM_SECRET_HEADER)
    if not received or not hmac.compare_digest(received.strip(), secret):
        raise WebhookAuthError("Header X-Telegram-Bot-Api-Secret-Token ausente ou inválido.")

    cbq = payload.get("callback_query")
    if not isinstance(cbq, Mapping):
        raise WebhookPayloadError("Update do Telegram não contém callback_query válido.")

    raw_data = cbq.get("data")
    if not isinstance(raw_data, str) or not raw_data.strip():
        raise WebhookPayloadError("callback_query.data ausente ou vazio.")

    episode_id, gate_id, decision, abort = parse_hitl_button_token(raw_data)
    sender_obj = cbq.get("from")
    sender_id: str | None = None
    if isinstance(sender_obj, Mapping):
        uid = sender_obj.get("username") or sender_obj.get("id")
        if uid is not None:
            sender_id = str(uid)

    cb_id = str(cbq["id"]) if cbq.get("id") is not None else None
    return ParsedHITLCallback(
        channel=HITLChannel.TELEGRAM,
        episode_id=episode_id,
        gate_id=gate_id,
        decision=decision,
        abort=abort,
        callback_id=cb_id,
        sender_id=sender_id,
    )
