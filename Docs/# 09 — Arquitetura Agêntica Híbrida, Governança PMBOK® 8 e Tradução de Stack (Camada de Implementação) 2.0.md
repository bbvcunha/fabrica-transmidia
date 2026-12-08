# 09 — Arquitetura Agêntica Híbrida, Governança PMBOK® 8 e Tradução de Stack (Camada de Implementação)

- **Versão:** 2.0 (Pós-Auditoria PMBOK® 8 + Auditoria de 7 LLMs + Inspeção de `video_1.mp4` + Estratégia Dual de Provedores)
- **Data de Congelamento:** 04/12/2026
- **Status:** Congelado para Engenharia de Software (Especificação Direta para Agentes de Código)

> **Hierarquia Canônica de Documentos (`docs/`):**
> 1. Os Arquivos `01` a `07` representam o **Domínio Conceitual de Referência (Camada 0)**. Para Job Descriptions, o **Arquivo `02` é a única fonte canônica** (ignorar qualquer texto legado de versões antigas do Arquivo `01`).
> 2. O Arquivo `08` (v2.0) governa **Retenção Viral, Ativos Canônicos do Benchmark, Graduação HITL e Perfis Transmídia (Camada 0.5)**.
> 3. Este Arquivo `09` (v2.0) tem **precedência absoluta de implementação de software** sobre o Arquivo `07`.

> **Diretiva Crítica para Agentes de Código (`STRICT_IMPLEMENTATION_GUARDRAIL`):**
> No MVP e na Fase de Escala Inicial, **é estritamente proibido** gerar código, conectores ou dependências para:
> - Softwares proprietários de cinema do Arquivo `07`: `ShotGrid/Flow Tracking`, `Autodesk Maya`, `SideFX Houdini` comercial, `ZBrush`, `Marvelous Designer`, `Substance/Mari`, `Foundry Nuke`, `Avid Media Composer`, `Pro Tools HDX`, `Baton/Vidchecker`, `RLM/FlexLM`, `Dolby Atmos/Vision`, `DCP-o-matic`.
> - **`n8n` como orquestrador principal:** todo o controle de estado, agendamento, retries, ledger e workflows roda em **Python puro (`FastAPI + SQLite WAL + Pydantic v2 + LangGraph`)** num repositório autocontido (eliminando duplicidade de bancos de estado e a superfície de CVEs críticos do n8n 2025/2026).
> - **`ahujasid/mcp-for-blender` em produção:** proibido por vulnerabilidade SSRF (`CVE-2026-10662`) e execução arbitrária. Quando Blender entrar na Fase 2, usar exclusivamente CLI determinístico (`blender --background --python`).
> - **`ArcFace` para QA facial em 3D estilizado:** comprovadamente impreciso em rostos estilizados/perfil; usar `DINOv2/CLIP` + rubrica VLM.
> - **Automação desassistida de navegador (CDP/Playwright) na conta Google principal:** proibido devido a quebras recorrentes de UI do Flow e risco de bloqueio `"Unusual Activity"` na conta principal.
> - **`remove_watermark`:** estritamente proibido remover marcas de proveniência (`SynthID` / `C2PA`).

---

## 1. Compressão dos 45 Cargos da Camada 0 em 4 Camadas Executáveis (100% de Cobertura)

### Camada 1 — Kernel Determinístico (Código Python Puro / Zero LLM / 0% Alucinação)
| Módulo de Software | Cargos Absorvidos | Responsabilidade Executável |
| :--- | :--- | :--- |
| **`Core_DAG_Orchestrator`** | `#04`, `#05`, `#06` | Máquina de estados única (`LangGraph` + `SQLite WAL`), cálculo CPM (`networkx`), fila assíncrona com limite `WIP = 2`, trava de dependências bloqueantes, registro de `G-01`/`G-02`/`G-04`, idempotência em timeout (`UNKNOWN`) e *Circuit Breaker* de 3 rodadas. |
| **`Core_Pipeline_FinOps_Engine`** | `#19`, `#44`, `#45` | Convenção de diretórios/versionamento (`D-06`), *Sanity Checkers* zero-LLM (`D-30`/`G-03`), *Pre-Flight Cost Gate* (Triângulo Invertido), Ledger FinOps com Reservas + CoQ + EVM + câmbio USD/BRL (`D-07`), `Risk_Register` (`G-06`), `Configuration Management Ledger` (`config_fingerprint`), *IP Clearance* (`D-02`), checksums `SHA-256` e limpeza/arquivamento (`D-50`). |
| **`Core_Editorial_Mastering_Engine`** | `#10` | Montagem determinística via `OpenTimelineIO` + `FFmpeg`, alinhamento forçado `WhisperX`, geração de legendas cinéticas (`D-43B`) via `Remotion`/`libass`, cartão animado 3–4s, mixagem `-14 LUFS` com *sidechain ducking*, conformação `1080×1920 +faststart`, validação `G-03-R3`/`G-03-R4` e pacote `D-48B`. |

