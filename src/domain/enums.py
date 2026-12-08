"""Enumerações canônicas do domínio `fabrica-transmidia` (v2.0)."""

from __future__ import annotations

from enum import StrEnum


class ExecutionProfile(StrEnum):
    """Perfis de ativação transmídia sobre o mesmo `Canon_Package` (Doc 08 Seção 7)."""

    PROFILE_REEL_VIRAL = "PROFILE_REEL_VIRAL"
    PROFILE_AUDIOBOOK_5D_ASMR = "PROFILE_AUDIOBOOK_5D_ASMR"
    PROFILE_HQ_WEBTOON = "PROFILE_HQ_WEBTOON"
    PROFILE_LONGFORM_CINEMA = "PROFILE_LONGFORM_CINEMA"


class MediaProviderMode(StrEnum):
    """Modos do `MediaProviderAdapter` selecionáveis por episódio em `D-00B` (Doc 09 Seção 3)."""

    FLOW_DROPZONE = "flow_dropzone"
    GEMINI_API = "gemini_api"
    FLOW_MCP_BRIDGE = "flow_mcp_bridge"


class EndingStrategy(StrEnum):
    """Estratégias suportadas de encerramento em `D-53B` (Doc 08 Seção 2.3)."""

    SERIAL_CLIFFHANGER = "SERIAL_CLIFFHANGER"
    SEAMLESS_LOOP = "SEAMLESS_LOOP"


class SourceGenre(StrEnum):
    """Gênero narrativo da obra-fonte `D-00A` (Doc 08 Seção 2.1)."""

    FICTION = "FICTION"
    NON_FICTION = "NON_FICTION"
    CULINARY_STORY = "CULINARY_STORY"
    PRACTICAL = "PRACTICAL"
    PHILOSOPHY = "PHILOSOPHY"
    BIOGRAPHY = "BIOGRAPHY"


class TensionAxis(StrEnum):
    """Eixo de tensão narrativa/cognitiva (MrBeast + Veritasium) em cada beat."""

    MRBEAST_NARRATIVE = "MRBEAST_NARRATIVE"
    VERITASIUM_COGNITIVE = "VERITASIUM_COGNITIVE"
    BOTH = "BOTH"


class BeatComponent(StrEnum):
    """Os 6 componentes estruturais obrigatórios do motor de retenção `D-53B`."""

    HOOK = "HOOK"
    PROMESSA = "PROMESSA"
    PROGRESSAO = "PROGRESSAO"
    REHOOK = "REHOOK"
    PAYOFF = "PAYOFF"
    CONTINUIDADE = "CONTINUIDADE"


class PacingMode(StrEnum):
    """Cadência visual permitida em cada beat de `D-53B`."""

    HIGH_ENERGY = "HIGH_ENERGY"
    CONTROLLED = "CONTROLLED"
    BREATHING_ROOM = "BREATHING_ROOM"


class ShotRecoveryAction(StrEnum):
    """Escada determinística de recuperação de QA em `M5` (Doc 09 Seção 4)."""

    APPROVE = "APPROVE"
    TRIM_TAIL = "TRIM_TAIL"
    CONVERSATIONAL_EDIT = "CONVERSATIONAL_EDIT"
    REGENERATE = "REGENERATE"
    FALLBACK_25D = "FALLBACK_25D"


class JobStatus(StrEnum):
    """Estados do ciclo de vida de jobs e chamadas externas (inclui `UNKNOWN` para timeout)."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_HITL = "WAITING_HITL"
    WAITING_DROPZONE = "WAITING_DROPZONE"
    UNKNOWN = "UNKNOWN"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED_FINOPS = "BLOCKED_FINOPS"
    KILLED = "KILLED"
    PARKED = "PARKED"


class GateDecision(StrEnum):
    """Decisões permitidas nos portões formais `G-01` (Doc 06)."""

    APROVADO = "APROVADO"
    APROVADO_COM_CORTES = "APROVADO_COM_CORTES"
    REVISAO_DIRECIONADA = "REVISAO_DIRECIONADA"
    REJEITADO = "REJEITADO"


class ReviewSeverity(StrEnum):
    """Severidade de apontamentos em listas de revisão `G-02`."""

    CRITICA = "CRITICA"
    MEDIA = "MEDIA"
    POLISH = "POLISH"


class ReviewStatus(StrEnum):
    """Estado de resolução de um apontamento em `G-02`."""

    ABERTA = "ABERTA"
    RESOLVIDA = "RESOLVIDA"


class ExceptionPriority(StrEnum):
    """Prioridade de tíquetes de exceção e re-baseline `G-04`."""

    P0 = "P0"
    P1 = "P1"
    P2 = "P2"


class LegalAccessStatus(StrEnum):
    """Status de vigência de licenças e credenciais em `G-05`."""

    ATIVO = "ATIVO"
    REVOGADO = "REVOGADO"


class AutonomyStage(StrEnum):
    """Estágios da máquina de estados de graduação `HITL -> Autônomo` (Doc 08 Seção 5.1)."""

    STAGE_1_CALIBRATION_HITL = "STAGE_1_CALIBRATION_HITL"
    STAGE_2_SEMI_AUTO = "STAGE_2_SEMI_AUTO"
    STAGE_3_FULL_AUTO = "STAGE_3_FULL_AUTO"


class HITLChannel(StrEnum):
    """Canais oficiais de notificação e aprovação rápida para `#03`."""

    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"


class CoQCategory(StrEnum):
    """Categorias de Custo da Qualidade (Cost of Quality — FinOps Doc 09 Seção 5.1)."""

    FIRST_PASS = "FIRST_PASS"
    REWORK = "REWORK"
    APPRAISAL_QA = "APPRAISAL_QA"


class RiskType(StrEnum):
    """Classificação de entradas no `Risk_Register` (`G-06` — PMBOK 8)."""

    THREAT = "THREAT"
    OPPORTUNITY = "OPPORTUNITY"


class RiskStatus(StrEnum):
    """Estado de monitoramento de uma entrada no `Risk_Register` (`G-06`)."""

    OPEN = "OPEN"
    MITIGATING = "MITIGATING"
    TRIGGERED = "TRIGGERED"
    CLOSED = "CLOSED"
