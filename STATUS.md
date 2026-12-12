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

## Sprint 5 — Motores Locais Determinísticos (`src/engines/`), Agentes Finais (`Audio` / `Comp_Color`) e Pipeline Completo de Masterização (`M5` + `M6` + `M7`)
- **Status:** Concluída, aprovada e comitada
- **Entregáveis:**
  - `pyproject.toml` + `.env.example`: extras opcionais `[audio]` (`whisperx`) e `[vision]` (`torch`, `transformers`) sem quebrar o ambiente base; variáveis `GEMINI_TTS_VOICE_ID`, `ELEVENLABS_MODEL_ID`, `ELEVENLABS_COMMERCIAL_TIER`, `CAPTIONS_FONT_NAME` e `SHOW_LUT_PATH`
  - `src/engines/concurrency.py` (`R-05`): semáforo global reentrante por thread (`HeavyJobLimiter` / `acquire_heavy_job_slot`, `max_concurrent_heavy_jobs = 1`) impedindo contenção simultânea de `FFmpeg`/`WhisperX`/`DINOv2` quando `WIP = 2` + timeouts explícitos obrigatórios (`FFMPEG_TIMEOUT_SEC` / `FFPROBE_TIMEOUT_SEC`) em 100% dos `subprocess.run`
  - `src/engines/tts.py` (`#40`): interface `TTSProvider` + `GeminiTTSProvider` (`google-genai` Interactions API `gemini-3.8-flash-tts`, voz fixa, com encapsulamento automático de PCM bruto `audio/L16`/`audio/pcm` em cabeçalho `.wav` 24kHz/16-bit válido para `FFmpeg`), `ElevenLabsTTSProvider` (REST API oficial via `httpx` com trava de licença comercial Starter/Creator+, plano gratuito bloqueado), `OfflineDeterministicTTSProvider` (dry-run/testes US$ 0) e factory `create_tts_provider` configurável via `.env` (`TTS_PROVIDER`) com telemetria FinOps (`CoQ`)
  - `src/engines/alignment.py` (`D-23`): `ForcedAligner` com `WhisperX` opcional em modo estritamente forçado sobre o texto exato do roteiro (nunca transcrição aberta) + fallback determinístico proporcional por duração emitindo `WordTimestamp[]` e `ForcedAlignmentArtifact` (`D-23`)
  - `src/engines/captions.py` (`#36` / `D-43B`): gerador `.ass` estilizado (`2–4` palavras/bloco sem blocos órfãos, destaque palavra-a-palavra ativa, fonte OFL configurável, posicionado em `Y 58%–74%` dentro da Safe Zone 9:16 com contraste WCAG AA `>= 4.5:1`) + Cartão Final Animado de `3–4s` em `1080x1920` via `FFmpegEndCardRenderer` (`zoompan` push-in + CTA pulsante) e adaptador plugável `RemotionEndCardExporter`
  - `src/engines/ffmpeg_master.py` (`Core_Editorial_Mastering_Engine`): operações determinísticas via `subprocess` com lista de argumentos (zero `shell=True`, `timeout` explícito e escape de dois níveis `escape_ffmpeg_filter_path` suportando espaços, `:`, `\` e `'` em `ass=`/`lut3d=`) — `trim_tail`, `render_fallback_25d`, `normalize_and_upscale_clip` (`720p->1080p` Lanczos + Rec.709 + `Show LUT .cube`), `mix_social_audio` (voz PT-BR + cama musical com *sidechain ducking* + SFX + `two-pass loudnorm` `-14.0 LUFS`/`-1.0 dBTP` + corte de cauda `<= 150ms`/`<= 80ms`) e `assemble_final_master` (`1080x1920`, `h264 yuv420p`, `aac 48kHz`, `+faststart`, `SHA-256`, capas `9:16`/`4:5`, `.otio`, preservando `SynthID`/`C2PA`)
  - `src/engines/media_inspector.py`: inspetores reais via `ffprobe`, inspeção binária de átomo `moov < mdat` (`+faststart`), `ffmpeg ebur128`, `silencedetect`, `blackdetect`/`freezedetect`, correlação mono vocal (`300Hz–4kHz`) e `OpenCV`, alimentando diretamente `validate_safe_zone_9x16` (`G-03-R3`) e `validate_social_audio` (`G-03-R4`)
  - `src/engines/perceptual_filter.py` (`M5`): pré-filtro perceptual local `DINOv2`/`CLIP` (extra `[vision]`) com fallback determinístico `OpenCV`/`NumPy` (HSV + Sobel) / `Pillow`, extração de `4–6` frames por clipe via `ffmpeg` e descarte precoce a US$ 0 antes do VLM pago (zero `ArcFace`)
  - Agentes Finais + Fiação `M5`/`M6`/`M7`: `AgentAudioDirector` (`#37..#43` -> `D-20` `SonicBibleSpec` com trava comercial `G-05` + `MixingRecipe`), `AgentCompColorDirector` (`#32/#33/#35` -> `D-60` `ColorGradeSpec` Rec.709 / `Show LUT`), prompts versionados em `src/agents/prompts/`, `LocalAudioMasteringEngine` e `LocalEditorialMasteringEngine` (`src/engines/pipeline_engines.py`) conectados como padrão em `OrchestratorDependencies`, `M5` com pré-filtro perceptual e execução real FFmpeg de `TRIM_TAIL`/`FALLBACK_25D`, e `scripts/run_pilot_episode.py` atualizado com subcomando `resume` (`inbox_flow/ -> MP4 1080x1920 + D-48B`)
  - `tests/test_engines.py`: 14 testes 100% offline cobrindo provedores TTS (mock SDK + PCM `audio/L16`->WAV + `httpx.MockTransport`), alinhamento forçado `D-23`, legendas `D-43B` + `G-03-R3`, escape FFmpeg com espaços/`:`/`'`, semáforo `max_concurrent_heavy_jobs = 1` + timeout AST, `trim_tail`, `render_fallback_25d`, `normalize_and_upscale_clip` + `.cube`, `mix_social_audio` + `G-03-R4`, `assemble_final_master`, `perceptual_filter`, `AgentAudioDirector`/`AgentCompColorDirector`, recuperação real em `M5` e fluxo completo `inbox_flow/ -> MP4 final + D-48B`
- **Validação:** `pytest` (102 passed), `ruff check` (0 erros), `mypy` (0 erros em 70 arquivos), zero placeholders (`TODO`/`FIXME`/`pass`), zero `shell=True` e 100% dos `subprocess.run` com `timeout` explícito em `src/`

## Sprint 6 — Fechamento do MVP Operacional (Provedores Remotos, Notificações Reais, FastAPI + UI Web HITL `M-05` e Instagram Resumable Upload + `T-32B`/`D-67`)
- **Status:** **MVP Operacional (Sprints 1–6) 100% concluído** (`v0.1.0-mvp`)
- **Entregáveis:**
  - `src/providers/gemini_api.py` (`GeminiApiAdapter`): modo 100% autônomo via SDK oficial `google-genai` (`llm_factory.create_genai_client`) com `generate_keyframe` (`gemini-nano-banana-2.1` sobre `Set_Plates` + referências `<= 6` + `SHA-256`), `generate_video` (`gemini-omni-1.2-flash`, `9:16`, `3–15s`, `720p`/`360p`, flag configurável `OMNI_ALLOW_FRAME_WITH_REFS`, polling com timeout `ProviderTimeoutError -> UNKNOWN` e download imediato `< 48h`), `conversational_edit` (`previous_interaction_id`), `reconcile_job` sem cobrança dupla e gravação FinOps (`FIRST_PASS` / `REWORK`) + `ConfigFingerprint` (com trava `recorded_in_finops` impedindo dupla contabilização no `finops_ledger`)
  - `src/providers/flow_mcp_bridge.py` (`FlowMcpBridgeAdapter`) & `src/providers/__init__.py` (`RoutingMediaProviderAdapter`): trava obrigatória `FLOW_MCP_SECONDARY_ACCOUNT_CONFIRMED=true` + *Circuit Breaker* anti-desperdício imediato (`R-02`) em qualquer erro DOM/timeout/`"Unusual Activity"` gravando `G-06` e comutando para `gemini_api` (se dentro do teto FinOps `G-04`) ou `flow_dropzone`
  - `src/notifications/telegram.py`, `src/notifications/whatsapp.py` e `CompositeNotifier` (`src/notifications/hitl.py`): dispatchers reais via `httpx` reutilizando os builders oficiais e parsers autenticados (`parse_telegram_callback` com `X-Telegram-Bot-Api-Secret-Token`, `parse_whatsapp_webhook` com `X-Hub-Signature-256` HMAC-SHA256 / token) prontos para `Command(resume=...)`
  - `src/engines/instagram_publisher.py` (`InstagramResumablePublisher`): fluxo completo **Instagram Graph API Resumable Upload** em 4 passos (`POST /{ig-user-id}/media` com `upload_type=resumable`, `media_type=REELS`, legenda `D-48B` e `is_ai_generated=True` configurável -> upload binário `rupload.facebook.com/ig-api-upload/...` -> polling `FINISHED` -> `media_publish` estritamente idempotente com trava `UNKNOWN` + `reconcile_publish`), `refresh_long_lived_token` (dia 45/60) e loop `T-32B -> D-67` (`fetch_reel_insights` + comentários -> `Retention_Lessons_Ledger.json` + alerta viral `R-06`)
  - `src/api/app.py` e `src/api/templates.py`: servidor `FastAPI` estritamente isolado em `127.0.0.1` (`validate_bind_host` recusando `0.0.0.0` salvo debug explícito), endpoints `/health`, `POST /episodes`, `GET /episodes`, `GET /episodes/{episode_id}`, `GET /episodes/{episode_id}/media/{filename}` (protegido contra *path traversal* `..` e com suporte validado a `Range` HTTP 206/416), `POST /episodes/{episode_id}/gates/{gate_id}/decision` (`G-01` + notas por timecode `G-02` via JSON ou HTML `<form>`), `POST /episodes/{episode_id}/dropzone/ingest`, handshake `GET /webhooks/whatsapp` (`hub.mode`/`hub.verify_token`/`hub.challenge`), `POST /webhooks/telegram` e `POST /webhooks/whatsapp` não-bloqueantes via `BackgroundTasks` com deduplicação persistente em SQLite (`processed_webhook_callbacks`), e UI Web local `GET /ui/episodes/{episode_id}` (`M-05`) com `html.escape(..., quote=True)` em 100% dos campos dinâmicos
  - `tests/test_api_and_providers.py`: 17 testes 100% offline (`FastAPI TestClient` + `httpx.MockTransport` + fake `google-genai`) cobrindo todos os fluxos da Sprint 6 + auditoria de produção (handshake Meta, `BackgroundTasks` + dedup, XSS `<script>`, e FinOps 1× integrado `M4` + `GeminiApiAdapter`)
- **Validação:** `pytest` (119 passed, 100% offline), `ruff check` (0 erros), `mypy` (0 erros em 78 arquivos), varredura AST anti-placeholder (`TODO`/`FIXME`/`pass`), zero `shell=True` e isolamento `127.0.0.1` verificado

## Manutenção Pós-MVP — Correção Definitiva de `scripts/week1_probe.py`
- **Status:** Concluída, validada e publicada em `main`
- **Entregáveis:**
  - `scripts/week1_probe.py`:
    - Carregamento automático de `.env` da raiz do repositório no início do CLI via `load_repo_dotenv(..., override=False)` (preservando variáveis já exportadas no shell) e listagem exata de `missing_credentials` em `BLOCKED_MISSING_CREDENTIALS`
    - Proibição absoluta de artefatos dummy/silenciosos em `--live` (limpeza prévia de `.wav`/`.mp4` obsoletos em `reports/week1_artifacts/` e descarte imediato em caso de erro de API ou falha de validação)
    - Separação estrita entre `total_spent_usd` (`sum(actual_cost_usd)`) e `total_estimated_usd` (`sum(estimated_cost_usd)`), com `_BudgetGuard.check_budget` + `commit`
    - Integração real dos motores das Sprints 5 e 6 em `--live`: `GeminiApiAdapter` (`--test 1` e `--test 2`), `llm_factory.create_genai_client` com suporte a `vertex_ai` e `gemini_api` (`--test 3`), `GeminiTTSProvider` + `ElevenLabsTTSProvider` independentes com `SKIPPED_NO_CREDENTIALS` parcial e validação via `src/engines/media_inspector.py` (`validate_audible_audio`: `ffprobe` + `ffmpeg volumedetect`, `duration > 0.5s` e `max_volume > -60 dB`) (`--test 4`), `InstagramResumablePublisher` (`--test 5`) e `AgentContinuityQAGuardian` + `LocalPerceptualFilter` (`--test 6`)
  - `tests/test_week1_probe.py`: cobertura offline para carregamento de `.env`, zero arquivos dummy quando bloqueado, `total_spent_usd == sum(actual_cost_usd)`, execução parcial do `--test 4` (apenas Gemini configurado), rejeição automática de áudio silencioso (`-91 dB`) e integração `--live` com fakes dos motores reais (`--test 1, 2, 3, 5, 6`)

## Validação Empírica Semana 1 (`Docs/09` Seção 7) — Controles & Pendências
- **Ambiente validado:** Mac Mini (`bbvc@macmini`, `fabrica-transmidia`, `.env` atualizado para `LLM_BACKEND=gemini_api`, `LLM_MODEL_FLASH=gemini-3.5-flash-lite`, `LLM_MODEL_PRO=gemini-4-hydrogen`)
- **Gasto real acumulado (Testes 1, 2, 3, 4 e 6):** **`US$ 0.6660`** (abaixo do teto de `US$ 2.00`)
- **Quadro de Controle:**
  - **Teste 1 (`omni_1_2_flash_tariff_and_quality`):** `PROBED` (`US$ 0.3720` — `720p`: `US$ 0.28`, `360p`: `US$ 0.092`; nota visual: sem `Prop_Kit` no prompt cru, frigideiras saíram com 2 cabos -> reforça obrigatoriedade de `Prop_Kit` + `Set_Plates` em `M3`/`M4` e rubrica `prop_kit_hero_dish` em `M5`)
  - **Teste 2 (`first_frame_plus_reference_images_compatibility`):** `PROBED` (`US$ 0.2800` — `combined_payload_verified: true`; `OMNI_ALLOW_FRAME_WITH_REFS=true` confirmado)
  - **Teste 3 (`vertex_ai_vs_ai_studio_gcp_credit`):** `PROBED` (`US$ 0.0005` — `gemini-3.5-flash-lite` via Interactions API no `gemini_api`; validação opcional de abatimento Vertex AI fica disponível após `gcloud auth application-default login`)
  - **Teste 4 (`ptbr_tts_blind_comparison`):** `PROBED` (`US$ 0.0127` — `gemini-3.8-flash-tts` `5.69s / -0.7 dB` + `ElevenLabs eleven_multilingual_v2` `4.04s / -1.0 dB`)
  - **Teste 5 (`instagram_resumable_upload_and_is_ai_generated`):** **`PENDENTE / EM ABERTO`** — aguardando decisão editorial/operacional de qual conta Instagram será usada para publicação (`INSTAGRAM_IG_USER_ID` e `INSTAGRAM_ACCESS_TOKEN`). Bloqueia apenas a publicação automática em `M8`; não impede `M1`–`M7` nem a produção do episódio piloto.
  - **Teste 6 (`vlm_rubric_calibration_video_1`):** **`CALIBRATED`** (`US$ 0.00076` — `AgentContinuityQAGuardian` em `gemini-3.5-flash-lite` + `LocalPerceptualFilter` `opencv_hsv_sobel_fallback`: `total_frames=3`, `true_pass=1`, `true_fail=2`, `false_pass=0`, `false_fail=0`, **`accuracy=1.0`** com `threshold=0.85` — reprovou corretamente os frames com frigideiras de 2 cabos)
- **Painel O&M Vivo (`v20`):** `painel/index.html` + `painel/live_status.json` + `src/api/live_status.py` + `scripts/export_panel_status.py` + rotas FastAPI `/api/live-status` e `/painel/` (marco atual movido para `F4-4 · Canon Lock`, lições da Semana 1 registradas, T5 em aberto nos controles e destaque pulsante em tempo real de `O-M1`..`O-M8` durante a operação).