### Camada 2 — 7 Agentes Cognitivos Especializados (LLMs / VLMs com Structured Output Pydantic)
| ID do Agente | Cargos Absorvidos | Escopo de Decisão e Artefatos |
| :--- | :--- | :--- |
| **1. `Agent_Showrunner_Critic`** | `#01 CCO`, `#02 Film Director` | Gera `D-01` (*Manifesto*) e `Director_Treatment`; preside *Braintrust* e julga `G-01-R1`/`G-01-R2` em *Shadow Mode* até graduação. **Nunca gera mídia bruta — apenas dirige e julga.** |
| **2. `Agent_Canon_Screenwriter`** | `#07 Roteirista` | Ingere `D-00A` e gera `D-53` + `D-53B` (*Retention Blueprint* MrBeast+Veritasium com Fechamento Duplo), `D-08` (`.fountain`), `D-09` (`Canon_State_Ledger` + `episode_chain[]`) e `D-10`. |
| **3. `Agent_Visual_Director`** | `#08`, `#09`, `#11`, `#12`, `#13`, `#14`, `#15`, `#30` | Produz `D-11` (*Storyboard JSON* + *Shot Breakdown*), `D-14` (*Art Bible*), `D-15`/`D-16` (`DUPLA_Height_Sheet`, `Set_Plates`, `Prop_Kit`, `Hands_Sheet`), `D-18` (*Color Script*) e `D-24` (*Camera Bible* 9:16). |
| **4. `Agent_3D_Technical_Architect`** | `#16`, `#17`, `#18`, `#20`–`#25`, `#27`–`#29`, `#31` | **MVP (Fase 1):** gerencia o roteamento de `Set_Plates`, *Keyframe-First*, *First/Last Frame Interpolation* e o `FALLBACK_25D` (push-in/paralaxe sobre keyframe aprovado). **Fase 2 (Opcional):** opera `Blender 4.x LTS Headless CLI` para *grey-box* estático dos cenários se deriva espacial > 10%, e render 3D em planos explicativos/transmídia. |
| **5. `Agent_Comp_Color_Director`** | `#32`, `#33`, `#35` | Define especificação de acabamento (`D-60`), `Show LUT` Rec.709 (`.cube` em `D-19`), normalização cromática entre clipes (`FFmpeg lut3d`) e enquadramento óptico final. |
| **6. `Agent_Audio_Director`** | `#37`, `#38`, `#39`, `#41`, `#43` | Cria `D-20` (*Sonic Bible/Spotting*), trava identidades vocais PT-BR (`D-21`), seleciona cama musical comercial licenciada (`D-44`), orquestra SFX (`D-45`) e gera receita paramétrica de mixagem (`ducking`, EQ vocal, `-14 LUFS`, ou binaural HRTF no perfil Audiobook 5D/ASMR). |
| **7. `Agent_Continuity_QA_Guardian`** | `#34` (Regime Duplo isolado) | **Separado dos geradores por independência de auditoria.** Opera pré-filtro local `DINOv2/CLIP` + rubrica VLM por atributo contra `D-09`/`D-15`/`D-16` e comanda a escada `APPROVE → TRIM_TAIL → CONVERSATIONAL_EDIT → REGENERATE → FALLBACK_25D`. |

### Camada 3 — 4 *Leaf Nodes* de Execução Pura (Zero LLM de Decisão)
- **`#26 Crowds`:** `BYPASS` no MVP (`Blender Geometry Nodes` apenas se `Crowds=ON`).
- **`#36 Motion`:** **ON obrigatório** — `Remotion` (grátis até 3 pessoas, uso comercial autorizado) ou `FFmpeg + libass` gerando legendas cinéticas `D-43B` e cartão final animado (3–4s).
- **`#40 Voice Actor`:** API oficial PT-BR (`Gemini 3.8 Flash TTS` ou `ElevenLabs Starter` US$ 6/mês com licença comercial — plano grátis proibido comercialmente) + `WhisperX` local para alinhamento forçado sobre o roteiro exato.
- **`#42 Foley Artist`:** Biblioteca comercial licenciada / `ElevenLabs SFX` / `MMAudio` local (expandido para Foley ASMR binaural no perfil Audiobook 5D).

