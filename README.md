# fabrica-transmidia

Software autônomo orientado a cânone para produção de vídeos curtos verticais (**Reels 9:16, 30–120s**) e expansão transmídia (**Audiobook 5D/ASMR**, **HQ/Webtoon**, **Long-form**) a partir de um livro ou história (`D-00A`).

## Hierarquia Canônica de Especificação

Em caso de conflito entre documentos, prevalece estritamente a ordem definida em [`AGENTS.md`](AGENTS.md):

1. `Docs/# 09 — Arquitetura Agêntica Híbrida, Governança PMBOK® 8 e Tradução de Stack (Camada de Implementação) 2.0.md` — precedência absoluta para stack, arquitetura de software, FinOps, QA e provedores.
2. `Docs/# 08 - Engenharia retencao transmidia 2.0.md` — precedência para retenção (MrBeast + Veritasium), `D-53B`, ativos canônicos (`DUPLA_Height_Sheet`, `Set_Plates`, `Prop_Kit`/`Hero_Dish`, `Hands_Sheet`), `D-48B`, graduação HITL e perfis transmídia.
3. `Docs/# 01` a `# 07` — Domínio Conceitual de Referência (Camada 0).

## Arquitetura em 4 Camadas (MVP v2.0)

- **Camada 1 — Kernel Determinístico (zero LLM):** `Core_DAG_Orchestrator` (LangGraph + SQLite WAL + `networkx`), `Core_Pipeline_FinOps_Engine` (Pre-Flight Cost Gate, CoQ, EVM, `G-04`/`G-06`, `config_fingerprint`) e `Core_Editorial_Mastering_Engine` (`FFmpeg`, `OpenTimelineIO`, `WhisperX`, `Remotion`/`libass`).
- **Camada 2 — 7 Agentes Cognitivos:** SDKs nativos (`google-genai` + `langchain-google-genai`, com `langchain-anthropic` opcional para desempate de QA `M5` e testes de roteiro) roteados por papel via `src/agents/llm_factory.py`.
- **Camada 3 — 4 Leaf Nodes de Execução Pura:** Motion (`#36`), Voz PT-BR (`#40`), Foley (`#42`) e Crowds (`#26`, `BYPASS` no MVP).
- **Camada 4 — Governança Humana (`#03`):** FastAPI UI local (`127.0.0.1`, `M-05`) + aprovações via Telegram/WhatsApp nos portões calibráveis (`T-04`, `T-06`, `T-31`).

## Estrutura do Repositório

```text
fabrica-transmidia/
├── AGENTS.md                       # Constituição executável de engenharia
├── STATUS.md                       # Histórico incremental de Sprints e validações
├── Docs/                           # Documentação canônica (Camada 0, 0.5 e Implementação v2.0)
├── pyproject.toml                  # Python >=3.11,<3.13 | uv, FastAPI, LangGraph, Pydantic v2, pytest
├── .env.example                    # Variáveis de ambiente (LLM, MediaProviderAdapter, FinOps, HITL, IG)
├── scripts/
│   ├── run_pilot_episode.py        # CLI piloto E2E (start / resume inbox_flow -> MP4 1080x1920 + D-48B)
│   └── week1_probe.py              # Sonda empírica dos 6 testes da Semana 1 (--dry-run e --live)
├── src/
│   ├── domain/                     # Schemas Pydantic v2 (D-09, D-53B, D-48B, G-01..G-06, ConfigFingerprint)
│   ├── orchestrator/               # LangGraph 8 Macro-Estágios (M1-M8) + SQLite WAL + Idempotência UNKNOWN
│   ├── finops/                     # Pre-Flight Cost Gate + Reservas + CoQ + EVM + IP Clearance
│   ├── agents/                     # Agentes Cognitivos + llm_factory.py + runtime estruturado FinOps
│   ├── providers/                  # MediaProviderAdapter (flow_dropzone, gemini_api, flow_mcp_bridge)
│   ├── engines/                    # TTS PT-BR, WhisperX align, Legendas D-43B, FFmpeg, DINOv2 e IG Resumable
│   ├── validators/                 # Sanity Checkers G-03 zero-LLM (D-53B, Safe Zones 9:16, Loudness/Tail)
│   ├── notifications/              # Dispatchers httpx + parsers de webhook HITL (Telegram e WhatsApp)
│   └── api/                        # FastAPI local (127.0.0.1) + UI Web HITL (M-05) com player <video> e Range
└── tests/                          # Suite pytest 100% offline
```

