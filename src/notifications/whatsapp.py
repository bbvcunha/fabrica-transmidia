"""Dispatcher real `WhatsAppNotifier` (`httpx`) e parser autenticado `parse_whatsapp_webhook`."""

from __future__ import annotations

import hashlib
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
    build_whatsapp_hitl_payload,
    parse_hitl_button_token,
)


class WhatsAppNotifier(NotificationChannel):
    """Envia mensagens interativas HITL e alertas via WhatsApp Cloud API (`httpx`)."""

    def __init__(
        self,
        *,
        api_url: str,
        api_token: str,
        recipient_phone: str,
        timeout_sec: float = 15.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        cleaned_url = api_url.strip()
        cleaned_token = api_token.strip()
        cleaned_phone = recipient_phone.strip()
        if not cleaned_url or not cleaned_token or not cleaned_phone:
            raise ValueError(
                "WhatsAppNotifier exige api_url, api_token e recipient_phone não-vazios."
            )
        self.api_url = cleaned_url
        self.api_token = cleaned_token
        self.recipient_phone = cleaned_phone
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

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    def send_hitl_request(
        self,
        request: HITLApprovalRequest,
        *,
        channels: list[HITLChannel] | None = None,
    ) -> dict[HITLChannel, dict[str, Any]]:
        if channels is not None and HITLChannel.WHATSAPP not in channels:
            return {}
        payload = build_whatsapp_hitl_payload(request, recipient_phone=self.recipient_phone)
        resp = self._http().post(self.api_url, json=payload, headers=self._auth_headers())
        resp.raise_for_status()
        return {HITLChannel.WHATSAPP: payload}

    def send_alert(
        self,
        *,
        episode_id: str,
        title: str,
        message: str,
        channels: list[HITLChannel] | None = None,
    ) -> None:
        if channels is not None and HITLChannel.WHATSAPP not in channels:
            return
        payload = {
            "messaging_product": "whatsapp",
            "to": self.recipient_phone,
            "type": "text",
            "text": {"body": f"[{title}] Ep {episode_id}: {message}"},
        }
        resp = self._http().post(self.api_url, json=payload, headers=self._auth_headers())
        resp.raise_for_status()


def _header_ci(headers: Mapping[str, str], target_lower: str) -> str | None:
    for key, val in headers.items():
        if key.lower() == target_lower:
            return val
    return None


def _verify_whatsapp_auth(
    *,
    headers: Mapping[str, str],
    expected_secret_token: str,
    raw_body: bytes | None,
) -> None:
    secret = expected_secret_token.strip()
    if not secret:
        raise WebhookAuthError("WHATSAPP_WEBHOOK_SECRET não configurado no servidor.")

    hub_sig = _header_ci(headers, "x-hub-signature-256")
    if hub_sig is not None:
        if raw_body is None:
            raise WebhookAuthError(
                "raw_body é obrigatório para validar assinatura X-Hub-Signature-256."
            )
        expected_sig = "sha256=" + hmac.new(
            secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(hub_sig.strip(), expected_sig):
            raise WebhookAuthError("Assinatura X-Hub-Signature-256 inválida no webhook WhatsApp.")
        return

    direct_token = _header_ci(headers, "x-whatsapp-webhook-token")
    if direct_token is None:
        auth_hdr = _header_ci(headers, "authorization")
        if auth_hdr and auth_hdr.lower().startswith("bearer "):
            direct_token = auth_hdr[7:].strip()

    if not direct_token or not hmac.compare_digest(direct_token.strip(), secret):
        raise WebhookAuthError(
            "Header X-Hub-Signature-256 ou X-WhatsApp-Webhook-Token ausente/inválido."
        )


def parse_whatsapp_webhook(
    payload: Mapping[str, Any],
    *,
    headers: Mapping[str, str],
    expected_secret_token: str,
    raw_body: bytes | None = None,
) -> ParsedHITLCallback:
    """Valida assinatura/token do webhook WhatsApp Cloud API e extrai decisão de botão HITL."""
    _verify_whatsapp_auth(
        headers=headers,
        expected_secret_token=expected_secret_token,
        raw_body=raw_body,
    )

    entries = payload.get("entry")
    if not isinstance(entries, list) or not entries:
        raise WebhookPayloadError("Payload WhatsApp sem lista 'entry'.")

    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        changes = entry.get("changes")
        if not isinstance(changes, list):
            continue
        for change in changes:
            if not isinstance(change, Mapping):
                continue
            value = change.get("value")
            if not isinstance(value, Mapping):
                continue
            messages = value.get("messages")
            if not isinstance(messages, list):
                continue
            for msg in messages:
                if not isinstance(msg, Mapping):
                    continue
                sender_id = str(msg["from"]) if msg.get("from") is not None else None
                msg_id = str(msg["id"]) if msg.get("id") is not None else None
                button_token: str | None = None

                interactive = msg.get("interactive")
                if isinstance(interactive, Mapping):
                    btn_reply = interactive.get("button_reply")
                    if isinstance(btn_reply, Mapping) and isinstance(btn_reply.get("id"), str):
                        button_token = btn_reply["id"]

                if button_token is None and isinstance(msg.get("button"), Mapping):
                    raw_btn = msg["button"].get("payload")
                    if isinstance(raw_btn, str):
                        button_token = raw_btn

                if button_token:
                    episode_id, gate_id, decision, abort = parse_hitl_button_token(button_token)
                    return ParsedHITLCallback(
                        channel=HITLChannel.WHATSAPP,
                        episode_id=episode_id,
                        gate_id=gate_id,
                        decision=decision,
                        abort=abort,
                        callback_id=msg_id,
                        sender_id=sender_id,
                    )

    raise WebhookPayloadError("Nenhuma resposta de botão HITL encontrada no webhook WhatsApp.")