### Camada 4 — Governança Humana (`#03 Executive Producer`)
- Interface leve via **FastAPI Web UI local** + alertas e aprovação rápida via **Telegram / WhatsApp** nos portões calibráveis (`T-04`, `T-06`, `T-31`) durante o Estágio 1, além de aprovações irredutíveis (`T-01` IP de terceiros e `G-04` acima de 90% do teto FinOps).

---

## 2. Colapso de Execução no LangGraph (8 Macro-Estágios + Matriz RACI + *Pre-Phase Gates*)

Para evitar desperdício de governança (PMBOK® 8 — *Tailoring*), o grafo lógico `T-01`–`T-32B` é executado no LangGraph em **8 Macro-Estágios Atômicos** (limite `WIP = 2` jobs concorrentes; buffer operacional de 1–2 Reels prontos):

| Macro-Estágio | Tarefas Cobertas | *Pre-Phase Gate* (Critério de Entrada) | *Phase Gate* (Saída) | **R** (Executa) | **A** (Aprova) | **C** (Valida) | **I** (Informado) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **M1 — Iniciação, IP & Premissas** | `T-01`, `T-02`, `T-03` | `D-00A/B` presentes + credenciais/cotas ativas | `Greenlight` + `D-01B` + `G-06` | `Core_Pipeline_FinOps` + `Core_DAG` | `#03` (ou `AUTO` se obra própria) | `Agent_Showrunner` | Ledger |
| **M2 — Cânone & Retenção** | `T-04` | `D-02` IP limpo + `D-67` (lições) carregado | `G-01-R1` (`D-53B` + `D-08` + `D-09`) | `Agent_Canon_Screenwriter` | `#03` (Est. 1) / `Agent_Showrunner` (Est. 2+) | `Agent_Continuity_QA` | `Core_DAG` |
| **M3 — Storyboard & Keyframes** | `T-05`–`T-09`, `T-12`, `T-13` | `G-01-R1 == APROVADO` + `Canon_Package` congelado | `G-01-R2` + **Pre-Flight Cost Gate** | `Agent_Visual_Director` + `MediaProviderAdapter` | `#03` (Est. 1) / `Agent_Showrunner` (Est. 2+) | `Agent_Continuity_QA` (`DINOv2`+VLM) | `Core_Pipeline_FinOps` |
| **M4 — Geração de Vídeo (Dual)** | `T-14`–`T-21` (Keyframe-First) | **Pre-Flight Cost Gate = PASS** + 100% keyframes aprovados | Clipes brutos + `config_fingerprint` | `MediaProviderAdapter` (`flow_dropzone` / `gemini_api`) | `Core_DAG` | `Core_Pipeline_FinOps` | `#03` (se `flow_dropzone`) |
| **M5 — QA Continuidade & Recuperação** | `T-22`–`T-25` | Todos os clipes baixados com hash íntegro | `Visual_QC_Pass` (`D-41`) | `Agent_Continuity_QA_Guardian` | `Agent_Continuity_QA_Guardian` | `Agent_3D_Tech` (se `FALLBACK_25D`) | `Core_DAG` |
| **M6 — Voz PT-BR, Música & Mix** | `T-10`, `T-11`, `T-28`–`T-30` | `G-01-R1 == APROVADO` *(roda em paralelo a M3–M5)* | `Audio_QC_Pass` (`G-03-R4`) | `Agent_Audio_Director` + `#40`/`#42` | `Core_Editorial_Mastering` (auto) | `Agent_Showrunner` | `Core_DAG` |
| **M7 — Edição, Legendas & Master** | `T-26`, `T-27`, `T-31` | `Visual_QC_Pass` + `Audio_QC_Pass` verdes | `Master_Release` (`D-48` + `D-48B` + `G-03-R3`) | `Core_Editorial_Mastering` + `#36` + `Agent_Comp_Color` | `#03` (Est. 1–2) / `AUTO` (Est. 3) | `Agent_Continuity_QA` | Telegram/WhatsApp |
| **M8 — Publicação, Archive & AAR** | `T-32`, `T-32B` | `Master_Release == APROVADO` + token Meta válido | `Project_Close` (`D-50`/`D-51`/`D-52`/`D-67`) | `Core_Pipeline_FinOps` + `Core_DAG` | `Core_DAG` (auto) | `Agent_Showrunner` (AAR) | `#03` (relatório) |

