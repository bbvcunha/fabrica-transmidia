"""Notificações e builders de payload HITL (`#03`) para Telegram e WhatsApp."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.domain.enums import GateDecision, HITLChannel


class HITLApprovalRequest(BaseModel):
    """Contexto estruturado enviado a `#03` em pausas de portão (`T-04`, `T-06`, `T-31`, `G-04`)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=2)
    program_id: str = Field(min_length=2)
    macro_stage: str = Field(min_length=2)
    gate_id: str = Field(min_length=2)
    shadow_critic_verdict: GateDecision | None = None
    shadow_critic_rationale: str | None = None
    spent_usd: float = Field(default=0.0, ge=0.0)
    spent_brl: float = Field(default=0.0, ge=0.0)
    budget_cap_usd: float = Field(default=2.50, gt=0.0)
    summary: str = Field(default="Aguardando deliberação HITL #03.")
    local_ui_base_url: str = Field(default="http://127.0.0.1:8000")

    @property
    def review_url(self) -> str:
        """Link direto na FastAPI UI local (`127.0.0.1`) para revisão do portão."""
        base = self.local_ui_base_url.rstrip("/")
        return f"{base}/episodes/{self.episode_id}/gates/{self.gate_id}"


def build_telegram_hitl_payload(
    req: HITLApprovalRequest,
    *,
    chat_id: str = "local_ep_03",
) -> dict[str, Any]:
    """Gera payload oficial `sendMessage` da Telegram Bot API com botões inline HITL."""
    shadow_label = (
        f"{req.shadow_critic_verdict.value}"
        if req.shadow_critic_verdict is not None
        else "N/A"
    )
    rationale_line = (
        f"\nNota Shadow Critic: {req.shadow_critic_rationale}"
        if req.shadow_critic_rationale
        else ""
    )
    text = (
        f"[HITL #03] Episódio: {req.episode_id} ({req.program_id})\n"
        f"Estágio/Portão: {req.macro_stage} / {req.gate_id}\n"
        f"Shadow Critic: {shadow_label}{rationale_line}\n"
        f"Custo Acumulado: US$ {req.spent_usd:.2f} / US$ {req.budget_cap_usd:.2f} "
        f"(R$ {req.spent_brl:.2f})\n"
        f"Resumo: {req.summary}\n"
        f"UI Local: {req.review_url}"
    )
    return {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
        "reply_markup": {
            "inline_keyboard": [
                [
                    {
                        "text": "Aprovar",
                        "callback_data": f"hitl:{req.episode_id}:{req.gate_id}:APPROVE",
                    },
                    {
                        "text": "Revisar",
                        "callback_data": f"hitl:{req.episode_id}:{req.gate_id}:REVISE",
                    },
                    {
                        "text": "Abortar",
                        "callback_data": f"hitl:{req.episode_id}:{req.gate_id}:ABORT",
                    },
                ]
            ]
        },
    }


def build_whatsapp_hitl_payload(
    req: HITLApprovalRequest,
    *,
    recipient_phone: str = "5500000000000",
) -> dict[str, Any]:
    """Gera payload interativo compatível com WhatsApp Cloud API / webhook HITL."""
    shadow_label = (
        req.shadow_critic_verdict.value
        if req.shadow_critic_verdict is not None
        else "N/A"
    )
    body_text = (
        f"HITL #03 | Ep {req.episode_id} | {req.macro_stage} ({req.gate_id})\n"
        f"Shadow Critic: {shadow_label}\n"
        f"FinOps: US$ {req.spent_usd:.2f} (R$ {req.spent_brl:.2f}) / "
        f"Teto US$ {req.budget_cap_usd:.2f}\n"
        f"{req.summary}\n"
        f"Revisão local: {req.review_url}"
    )
    return {
        "messaging_product": "whatsapp",
        "to": recipient_phone,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body_text},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {
                            "id": f"hitl:{req.episode_id}:{req.gate_id}:APPROVE",
                            "title": "Aprovar",
                        },
                    },
                    {
                        "type": "reply",
                        "reply": {
                            "id": f"hitl:{req.episode_id}:{req.gate_id}:REVISE",
                            "title": "Revisar",
                        },
                    },
                    {
                        "type": "reply",
                        "reply": {
                            "id": f"hitl:{req.episode_id}:{req.gate_id}:ABORT",
                            "title": "Abortar",
                        },
                    },
                ]
            },
        },
    }


