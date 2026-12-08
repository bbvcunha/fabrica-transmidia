"""Schema `D-53B` (`RetentionBlueprint`) com as 7 regras duras zero-LLM (Doc 08 Seção 2.4)."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.enums import (
    BeatComponent,
    EndingStrategy,
    ExecutionProfile,
    PacingMode,
    SourceGenre,
    TensionAxis,
)
from src.domain.governance import ConfigFingerprint

_FORBIDDEN_HOOK_OPENERS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(ola|oi)(\b|[\s,!?.:-])"),
    re.compile(r"^fala\s+(pessoal|galera|gente)\b"),
    re.compile(r"^e\s+ai\b"),
    re.compile(r"^bom\s+dia\b"),
    re.compile(r"^boa\s+(tarde|noite)\b"),
    re.compile(r"^seja[m]?\s+bem[\s-]vind[oa]s?\b"),
    re.compile(r"^bem[\s-]vind[oa]s?\b"),
    re.compile(r"^hoje\s+(eu\s+)?(vou|vamos)\s+(falar|mostrar|te\s+mostrar|ensinar|contar)\b"),
    re.compile(r"^(nesse|neste)\s+video\b"),
    re.compile(r"^no\s+video\s+de\s+hoje\b"),
)

_WORD_TOKEN_RE = re.compile(r"\b[\wÀ-ÖØ-öø-ÿ]+(?:[-'][\wÀ-ÖØ-öø-ÿ]+)*\b", re.UNICODE)

HARD_MIN_WPS = 2.0
HARD_MAX_WPS = 3.0
OPTIMAL_MIN_WPS = 2.4
OPTIMAL_MAX_WPS = 2.8


def _normalize_ascii_lower(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_accents)


def count_ptbr_words(text: str) -> int:
    """Conta palavras em texto PT-BR de forma determinística."""
    return len(_WORD_TOKEN_RE.findall(text))


def required_rehooks_for_duration(duration_sec: int) -> int:
    """Retorna mínimo de blocos `REHOOK` exigidos pela duração alvo (Doc 08 Seção 2.4)."""
    if duration_sec <= 40:
        return 1
    if duration_sec <= 75:
        return 2
    return 3


class RetentionBeat(BaseModel):
    """Beat estrutural individual dentro de `D-53B`."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=2)
    component: BeatComponent
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    tension_axis: TensionAxis = TensionAxis.BOTH
    visual_disruptor: str = Field(min_length=3)
    spoken_line: str = Field(min_length=1)
    pacing_mode: PacingMode = PacingMode.HIGH_ENERGY
    open_loop_opened: str | None = None
    open_loop_closed: str | None = None
    mapped_shot_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_beat_bounds(self) -> RetentionBeat:
        if self.end_sec <= self.start_sec:
            raise ValueError(
                f"Beat {self.beat_id}: end_sec ({self.end_sec}) deve ser maior que "
                f"start_sec ({self.start_sec})."
            )
        if not self.spoken_line.strip():
            raise ValueError(f"Beat {self.beat_id}: spoken_line não pode ser vazia.")
        if any(not shot_id.strip() for shot_id in self.mapped_shot_ids):
            raise ValueError(f"Beat {self.beat_id}: mapped_shot_ids não pode conter vazios.")
        return self