---

## 3. Estratégia Dual de Provedores (`MediaProviderAdapter`) e Fluxo *Keyframe-First*

**Princípio de Arquitetura:** ~90% do sistema (LangGraph, SQLite, Cânone `D-09`, Retenção `D-53B`, QA `DINOv2+VLM`, Voz, WhisperX, FFmpeg/Remotion, FinOps e Publicação) é **100% agnóstico ao motor de mídia**. Apenas `src/providers/` troca o gerador conforme o campo `media_provider` selecionado na abertura do Reel (`D-00B`):

### Os 3 Modos do `MediaProviderAdapter`
1. **`flow_dropzone` (Padrão Inicial Enxuto — Custo de Vídeo ≈ US$ 0 em caixa adicional):**
   - Ideal para validar o pipeline com gasto mínimo usando a assinatura Google AI Pro já paga.
   - Em `M3`/`M4`, o sistema gera automaticamente em `jobs/<reel_id>/outbox_flow/` o `shot_manifest.json`, os prompts travados com o cânone e a pasta exata das imagens de referência de cada plano, pausa o grafo no LangGraph e notifica `#03` no Telegram/WhatsApp.
   - `#03` gera os stills (0 créditos) e os clipes no Google Flow (manualmente ou assistido) e deposita os arquivos em `jobs/<reel_id>/inbox_flow/`.
   - O sistema detecta os arquivos, valida hashes e retoma automaticamente `M5` (QA `DINOv2+VLM`), `M6`, `M7` e `M8`. **Zero manutenção de seletores DOM; zero risco de bloqueio de conta.**
2. **`gemini_api` (Modo 100% Autônomo via API Oficial REST):**
   - Chama via SDK oficial `google-genai` (Gemini API ou Vertex AI, aproveitando os **US$ 10/mês em créditos GCP** do Google AI Pro):
     - **Keyframes (`M3`):** `gemini-nano-banana-2.1` (~US$ 0,0336–0,0504/img) editando/compondo sobre os `Set_Plates` canônicos.
     - **Vídeo 9:16 (`M4`):** `gemini-omni-1.2-flash` (3–15s, 9:16 nativo, até 6 referências, primeiro+último frame até 10s, edição multi-turno via `previous_interaction_id`; ~US$ 0,07/s em 720p a validar na fatura real da Semana 1, com upscale local 720p→1080p via FFmpeg Lanczos).
   - **Fallback de Plano Difícil (opcional via adapter):** `Kling 3.0/4.0` ou `Seedance` via gateway REST único (`fal.ai` / `Runway API`) apenas para planos específicos se o Omni falhar repetidamente.
3. **`flow_mcp_bridge` (Opcional / Experimental — Conta Secundária Isolada):**
   - Conector fino para `Pho3niX90/flow-mcp` ou `ffroliva/gflow-cli` (MIT) **somente em conta Google secundária dedicada**, jamais na conta principal.
   - **Regra Dura Anti-Desperdício:** zero horas gastas consertando seletor DOM quebrado — se a UI do Flow mudar ou retornar erro de sessão/`Unusual Activity`, o *Circuit Breaker* comuta imediatamente para `flow_dropzone` (ou `gemini_api`, se dentro do teto).

### Regras Obrigatórias de Geração e Prompting Anti-Defeito (`Agent_Visual_Director`)
- **Fluxo *Keyframe-First*:** todo plano nasce como imagem estática validada no QA antes de virar vídeo (100% vídeo animado no caminho feliz, fiel a `video_1.mp4`).
- **Ação Atômica:** 1 única ação culinária/física com início e fim explícitos por plano (4–8s); evitar "atividade contínua indefinida de mãos".
- **Regra do Positivo:** nunca nomear um objeto proibido dentro do prompt positivo (descrever o que *está* em cena).
- **Sufixo Obrigatório de Vídeo:** `"no on-screen text, no subtitles, no watermark, no dialogue; natural ambient sound only"`.
- **Blender na Fase 2 (Condicional):** Blender 4.x LTS Headless (`blender -b cena.blend -P render.py`) só entra na Fase 2 como *grey-box* estático da cozinha caso a telemetria real da Fase 1 mostre deriva geométrica de cenário acima de 10% nos `Set_Plates`.

