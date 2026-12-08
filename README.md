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
- **Camada 4 — Governança Humana (`#03`):** FastAPI UI local (`127.0.0.1`) + aprovações via Telegram/WhatsApp nos portões calibráveis (`T-04`, `T-06`, `T-31`).

## Estrutura do Repositório

```text
fabrica-transmidia/
├── AGENTS.md                       # Constituição executável de engenharia
├── Docs/                           # Documentação canônica (Camada 0, 0.5 e Implementação v2.0)
├── pyproject.toml                  # Python >=3.11,<3.13 | uv, FastAPI, LangGraph, Pydantic v2, pytest
├── .env.example                    # Variáveis de ambiente (LLM, MediaProviderAdapter, FinOps, HITL, IG)
├── src/
│   ├── domain/                     # Schemas Pydantic v2 (D-09, D-53B, D-48B, G-01..G-06, ConfigFingerprint)
│   ├── orchestrator/               # LangGraph 8 Macro-Estágios + SQLite WAL + Idempotência UNKNOWN + Circuit Breaker
│   ├── finops/                     # Pre-Flight Cost Gate + Reservas + CoQ + EVM + IP Clearance
│   ├── agents/                     # 7 Agentes Cognitivos + llm_factory.py (factory tipada por papel)
│   ├── providers/                  # MediaProviderAdapter (flow_dropzone, gemini_api, flow_mcp_bridge)
│   ├── engines/                    # Execução local (FFmpeg, WhisperX, Remotion/libass, DINOv2/CLIP)
│   ├── validators/                 # Sanity Checkers G-03 zero-LLM (D-53B, Safe Zones 9:16, Loudness/Tail)
│   ├── notifications/              # Alertas e payloads HITL via Telegram/WhatsApp
│   └── api/                        # FastAPI + UI local de revisão HITL e publicação IG Resumable
└── tests/                          # Suite pytest
```

## Setup Local (`uv`)

Pré-requisitos: Python `>=3.11,<3.13` e [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Instalar dependências base + grupo dev (pytest, ruff, mypy)
uv sync

# 2. (Opcional) Habilitar suporte Anthropic para desempate de QA (M5) / testes de roteiro
uv sync --extra anthropic

# 3. (Opcional) Habilitar bibliotecas locais de mídia (OpenCV, OpenTimelineIO)
uv sync --extra media

# 4. Configurar variáveis locais (nunca comitar .env)
cp .env.example .env

# 5. Validar ambiente com pytest
uv run pytest
```

## Plano de Construção Incremental

- **Sprint 1 (Atual):** Scaffold do repositório (`pyproject.toml`, `.env.example`, `.gitignore`, `README.md`, estrutura de pacotes `src/` e `tests/`, `src/agents/llm_factory.py` + testes `pytest`).
- **Sprint 2:** Schemas Pydantic v2 (`src/domain/`: `D-09`, `D-53B`, `D-48B`, `G-01`–`G-06`, `ConfigFingerprint`, `AutonomyPolicy`) + validadores determinísticos zero-LLM `G-03` + `tests/test_domain.py`.
- **Sprint 3:** `Core_DAG_Orchestrator` (LangGraph 8 Macro-Estágios + SQLite WAL + idempotência `UNKNOWN` + Circuit Breaker) + `Pre-Flight Cost Gate` + payload HITL Telegram/WhatsApp + dry-run E2E em `pytest`.