class NotificationChannel(ABC):
    """Interface de despacho de alertas FinOps e pedidos de aprovação HITL."""

    @abstractmethod
    def send_hitl_request(
        self,
        request: HITLApprovalRequest,
        *,
        channels: list[HITLChannel] | None = None,
    ) -> dict[HITLChannel, dict[str, Any]]:
        """Envia solicitação de aprovação HITL nos canais habilitados e retorna os payloads."""

    @abstractmethod
    def send_alert(
        self,
        *,
        episode_id: str,
        title: str,
        message: str,
        channels: list[HITLChannel] | None = None,
    ) -> None:
        """Envia alerta operacional/FinOps (ex.: 70%, 90% G-04, Circuit Breaker)."""


@dataclass
class RecordedNotification:
    """Evento capturado em memória pelo `InMemoryNotifier` para auditoria em testes."""

    kind: str
    episode_id: str
    gate_id: str | None
    payloads: dict[HITLChannel, dict[str, Any]]
    message: str


@dataclass
class InMemoryNotifier(NotificationChannel):
    """Implementação determinística offline de `NotificationChannel` para testes e dry-run."""

    telegram_chat_id: str = "test_chat_03"
    whatsapp_phone: str = "5511999999999"
    events: list[RecordedNotification] = field(default_factory=list)

    def send_hitl_request(
        self,
        request: HITLApprovalRequest,
        *,
        channels: list[HITLChannel] | None = None,
    ) -> dict[HITLChannel, dict[str, Any]]:
        active_channels = channels or [HITLChannel.TELEGRAM, HITLChannel.WHATSAPP]
        dispatched: dict[HITLChannel, dict[str, Any]] = {}
        for ch in active_channels:
            if ch is HITLChannel.TELEGRAM:
                dispatched[ch] = build_telegram_hitl_payload(
                    request, chat_id=self.telegram_chat_id
                )
            elif ch is HITLChannel.WHATSAPP:
                dispatched[ch] = build_whatsapp_hitl_payload(
                    request, recipient_phone=self.whatsapp_phone
                )
        self.events.append(
            RecordedNotification(
                kind="HITL_REQUEST",
                episode_id=request.episode_id,
                gate_id=request.gate_id,
                payloads=dispatched,
                message=request.summary,
            )
        )
        return dispatched

    def send_alert(
        self,
        *,
        episode_id: str,
        title: str,
        message: str,
        channels: list[HITLChannel] | None = None,
    ) -> None:
        active_channels = channels or [HITLChannel.TELEGRAM, HITLChannel.WHATSAPP]
        payloads: dict[HITLChannel, dict[str, Any]] = {}
        for ch in active_channels:
            if ch is HITLChannel.TELEGRAM:
                payloads[ch] = {
                    "chat_id": self.telegram_chat_id,
                    "text": f"[{title}] Ep {episode_id}: {message}",
                }
            elif ch is HITLChannel.WHATSAPP:
                payloads[ch] = {
                    "messaging_product": "whatsapp",
                    "to": self.whatsapp_phone,
                    "type": "text",
                    "text": {"body": f"[{title}] Ep {episode_id}: {message}"},
                }
        self.events.append(
            RecordedNotification(
                kind="ALERT",
                episode_id=episode_id,
                gate_id=None,
                payloads=payloads,
                message=f"{title}: {message}",
            )
        )