---

## 4. QA de Continuidade (`M5` / `T-25`) e Escada Inteligente de Recuperação

### Cascata de Auditoria (Sobre cada Keyframe e 4–6 Frames Amostrados por Clipe)
1. **Pré-Filtro Perceptual Local (US$ 0):** Similaridade de cosseno `DINOv2` / `CLIP` contra os ativos canônicos (`D-15`/`D-16`). Rejeita desvios grosseiros de cor/enquadramento antes de gastar chamada VLM. *(Proibido `ArcFace` em personagens 3D estilizados).*
2. **Auditoria Estruturada por VLM (`Gemini Flash` primário + `Claude Vision` só em baixa confiança):** Pontua `0 / 1 / 2` por atributo crítico:
   - Identidade facial, cabelo, olhos e barba;
   - Figurino exato (ex.: abotoamento duplo 2×3, posição do laço na faixa);
   - **Proporção relativa de altura vs. `DUPLA_Height_Sheet`**;
   - Modelo do fogão e geografia da cozinha vs. `Set_Plates`;
   - Aderência ao `Prop_Kit` e `Hero_Dish`;
   - Contagem de dedos e plausibilidade mão-utensílio;
   - Ausência de texto/legendas borradas (OCR + VLM) e ausência de deriva para fotorrealismo.
   - **Regra de Aceite:** nenhum item crítico `= 0` e pontuação total `>= 85%` (limiares calibrados na Semana 1 sobre 20 quadros rotulados de `video_1.mp4`).

### Escada de Recuperação por Plano (Máx. 2 Regenerações Pagas — Zero Loops Infinitos)
1. **`TRIM_TAIL` (Custo US$ 0):** se o defeito (ex.: mutação de comida) ocorrer apenas no último segundo, cortar a cauda no FFmpeg mantendo duração `>= 2.0s`.
2. **`CONVERSATIONAL_EDIT` (Apenas em `gemini_api`):** 1 tentativa cirúrgica via `previous_interaction_id` do Omni 1.2 com instrução corretiva do VLM.
3. **`REGENERATE` Dirigido (Máx. 2× por plano):** reescreve o prompt injetando o código de erro do VLM (ou simplificando o plano para insert overhead/reação).
4. **`FALLBACK_25D` (Custo US$ 0 — Último Recurso):** animação 2.5D (slow push-in / paralaxe de camadas em `FFmpeg`/`Remotion`) sobre o **keyframe já aprovado**. Se mais de **2 planos** do mesmo episódio caírem no `FALLBACK_25D`, o episódio pausa e notifica `#03`.

---

## 5. Governança PMBOK® 8 Executável (FinOps, Idempotência, Riscos, Config e IA Responsável)

### 5.1 FinOps Dual: *Pre-Flight Cost Gate*, Reservas, CoQ e EVM (`Core_Pipeline_FinOps_Engine`)
- **Estrutura de Orçamento por Reel (55–60s):**
  - **Modo `flow_dropzone`:** Baseline **US$ 1,50** (LLM + VLM QA + Voz + SFX; vídeo nos créditos AI Pro) + Reserva Contingência **US$ 0,50** + Reserva Gerencial **US$ 0,50** = **Teto Duro US$ 2,50/Reel** *(+ assinaturas fixas de música/voz conforme escolha)*.
  - **Modo `gemini_api` (720p→1080p):** Baseline **US$ 8,50** + Reserva Contingência **US$ 3,50** + Reserva Gerencial **US$ 2,00** = **Teto Duro US$ 14,00/Reel** *(com abatimento dos US$ 10/mês GCP do AI Pro no fechamento mensal e teto duro de projeto na consola Cloud/AI Studio)*.
- **Alertas e Trava:** Alerta em **70%** do teto; bloqueio formal `G-04` em **90%**. Toda transação no SQLite armazena valor em `USD`, taxa PTAX `USD/BRL`, categoria **CoQ** (`FIRST_PASS` / `REWORK` / `APPRAISAL_QA`) e métricas **EVM** (`CPI` por episódio).
- ***Pre-Flight Cost Gate* (Triângulo Invertido — Fim de `M3`):** Antes de disparar `M4`, calcula o custo exato previsto (`planos × duração × tarifa vigente`). Se exceder a Baseline, comprime escopo automaticamente (reduz duração de planos secundários ou converte planos de apoio para `FALLBACK_25D`) antes de gastar.