class RTMTraceabilityItem(BaseModel):
    """Rastreabilidade RTM ligando beat, plano (`shot_id`), cânone (`D-09`) e portão QC."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=2)
    shot_id: str = Field(min_length=2)
    canon_refs: list[str] = Field(min_length=1)
    qc_gate: str = Field(min_length=3)


class RetentionBlueprint(BaseModel):
    """`D-53B` — Blueprint de Retenção (MrBeast + Veritasium) com 7 regras duras zero-LLM."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: Literal["D-53B"] = "D-53B"
    target_profile: ExecutionProfile = ExecutionProfile.PROFILE_REEL_VIRAL
    duration_target_sec: int = Field(ge=15, le=120)
    hybrid_mode: Literal["HYBRID_BEAST_VERITASIUM"] = "HYBRID_BEAST_VERITASIUM"
    source_genre: SourceGenre
    core_misconception_or_conflict: str = Field(min_length=5)
    canon_refs: list[str] = Field(min_length=1)
    ending_strategy: EndingStrategy = EndingStrategy.SERIAL_CLIFFHANGER
    micro_promise_closed_in_payoff: str | None = None
    macro_cliffhanger_opened: str | None = None
    out_of_scope_constraints: list[str] = Field(min_length=1)
    beats: list[RetentionBeat] = Field(min_length=2)
    rtm_traceability: list[RTMTraceabilityItem] = Field(min_length=1)
    strict_word_rate: bool = False
    config_fingerprint: ConfigFingerprint | None = None

    @property
    def total_word_count(self) -> int:
        """Total de palavras faladas somando todos os beats."""
        return sum(count_ptbr_words(beat.spoken_line) for beat in self.beats)

    @property
    def words_per_second(self) -> float:
        """Densidade média de palavras por segundo em relação a `duration_target_sec`."""
        return self.total_word_count / float(self.duration_target_sec)

    @property
    def is_within_optimal_word_rate(self) -> bool:
        """Indica se a cadência vocal está dentro da janela ótima PT-BR (`2.4`–`2.8` pal/s)."""
        wps = self.words_per_second
        return OPTIMAL_MIN_WPS <= wps <= OPTIMAL_MAX_WPS

    @property
    def word_rate_warnings(self) -> list[str]:
        """Emite aviso quando o texto está na faixa aceita (`2.0–3.0`), mas fora de `2.4–2.8`."""
        wps = self.words_per_second
        if not self.is_within_optimal_word_rate:
            return [
                f"Cadência vocal ({wps:.2f} pal/s) fora da faixa ótima PT-BR "
                f"({OPTIMAL_MIN_WPS:.1f}–{OPTIMAL_MAX_WPS:.1f} pal/s)."
            ]
        return []

    @model_validator(mode="after")
    def _enforce_seven_hard_rules(self) -> RetentionBlueprint:
        errors: list[str] = []

        # Integridade temporal básica e IDs únicos
        beat_ids = [b.beat_id for b in self.beats]
        if len(beat_ids) != len(set(beat_ids)):
            errors.append("beats não pode conter beat_id duplicados.")
        for prev, curr in zip(self.beats, self.beats[1:], strict=False):
            if curr.start_sec < prev.end_sec - 1e-6:
                errors.append(
                    f"Sobreposição temporal entre {prev.beat_id} (fim {prev.end_sec}s) "
                    f"e {curr.beat_id} (início {curr.start_sec}s)."
                )

        # Regra 1: Primeiro beat (HOOK) inicia em 0.0s e termina <= 3.0s
        first_beat = self.beats[0]
        if first_beat.component is not BeatComponent.HOOK:
            errors.append(
                f"Regra 1: primeiro beat ({first_beat.beat_id}) deve ter component=HOOK."
            )
        if first_beat.start_sec != 0.0:
            errors.append(
                f"Regra 1: primeiro beat ({first_beat.beat_id}) deve iniciar em 0.0s "
                f"(recebido {first_beat.start_sec}s)."
            )
        if first_beat.end_sec > 3.0:
            errors.append(
                f"Regra 1: primeiro beat ({first_beat.beat_id}) deve terminar em <= 3.0s "
                f"(recebido {first_beat.end_sec}s)."
            )

        # Regra 2: Proibido iniciar HOOK com saudações ou preâmbulos
        normalized_hook = _normalize_ascii_lower(first_beat.spoken_line)
        for pattern in _FORBIDDEN_HOOK_OPENERS:
            if pattern.search(normalized_hook):
                errors.append(
                    "Regra 2: HOOK não pode iniciar com saudação ou preâmbulo "
                    f"({first_beat.spoken_line!r})."
                )
                break

        # Regra 3: Mínimo de REHOOK por janela de duração
        min_rehooks = required_rehooks_for_duration(self.duration_target_sec)
        actual_rehooks = sum(1 for b in self.beats if b.component is BeatComponent.REHOOK)
        if actual_rehooks < min_rehooks:
            errors.append(
                f"Regra 3: duração {self.duration_target_sec}s exige no mínimo "
                f"{min_rehooks} REHOOK(s) (encontrado(s): {actual_rehooks})."
            )

        # Regra 4: Todo open_loop_opened fecha antes do fim (exceto <=1 serial em CONTINUIDADE)
        open_loops: dict[str, BeatComponent] = {}
        for beat in self.beats:
            if beat.open_loop_opened is not None:
                loop_id = beat.open_loop_opened.strip()
                if not loop_id:
                    errors.append(f"Regra 4: open_loop_opened vazio em {beat.beat_id}.")
                elif loop_id in open_loops:
                    errors.append(f"Regra 4: open_loop {loop_id!r} aberto novamente sem fechar.")
                else:
                    open_loops[loop_id] = beat.component
            if beat.open_loop_closed is not None:
                closed_id = beat.open_loop_closed.strip()
                if closed_id not in open_loops:
                    errors.append(
                        f"Regra 4: beat {beat.beat_id} fecha loop não aberto ({closed_id!r})."
                    )
                else:
                    del open_loops[closed_id]

        non_continuity_unclosed = [
            loop_id
            for loop_id, comp in open_loops.items()
            if comp is not BeatComponent.CONTINUIDADE
        ]
        continuity_unclosed = [
            loop_id
            for loop_id, comp in open_loops.items()
            if comp is BeatComponent.CONTINUIDADE
        ]
        if non_continuity_unclosed:
            errors.append(
                "Regra 4: loops abertos fora de CONTINUIDADE sem fechamento: "
                f"{sorted(non_continuity_unclosed)}."
            )
        if len(continuity_unclosed) > 1:
            errors.append(
                "Regra 4: permitido no máximo 1 loop serial aberto em CONTINUIDADE "
                f"(encontrados: {sorted(continuity_unclosed)})."
            )

        # Regra 5: SERIAL_CLIFFHANGER exige Fechamento Duplo
        if self.ending_strategy is EndingStrategy.SERIAL_CLIFFHANGER:
            if (
                self.micro_promise_closed_in_payoff is None
                or not self.micro_promise_closed_in_payoff.strip()
            ):
                errors.append(
                    "Regra 5: SERIAL_CLIFFHANGER exige micro_promise_closed_in_payoff preenchido."
                )
            if (
                self.macro_cliffhanger_opened is None
                or not self.macro_cliffhanger_opened.strip()
            ):
                errors.append(
                    "Regra 5: SERIAL_CLIFFHANGER exige macro_cliffhanger_opened preenchido."
                )
            components_present = {b.component for b in self.beats}
            if BeatComponent.PAYOFF not in components_present:
                errors.append("Regra 5: SERIAL_CLIFFHANGER exige ao menos um beat PAYOFF.")
            if BeatComponent.CONTINUIDADE not in components_present:
                errors.append(
                    "Regra 5: SERIAL_CLIFFHANGER exige ao menos um beat CONTINUIDADE."
                )

        # Regra 6: Contagem de palavras PT-BR aderente à duração
        wps = self.words_per_second
        min_wps = OPTIMAL_MIN_WPS if self.strict_word_rate else HARD_MIN_WPS
        max_wps = OPTIMAL_MAX_WPS if self.strict_word_rate else HARD_MAX_WPS
        if not (min_wps <= wps <= max_wps):
            errors.append(
                f"Regra 6: densidade de palavras PT-BR ({wps:.2f} pal/s; "
                f"{self.total_word_count} palavras em {self.duration_target_sec}s) "
                f"fora da faixa permitida [{min_wps:.1f}, {max_wps:.1f}] pal/s."
            )

        # Regra 7: out_of_scope_constraints não vazio e rtm_traceability cobrindo todos os beats
        if any(not constraint.strip() for constraint in self.out_of_scope_constraints):
            errors.append("Regra 7: out_of_scope_constraints não pode conter strings vazias.")

        beats_by_id = {b.beat_id: b for b in self.beats}
        covered_beats: set[str] = set()
        for item in self.rtm_traceability:
            if item.beat_id not in beats_by_id:
                errors.append(
                    f"Regra 7: rtm_traceability referencia beat_id inexistente ({item.beat_id!r})."
                )
                continue
            beat = beats_by_id[item.beat_id]
            if item.shot_id not in beat.mapped_shot_ids:
                errors.append(
                    f"Regra 7: rtm_traceability referencia shot_id {item.shot_id!r} "
                    f"não mapeado no beat {item.beat_id!r}."
                )
            covered_beats.add(item.beat_id)

        uncovered_beats = set(beats_by_id.keys()) - covered_beats
        if uncovered_beats:
            errors.append(
                "Regra 7: rtm_traceability não cobre todos os beats: "
                f"{sorted(uncovered_beats)}."
            )

        if errors:
            raise ValueError(" | ".join(errors))
        return self