## Setup Local (`uv`)

Pré-requisitos: Python `>=3.11,<3.13`, `FFmpeg`/`FFprobe` no `PATH` e [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Instalar dependências base + grupo dev (pytest, ruff, mypy)
uv sync

# 2. (Opcional) Habilitar suporte Anthropic para desempate de QA (M5) / testes de roteiro
uv sync --extra anthropic

# 3. (Opcional) Habilitar bibliotecas locais de mídia, áudio e visão (OpenCV, OTIO, WhisperX, DINOv2)
uv sync --extra media
uv sync --extra audio
uv sync --extra vision

# 4. Configurar variáveis locais (nunca comitar .env)
cp .env.example .env

# 5. Validar suite completa offline (pytest, ruff e mypy)
uv run pytest -v
uv run ruff check src tests scripts
uv run mypy src tests scripts
```

## Executando a API Local & UI Web HITL (`M-05` — Estritamente `127.0.0.1`)

Por segurança (`AGENTS.md` e `Docs/09` `M-15`), o servidor FastAPI recusa bind em `0.0.0.0` e opera isolado em loopback (`127.0.0.1`):

```bash
# Subir servidor FastAPI + UI HITL M-05 em http://127.0.0.1:8000
uv run uvicorn src.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Principais rotas locais:
- `GET http://127.0.0.1:8000/health` — status SQLite WAL e slots `WIP <= 2`.
- `POST http://127.0.0.1:8000/episodes` — abre episódio `M1→M8` selecionando `media_provider` (`flow_dropzone`, `gemini_api` ou `flow_mcp_bridge`) e `ending_strategy`.
- `GET http://127.0.0.1:8000/ui/episodes/{episode_id}` — interface web `M-05` com player `<video>` (`Range` HTTP 206), tabela de beats `D-53B`, veredicto *Shadow Critic*, card FinOps (`USD`/`BRL`/`CPI`), notas por timecode (`G-02`) e botões **Aprovar / Revisar / Abortar**.
- `POST http://127.0.0.1:8000/episodes/{episode_id}/dropzone/ingest` — retoma episódio `flow_dropzone` após depósito em `jobs/<episode_id>/inbox_flow/`.
- `POST http://127.0.0.1:8000/webhooks/telegram` e `/webhooks/whatsapp` — webhooks autenticados por secret/HMAC.

## Histórico de Sprints Concluídas (MVP Operacional v2.0)

- **Sprint 1:** Scaffold do repositório, `pyproject.toml`, `.env.example` e `src/agents/llm_factory.py`.
- **Sprint 2:** Schemas Pydantic v2 (`D-09`, `D-53B`, `D-48B`, `G-01`–`G-06`, `AutonomyPolicy`) e validadores `G-03` zero-LLM.
- **Sprint 3:** `Core_DAG_Orchestrator` (`M1`–`M8`, SQLite WAL `WIP <= 2`, idempotência `UNKNOWN`), `FinOpsEngine` e `FlowDropzoneAdapter`.
- **Sprint 4A / 4B:** Modularização dos nós `M1`–`M8`, 4 Agentes Cognitivos reais, CLI `run_pilot_episode.py` e sonda `week1_probe.py`.
- **Sprint 5:** Motores determinísticos locais (TTS PT-BR, alinhamento forçado `D-23`, legendas `D-43B`, `FFmpeg` master `-14 LUFS`, pré-filtro perceptual `DINOv2`/local) + `AgentAudioDirector` e `AgentCompColorDirector`.
- **Sprint 6:** `GeminiApiAdapter` (`Nano Banana 2.1` + `Omni 1.2 Flash`), `FlowMcpBridgeAdapter` (conta secundária + Circuit Breaker `R-02`), dispatchers/webhooks reais Telegram & WhatsApp, `InstagramResumablePublisher` (4 passos + `T-32B`/`D-67`) e servidor `FastAPI` + UI Web HITL (`M-05`).