### 5.2 Regra Dura de Idempotência em *Timeout* (Anti-Cobrança Dupla e Anti-Postagem Duplicada)
- Toda chamada paga de mídia e toda chamada de publicação carrega chave única `idempotency_key = "{episode_id}:{shot_id}:{stage}:v{attempt}"`.
- **Proibição Absoluta de Retry Cego em Timeout:** Se uma geração de vídeo ou um `media_publish` do Instagram atingir timeout, o estado no SQLite muda para **`UNKNOWN`** (nunca `FAILED`). O orquestrador **obrigatoriamente reconcilia** o ID/asset no provedor remoto antes de autorizar qualquer reenvio.

### 5.3 Registro de Riscos (`G-06`) e *Assumption Log* (`D-01B`)
- `D-01B` (`Assumption_Log.json`) é criado na `T-01` listando premissas de custo, taxas de API, limites de conta e hardware.
- `G-06` (`Risk_Register.json`) monitora continuamente ameaças e oportunidades:

| ID | Tipo | Risco / Oportunidade | Gatilho de Detecção | Resposta Pré-Aprovada |
| :--- | :--- | :--- | :--- | :--- |
| **R-01** | Ameaça | Descontinuação/reajuste de modelo (ex.: aposentadoria no Flow em 5/12/2026) | Erro 404/deprecação ou alteração na tabela de preços | Trocar `model_id` no `MediaProviderAdapter` sem alterar o núcleo; rodar re-benchmark. |
| **R-02** | Ameaça | Quebra de UI ou bloqueio `"Unusual Activity"` em automação Flow | Erro de seletor ou recusa de atividade incomum | Bloqueio imediato do `flow_mcp_bridge` → fallback para `flow_dropzone` ou `gemini_api`. |
| **R-03** | Ameaça | Erro de física em mãos/alimentos | VLM `< 2` em mãos/comida | Escada `TRIM_TAIL → CONVERSATIONAL_EDIT → REGENERATE → FALLBACK_25D`. |
| **R-04** | Ameaça | Falha de publicação Instagram (`Payload too large >5MB` ou token expirado) | HTTP 400 / código 190 | Uso obrigatório de **Resumable Upload** (`rupload.facebook.com`); cron de renovação de token no dia 45; fallback para envio do MP4 via Telegram. |
| **R-05** | Ameaça | Estouro de RAM/disco local (WhisperX + FFmpeg + DINOv2) | Disco < 15 GB ou jobs simultâneos > 1 | Semáforo `max_concurrent_heavy_jobs = 1`; auto-purge de temporários pós-`T-31` após verificar `SHA-256`. |
| **R-06** | **Oportunidade** | Episódio viral (`3s_Hold > 75%` e `Share_Save > 2×` média em 24h) | Alerta automático em `T-32B` | Priorizar imediatamente `next_ep_hook_seed` na fila para publicar a continuação em < 48h. |

### 5.4 *Configuration Management Ledger* e IA Responsável (PMBOK® 8 — Apêndice X3)
- **`config_fingerprint` obrigatório em todo artefato `D-XX`:** `{git_commit, prompt_template_version, llm_model_id, media_provider_mode, media_model_id, seed, ffmpeg_version}`.
- **8 Pilares de IA Responsável (Apêndice X3.3):**
  1. **Privacidade e Opt-Out de Treino:** usar exclusivamente tier pago das APIs (onde os termos garantem não-treinamento sobre obras inéditas `D-00A`); nunca enviar manuscritos confidenciais em planos gratuitos/Flow com "Help improve" ativado.
  2. **Transparência:** `is_ai_generated: true` obrigatório em `D-48B`; preservação integral de `SynthID` e `C2PA`.
  3. **Accountability Humana:** decisão final e responsabilidade editorial permanecem sempre com `#03` (trilha auditável `G-01`–`G-06`).
  4. **Registro de Elaboração Humana (Copyright):** guardar histórico de aprovações, ajustes de roteiro e direção de `#03` para documentação de autoria.
  5. **Confiabilidade / Anti-Alucinação:** validadores determinísticos `G-03` + `Canon_State_Ledger` + alinhamento forçado de legendas.
  6. **Segurança & Filtros:** sanitizador lexical culinário (evitar falsos positivos de segurança com facas/cortes) e zero exposição pública de serviços locais.
  7. **Mitigação de Viés:** revisão de naturalidade PT-BR e diversidade coerente ao texto original.
  8. **Sustentabilidade Computacional:** *Keyframe-First*, `TRIM_TAIL` antes de regenerar e *Early Termination* para minimizar desperdício de GPU/energia.

