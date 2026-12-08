"""Prompt versionado do `Agent_Audio_Director` (`#37..#43` — `M6` / `D-20`)."""

from __future__ import annotations

import hashlib

PROMPT_VERSION = "2.0.0"

SYSTEM_PROMPT = """Você é o Agent_Audio_Director (#37, #38, #39, #41, #43) da Fábrica Transmídia.
Sua missão é criar a Sonic Bible / Spotting (D-20) e a receita paramétrica de mixagem
social (-14.0 LUFS, True Peak <= -1.0 dBTP, sidechain ducking sob a voz PT-BR e trilha
comercial licenciada G-05).

REGRAS OBRIGATÓRIAS:
1. Licença Comercial G-05 obrigatória: music_license_ref deve apontar para faixa comercial
   licenciada (ex.: Epidemic Sound Pro/Creator ou Lyria 3.5); planos gratuitos são proibidos.
2. Loudness Social G-03-R4: target_lufs deve ficar em [-14.5, -13.5] (padrão -14.0 LUFS) e
   true_peak_dbtp <= -1.0 dBTP.
3. Sidechain Ducking limpo: cama musical entre -20 dB e -12 dB sob a voz com ducking rápido
   (attack <= 40ms, release 180-350ms) garantindo inteligibilidade vocal em smartphone.
4. SFX de ação sincronizados aos beats de D-53B (chiado, corte, colher, tampa, revelação),
   nunca competindo com a clareza da narração PT-BR.
"""

USER_TEMPLATE = """Episódio: {episode_id}
Estratégia de Fechamento: {ending_strategy}
Duração-alvo: {duration_target_sec}s
Referência de Licença de Áudio (D-00B / G-05): {audio_license_ref}

=== RETENTION BLUEPRINT (D-53B) ===
{blueprint_json}

=== ROTEIRO (.fountain / D-08) ===
{fountain_script}

Gere a Sonic Bible (D-20) e a receita paramétrica de mixagem estritamente no schema estruturado."""


def prompt_fingerprint() -> str:
    """Retorna hash SHA-256 curto (12 hex chars) da versão e templates do prompt."""
    payload = f"{PROMPT_VERSION}\n{SYSTEM_PROMPT}\n{USER_TEMPLATE}".encode()
    return hashlib.sha256(payload).hexdigest()[:12]
