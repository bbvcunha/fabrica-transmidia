# STATUS — `fabrica-transmidia`

Registro incremental de progresso por Sprint.

## Sprint 1 — Scaffold, Stack LLM Nativa & Testes Base
- **Status:** Concluída, aprovada e comitada (`96684cd`)
- **Entregáveis:**
  - `pyproject.toml` (Python `>=3.11,<3.13`, `uv`, `FastAPI`, `LangGraph`, `Pydantic v2`, `google-genai`, `langchain-google-genai`, extra `[anthropic]`, sem `litellm` nem ferramentas proibidas)
  - `.env.example` (backends `gemini_api`/`vertex_ai`, tetos FinOps duais `US$ 2.50`/`US$ 14.00`, alertas `70%`/`90%`, provedores, HITL, IG Resumable Upload) e `.gitignore`
  - `README.md`, `AGENTS.md` (caminhos `Docs/` alinhados aos nomes reais) e estrutura de pacotes `src/` + `tests/`
  - `src/agents/llm_factory.py` (factory tipada por `AgentRole` com suporte `api_key`, `vertexai=True` e desempate opcional Anthropic)
- **Validação:** `pytest` (23 passed), `ruff check` (0 erros), `mypy` (0 erros)

## Sprint 2 — Domínio Executável (`src/domain/`) & Validadores `G-03` (`src/validators/`)
- **Status:** Concluída e aprovada
- **Entregáveis:**
  - `src/domain/enums.py`: `ExecutionProfile`, `MediaProviderMode`, `EndingStrategy`, `BeatComponent`, `PacingMode`, `ShotRecoveryAction`, `JobStatus` (com `UNKNOWN`), `GateDecision`, `AutonomyStage`, `CoQCategory`, `RiskType` e enums auxiliares
  - `src/domain/governance.py`: `G-01` (`GateDecisionRecord`), `G-02` (`ReviewRevisionList`), `G-03` (`TechnicalControlLog`), `G-04` (`ExceptionTicket`), `G-05` (`LegalAccessRecord`), `G-06` (`RiskRegister`/`RiskEntry`), `D-01B` (`AssumptionLog`), `ConfigFingerprint` e `AutonomyPolicy` (Estágios 1→2→3, Shadow Critic, canais Telegram/WhatsApp e Circuit Breaker)
  - `src/domain/canon.py`: `D-09` (`CanonStateLedger`, `EpisodeChainEntry`) e ativos canônicos obrigatórios (`DUPLAHeightSheet`, `SetPlate`, `PropKit`, `HeroDish`, `HandsSheet`) com trava `is_real_person_photo: Literal[False]`
  - `src/domain/retention.py`: `D-53B` (`RetentionBlueprint`, `RetentionBeat`, `RTMTraceabilityItem`) com todas as 7 regras duras zero-LLM via `@model_validator`
  - `src/domain/handover.py`: `D-48B` (`DistributionHandoverPack`) com `is_ai_generated: Literal[True]`, capas `9:16` e `4:5`, `master_sha256`, `hashtags`, `episode_chain_ref` e `audio_license_ref`
  - `src/validators/g03_checks.py`: integridade referencial cruzada `D-53B -> D-09`, Safe Zone 9:16 (`G-03-R3`), áudio social (`G-03-R4`) e linter de prompt visual
  - `tests/test_domain.py` e `tests/test_validators.py`: casos válidos, bloqueios/rejeições e round-trip JSON
- **Validação:** `pytest` (58 passed), `ruff check` (0 erros), `mypy` (0 erros)

## Sprint 3 — `Core_DAG_Orchestrator`, `Pre-Flight Cost Gate` & Dry-Run E2E
- **Status:** Pendente (aguarda revisão da Sprint 2)