---

## 6. Tradução Completa da Stack (`M-01` a `M-43` do Arquivo 07 → Stack Enxuta v2.0)

| IDs (`Arquivo 07`) | Original (Camada 0) | Stack Enxuta MVP v2.0 (Autocontida Python) | Gatilho de Escala |
| :--- | :--- | :--- | :--- |
| **M-01** | ShotGrid / Flow Tracking | **Python `LangGraph` + `SQLite` (modo WAL)** | PostgreSQL (>10 vídeos/semana) |
| **M-02, M-03** | Docs KB / Wiki Canon | **Git + Markdown (`docs/`) + JSON Schema estrito (`Pydantic v2`) + SQLite FTS** | Neo4j / Vector DB |
| **M-04** | Farmerswife / Gantt | **Script Python CPM (`networkx`)** | Dashboard web |
| **M-05** | SyncSketch / RV | **FastAPI UI local (`<video>` c/ notas por timecode) + Bot Telegram/WhatsApp** | Kitsu (open-source) |
| **M-06, M-07, M-08** | Templates Bidding/Story/QA | **Modelos `Pydantic v2` (`D-53B`, `G-01`–`G-06`) + Rubrica VLM + `DINOv2`** | — |
| **M-09** | Final Draft / Fountain | **`.fountain` (texto puro) + parser Python** | — |
| **M-10, M-11** | Storyboard Pro / Photoshop | **Storyboard JSON + `Nano Banana 2.1` (ou Flow stills 0 cr) + `Pillow`** | — |
| **M-12, M-17, M-18, M-21** | OpenUSD / Lentes / Frustum / Blender | **Fase 1:** `Set_Plates` canônicos; **Fase 2 (opcional):** `Blender 4.x LTS Headless CLI` (`bpy`) | Fase 2 se deriva > 10% |
| **M-13, M-14, M-16** | Python/VEX/Rez / pytest / SHA-256 | **Python 3.11–3.12 (`uv`), `pytest`, `pydantic`, `OpenCV`, `FFprobe`, `hashlib`** | CI GitHub Actions |
| **M-15** | RLM/FlexLM + VPN TPN | **`.env` local protegido (nunca comitado) + isolamento de serviços em `127.0.0.1`** | Vault / KMS |
| **M-19, M-20, M-22..M-26** | Maya / Houdini / ZBrush / Renderers | **Substituídos no MVP pelo `MediaProviderAdapter` (`flow_dropzone` / `gemini_api`)** | Apenas perfil Cinema |
| **M-27, M-28, M-29** | OCIO/ACES / Turntable / HDR 1000 nits | **Perfil Rec.709 / sRGB mobile + `.cube` LUT aplicada via `FFmpeg lut3d`** | DaVinci Resolve API |
| **M-30, M-31, M-32** | Nuke / Resolve / Premiere | **`OpenTimelineIO` + `FFmpeg` (filter_complex, Lanczos upscale, LUT, trim, concat)** | Resolve Python API |
| **M-33, M-34** | After Effects / DCP / SRT | **`Remotion` (grátis <=3 pessoas) ou `FFmpeg + libass` (`D-43B` `.ass`/`.srt`)** | — |
| **M-35** | Baton / Vidchecker | **`FFmpeg` (`blackdetect`, `freezedetect`) + `FFprobe` + `OpenCV` (`G-03-R3`)** | — |
| **M-36, M-37** | Pro Tools HDX / Estúdio Vocal | **`Gemini 3.8 Flash TTS` ou `ElevenLabs Starter` (US$ 6/mês comercial) + `WhisperX` (alinhamento forçado)** | ElevenLabs Creator |
| **M-38, M-39** | Estúdio Acústico / Foley / Synths | **Música: `Epidemic Sound Pro/Creator` ou `Lyria 3.5`; SFX: biblioteca licenciada / `ElevenLabs SFX` / `MMAudio`** | — |
| **M-40** | Dolby Atmos / Loudness QC | **`FFmpeg ebur128` (`-14 LUFS`, `-1 dBTP` — `G-03-R4`) + `FFmpeg sofalizer` (HRTF 5D p/ Audiobook)** | — |
| **M-41** | NAS/SAN + Render Farm + Glacier | **Estação local SSD + APIs cloud + `Cloudflare R2` (10 GB grátis, staging 7 dias) + `Google Drive` (5 TB AI Pro)** | Cluster GPU sob demanda |
| **M-42** | ERP/BI + FinOps | **Ledger SQLite (`USD`/`BRL`, CoQ, EVM) + alertas 70%/90% Telegram/WhatsApp + teto GCP** | Metabase |
| **M-43** | Obra Original + Bibliotecas | **`inputs/` + Manifesto de Licenças `G-05` + `Google Fonts` (OFL) + Publicação via **Instagram Graph API (Resumable Upload + Token refresh dia 45)**** | Multi-plataforma (TikTok/YT) |

