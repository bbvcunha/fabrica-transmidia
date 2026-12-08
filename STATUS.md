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
- **Status:** Concluída, aprovada e comitada (`1ed1f51`)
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
- **Status:** Concluída, aprovada e comitada
- **Entregáveis:**
  - `pyproject.toml` + `uv.lock`: `langgraph-checkpoint-sqlite` integrado para checkpoints persistentes em disco sobre SQLite WAL
  - `src/orchestrator/state.py`: `EpisodeInput` (`D-00A/B/C`), `ShotState`, `ShadowCriticRecord`, `PipelineEnvelope` e `PipelineState` JSON-serializável
  - `src/orchestrator/db.py`: `OrchestratorDB` com `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`, tabelas `episodes` (reserva de slot `WIP <= 2` atômica via transação explícita `BEGIN IMMEDIATE` + `RLock`), `idempotency_ledger` (bloqueio duro em `UNKNOWN` exigindo reconciliação prévia), `finops_ledger` (`USD`, `BRL`, `CoQCategory`) e `governance_log` (`G-01`–`G-06` + `config_fingerprint`)
  - `src/finops/engine.py`: `FinOpsEngine` com orçamento dual v2.0 (`flow_dropzone` US$ 2.50 / `gemini_api` US$ 14.00), `run_preflight_cost_gate` (Triângulo Invertido com compressão automática de planos secundários + conversão `<= 2` planos para `FALLBACK_25D`), `record_spend` (USD/BRL, CoQ, CPI/EVM, alerta 70%, bloqueio duro `G-04` em 90%) e `check_ip_clearance` (`D-02`)
  - `src/validators/g03_checks.py`: adicionado `validate_pacing_g01_r2` (Frame 0, janelas `<= 4.0s` exceto `BREATHING_ROOM` no `PAYOFF`, Mute-Test e 100% dos keyframes aprovados)
  - `src/providers/base.py` & `src/providers/flow_dropzone.py`: contrato `MediaProviderAdapter` e `FlowDropzoneAdapter` gerando `outbox_flow/shot_manifest.json` + pastas de referências e ingerindo `inbox_flow/` com validação `SHA-256`
  - `src/notifications/hitl.py`: `NotificationChannel`, builders estruturados Telegram (Bot API inline buttons) e WhatsApp (Cloud API interactive buttons) + `InMemoryNotifier`
  - `src/orchestrator/graph.py`: `CoreDAGOrchestrator` (`M1`–`M8` + CPM `networkx`, `interrupt()` / `Command(resume=...)`, idempotência `UNKNOWN` em `M4` e `M8`, escada QA `APPROVE → TRIM_TAIL → CONVERSATIONAL_EDIT → REGENERATE (2x) → FALLBACK_25D`, trava anti-loop 3x, Kill Switch 2x em `M2`, graduação `STAGE_1 → STAGE_2 → STAGE_3` e rollback por Circuit Breaker)
  - `tests/test_finops.py` e `tests/test_orchestrator.py`: cobertura integral dos 7 cenários E2E determinísticos offline + auditoria de *Cold Restart* (HITL e `flow_dropzone`), concorrência `WIP <= 2` (`BEGIN IMMEDIATE`) e bloqueio duro `G-04` (`>= 90%`) integrado em `M4` e `M5`
- **Validação:** `pytest` (73 passed), `ruff check` (0 erros), `mypy` (0 erros)

## Sprint 4A — Refatoração Estrutural de `src/orchestrator/graph.py`
- **Status:** Concluída e comitada (`c629f25`)
- **Entregáveis:**
  - `src/orchestrator/nodes/`: desmembramento do monólito em `common.py`, `m1_initiation.py` .. `m8_publish_aar.py` e `__init__.py`
  - `src/orchestrator/graph.py`: reduzido de 2.092 para **215 linhas** (< 350 linhas), atuando apenas como compositor enxuto do `StateGraph` com 100% de preservação de interface pública
- **Validação:** `pytest` (73 passed), `ruff check` (0 erros), `mypy` (0 erros)

## Sprint 4B — 4 Agentes Cognitivos Reais, Sonda Empírica Semana 1 & CLI Piloto `flow_dropzone`
- **Status:** Concluída, aprovada e comitada
- **Entregáveis:**
  - `src/agents/prompts/`: templates versionados (`PROMPT_VERSION` SemVer + `prompt_fingerprint()` SHA-256 curto) para `screenwriter.py`, `visual_director.py`, `showrunner_critic.py` e `continuity_qa.py`
  - `src/agents/runtime.py`: `StructuredAgentRuntime` sobre `llm_factory` (`with_structured_output(..., include_raw=True)` Pydantic v2), self-repair dirigido limitado (máx. 2 retries) para Pydantic + `G-03`, `build_multimodal_image_blocks` (`image_url` data URI base64) e telemetria FinOps real (`AIMessage.usage_metadata` -> custo USD -> `FinOpsEngine` com `FIRST_PASS` / `REWORK` / `APPRAISAL_QA`)
  - 4 Agentes Cognitivos Reais (`src/agents/`): `AgentCanonScreenwriter` (`#07`), `AgentVisualDirector` (`#08..#15/#30`, com sanitizador lexical culinário e sufixo obrigatório), `AgentShowrunnerCritic` (`#01/#02`, emitindo `G-02` e `ShadowCriticRecord`) e `AgentContinuityQAGuardian` (`#34` isolado, rubrica 0/1/2 de 7 atributos, envio multimodal base64 de frames + folhas canônicas em disco para VLM primário e `QA_TIEBREAKER` quando `confidence < 0.75`, e decisão explícita da escada de recuperação)
  - Integração padrão em `OrchestratorDependencies` (mantendo injeção de fakes) + CLI piloto `scripts/run_pilot_episode.py` (`--dry-run` e `--live`) gerando `jobs/<episode_id>/outbox_flow/shot_manifest.json`
  - Sonda empírica `scripts/week1_probe.py` cobrindo os 6 testes de `Docs/09` Seção 7 (`--dry-run` default US$ 0.00, `--live` com guarda `--max-usd`, calibração `--test 6` de `false_pass`/`false_fail` e relatório `reports/week1_probe_report.json`)
  - `tests/test_agents.py` e `tests/test_week1_probe.py`: 100% offline com modelos fake/mock
- **Validação:** `pytest` (88 passed), `ruff check` (0 erros), `mypy` (0 erros), zero placeholders em `src/`
