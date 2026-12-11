# AGENTS.md — Constituição de Engenharia (`fabrica-transmidia`)

## 1. Missão do Repositório
Software autônomo orientado a cânone para produção de vídeos curtos verticais (Reels 9:16, 30–120s) e expansão transmídia (Audiobook 5D/ASMR, HQ/Webtoon, Long-form) a partir de um livro ou história (`D-00A`).

## 2. Hierarquia Canônica de Documentos (`Docs/`)
Em caso de conflito entre arquivos, siga estritamente esta ordem de precedência:
1. **`Docs/# 09 — Arquitetura Agêntica Híbrida, Governança PMBOK® 8 e Tradução de Stack (Camada de Implementação) 2.0.md` (v2.0)** — Precedência absoluta para stack, código, FinOps, QA, provedores e governança de software.
2. **`Docs/# 08 - Engenharia retencao transmidia 2.0.md` (v2.0)** — Precedência para retenção (MrBeast + Veritasium), `D-53B`, ativos canônicos do benchmark, `D-48B`, graduação HITL e perfis transmídia.
3. **`Docs/# 01` a `Docs/# 07`** — Domínio Conceitual de Referência (Camada 0). Para Job Descriptions, `Docs/# 02 — Lista Completa de Job Descriptions.md` é a única fonte canônica.

## 3. Proibições Absolutas (`STRICT_IMPLEMENTATION_GUARDRAIL`)
É **estritamente proibido** introduzir código, dependências ou conectores para:
- Softwares proprietários de cinema listados em `Docs/# 07 — Lista Mestre de Materiais, Ferramentas e Sistemas (Tech Stack & Insumos).md`: `ShotGrid/Flow Tracking`, `Autodesk Maya`, `SideFX Houdini`, `ZBrush`, `Marvelous Designer`, `Substance/Mari`, `Foundry Nuke`, `Avid Media Composer`, `Pro Tools HDX`, `Baton/Vidchecker`, `RLM/FlexLM`, `Dolby Atmos/Vision`, `DCP-o-matic`.
- **`n8n`** como orquestrador principal (todo fluxo, estado, fila e ledger vivem em Python puro).
- **`ahujasid/mcp-for-blender`** (vulnerabilidade SSRF CVE-2026-10662). Blender entra apenas na Fase 2 opcional via CLI headless (`blender --background --python`).
- **`ArcFace`** para validação facial em 3D estilizado (usar `DINOv2/CLIP` local + rubrica VLM por atributo).
- **Automação desassistida de navegador (Chrome/CDP/Playwright)** sobre a conta Google principal.
- **`remove_watermark`** (proibido remover `SynthID` ou `C2PA`).
- **Fotos de pessoas reais** como referência de personagem (usar apenas folhas 3D estilizadas originais).

## 4. Stack Obrigatória (MVP v2.0)
- **Linguagem e Core:** Python `>=3.11,<3.13` (`uv`), `FastAPI`, `SQLite` (modo WAL), `Pydantic v2`, `LangGraph`, `pytest`, `networkx`.
- **Arquitetura em 4 Camadas:** 3 Motores Kernel Determinísticos (zero LLM) + 7 Agentes Cognitivos (structured output Pydantic) + 4 Leaf Nodes de execução pura + 1 Interface HITL (`#03` via FastAPI UI local + Telegram/WhatsApp).
- **Orquestração:** 8 Macro-Estágios Atômicos (`M1` a `M8`) mapeados 1:1 a `T-01`–`T-32B`, com `WIP = 2`.
- **Provedores de Mídia (`MediaProviderAdapter`):** selecionável por episódio em `D-00B` entre `flow_dropzone` (default inicial), `gemini_api` (`gemini-nano-banana-2.1` + `gemini-omni-1.2-flash`) e `flow_mcp_bridge` opcional em conta secundária com fallback imediato.
- **Mídia Local & QA:** `FFmpeg`/`FFprobe`, `OpenCV`, `OpenTimelineIO`, `WhisperX` (alinhamento forçado sobre o texto exato do roteiro), `Remotion` ou `FFmpeg + libass` (`D-43B`), `DINOv2/CLIP`.

## 5. Regras Duras de Execução e Governança
- **Retenção (`D-53B`):** default `SERIAL_CLIFFHANGER` com **Fechamento Duplo** (100% da Micro-Promessa fechada no `PAYOFF`; Macro-Tensão nos últimos 2–3s). Hook `0.0–3.0s` sem saudações/preâmbulos.
- **Ativos Canônicos Obrigatórios:** `DUPLA_Height_Sheet`, `Set_Plates` (4–6 ângulos vazios + planta), `Prop_Kit` + `Hero_Dish`, `Hands_Sheet`.
- **Recuperação de QA (`M5`):** `APPROVE → TRIM_TAIL (US$ 0) → CONVERSATIONAL_EDIT → REGENERATE (máx. 2×) → FALLBACK_25D (máx. 2 planos/episódio)`.
- **Idempotência em Timeout:** timeout de geração ou de `media_publish` **nunca** dispara retry cego; marca estado `UNKNOWN` e exige reconciliação prévia.
- **FinOps:** `Pre-Flight Cost Gate` no fim de `M3`; alertas em 70%, bloqueio `G-04` em 90%; registrar `USD`, `USD/BRL`, categoria CoQ (`FIRST_PASS`/`REWORK`/`APPRAISAL_QA`) e `config_fingerprint`.
- **Transparência IA:** `is_ai_generated: true` obrigatório em `D-48B`; publicação Instagram exclusivamente via **Resumable Upload**.

## 6. Padrão de Desenvolvimento
- Trabalhar estritamente em Sprints incrementais; **não avançar de Sprint sem `pytest` 100% verde**.
- Proibido código placeholder (`# TODO`, `pass`) em validadores `G-03`, schemas `src/domain/` e travas FinOps/idempotência.
- Toda alteração de regra de negócio exige teste unitário correspondente em `tests/`.
- **Commit & Push Automáticos:** ao concluir qualquer tarefa/correção com `pytest`, `ruff check .` e `mypy` 100% verdes, fazer `git commit` e `git push origin main` automaticamente (salvo instrução explícita em contrário), para manter o Mac Mini sincronizado via `git pull`.