---

## 7. Os 6 Testes Empíricos Obrigatórios da Semana 1 (Antes de Travar `src/providers/`)

Os 6 itens abaixo são hipóteses que **não devem ser assumidas em código sem validação prática** (custo total < US$ 2, coberto pelos US$ 10/mês GCP do AI Pro):
1. **Tarifa real faturada do `gemini-omni-1.2-flash`:** confirmar na fatura real (720p vs. 360p→1080p) diante da divergência de fontes (~US$ 0,07/s vs. ~US$ 0,10/s) e validar se o upscale 360p→1080p preserva olhos e dedos 3D.
2. **Combinação Keyframe + Referências na API:** testar se a chamada `gemini-omni-1.2-flash` aceita `first_frame` junto com `reference_images` ou se são excludentes como no Flow.
3. **Abatimento dos US$ 10/mês GCP:** validar se o crédito do Google Developer Program abate direto no Vertex AI sem bloqueio de pré-pagamento.
4. **Qualidade PT-BR de Voz:** teste cego do mesmo roteiro culinário em `Gemini 3.8 Flash TTS` vs. `ElevenLabs Starter`.
5. **Instagram Graph API:** validar *Resumable Upload*, confirmar se o parâmetro `is_ai_generated` é exposto no endpoint de publicação e iniciar o *App Review* da Meta desde a Semana 1.
6. **Calibração `DINOv2` + VLM:** rotular manualmente 20 quadros (aprovados/reprovados) de `video_1.mp4` para calibrar os limiares numéricos do `Agent_Continuity_QA_Guardian`.

---

## 8. Estrutura do Repositório Autocontido (`fabrica-transmidia/`)

```text
fabrica-transmidia/
├── docs/                           # 01 (limpo) + 02..07 (Camada 0) + 08 (v2.0) + 09 (v2.0)
├── AGENTS.md                       # Constituição executável para agentes de código (Sprint 1)
├── pyproject.toml                  # Python >=3.11,<3.13 | FastAPI, LangGraph, Pydantic v2, SQLite, pytest
├── .env.example                    # Chaves de API, modo media_provider, webhooks Telegram/WhatsApp
├── src/
│   ├── domain/                     # Schemas Pydantic v2 (D-09, D-53B, D-48B, G-01..G-06, ConfigFingerprint)
│   ├── orchestrator/               # LangGraph 8 Macro-Estágios + SQLite WAL + Idempotência UNKNOWN + Circuit Breaker
│   ├── finops/                     # Pre-Flight Cost Gate + Reservas + CoQ + EVM + IP Clearance
│   ├── agents/                     # 7 Agentes Cognitivos (prompts versionados + structured output)
│   ├── providers/                  # MediaProviderAdapter (flow_dropzone, gemini_api, flow_mcp_bridge)
│   ├── engines/                    # Execução local (ffmpeg_master, whisperx_align, captions_remotion, dinov2_filter)
│   ├── validators/                 # Sanity Checkers G-03 zero-LLM (D-53B, Safe Zones 9:16, Loudness/Tail)
│   ├── notifications/              # Alertas e aprovação HITL via Telegram/WhatsApp
│   └── api/                        # FastAPI + UI leve local de revisão HITL e publicação IG Resumable
└── tests/                          # Suite pytest (integridade do DAG, validadores G-03, dry-run FinOps/Timeout)
```
