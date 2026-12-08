# 08 — Engenharia de Atenção, Retenção Viral e Perfis Transmídia (Camada 0.5)

- **Versão:** 2.0 (Pós-Auditoria PMBOK® 8 + Auditoria Técnica de 7 LLMs + Inspeção do Benchmark `video_1.mp4`)
- **Data de Congelamento:** 04/12/2026
- **Status:** Congelado para Engenharia de Software (Especificação Direta para Agentes de Código)
- **Regra de Integridade:** Este documento estende — sem quebrar — as 32 tarefas (`T-01`–`T-32`), os 69 deliverables (`D-00A`–`D-66`) e as 5 classes de governança (`G-01`–`G-05`) da Camada 0. Agentes de código devem carregar este adendo sempre que o `execution_profile` diferir de `PROFILE_LONGFORM_CINEMA`.

---

## 1. Sistema de Entrega de Valor e Hierarquia Programa vs. Projeto (PMBOK® 8)

Para alinhar a fábrica ao padrão **ANSI/PMI 99-001-2025 (PMBOK® 8)**, o sucesso de cada produção é medido em **duas dimensões independentes**:
1. **Eficiência de Processo (Outputs):** aderência ao teto de custo, prazo, taxa de aprovação na 1ª tentativa (*First-Pass Yield*) e zero falhas de QC (`G-03`).
2. **Efetividade de Resultado (*Outcomes* e prevenção de *Disbenefits*):** retenção real da audiência, compartilhamentos/salvamentos, crescimento serial e proteção contra *disbenefits* (ex.: *shadowban* por falta de declaração de mídia sintética, *strike* de direitos musicais/IP ou fadiga de audiência por *cliffhanger* vazio).

### Hierarquia Canônica de Entidades
- **Portfólio:** Conjunto de livros/IPs e canais operados pela fábrica.
- **Programa (`Book / IP`):** Cada obra original (`D-00A`) instancia um **Programa** único que executa `T-01` + núcleo canônico de `T-04`/`T-07`/`T-08`/`T-10` **uma única vez**, congelando o **`Canon_Package`** imutável (`D-02` IP + `D-09` *Canon State Ledger* + `D-14`/`D-16` *Visual Reference Pack* + `D-20`/`D-21` *Voice Cast IDs*). Possui orçamento de cânone próprio, amortizado pelos produtos filhos.
- **Projeto Filho (`Reel / Audiobook 5D / HQ-Webtoon / Long-form`):** Cada peça audiovisual herda o `Canon_Package` em modo *read-only* e executa apenas as tarefas `ON` ou `ADAPT` do seu perfil transmídia, com orçamento e cronograma próprios.
- **Operações (Pós-`T-31`):** Publicação contínua via `D-48B` (*Handover*), coleta de métricas e comentários (`T-32B`) e retroalimentação estruturada (`D-67`).

---

## 2. Motor de Retenção Híbrido: MrBeast + Veritasium (`D-53B` — Extensão da `T-04`)

Na tarefa `T-04`, antes de redigir o roteiro completo (`D-08`), o `Agent_Canon_Screenwriter` (`#07`) gera obrigatoriamente o artefato **`D-53B` (`Retention_Blueprint.json`)** acoplado ao *Beat Sheet* (`D-53`). Nenhum roteiro social avança para `D-08` sem validação determinística (`G-03`) e crítica (`G-01-R1`).

### 2.1 Combinação dos Dois Eixos de Tensão (Sem Fórmulas Prontas de *Clickbait*)
- **Eixo Narrativo (MrBeast — *"O que vai acontecer?"*):** promessa irresistível, conflito imediato, progressão de acontecimentos/escalada, surpresas (*Rehooks*) e resultado que justifica o tempo investido.
- **Eixo Cognitivo (Veritasium — *"Será que eu entendo isso corretamente?"*):** crença intuitiva incompleta/equivocada, pergunta intrigante, formulação de hipótese pelo espectador, evidência que gera conflito cognitivo e revelação de nova perspectiva.
- **Dois Modos Narrativos conforme a Obra (`D-00A`):**
  - `NON_FICTION / PRACTICAL / PHILOSOPHY`: abre com uma crença comum equivocada (Veritasium) + demonstração prática com aposta/consequência concreta (MrBeast).
  - `FICTION / CULINARY_STORY / BIOGRAPHY`: abre *in media res* num dilema ou exagero concreto (tensão MrBeast — ex.: o marido exagerando nos temperos do quintal) + virada simples e esclarecedora que inverte a expectativa (recompensa cognitiva Veritasium).

### 2.2 Escalonamento Dinâmico dos 6 Componentes por Duração

| Componente | Função Cognitiva / Narrativa | Reel 30s (Curto) | Reel 45–60s (Médio — MVP) | Reel 90–120s (Profundo) |
| :--- | :--- | :--- | :--- | :--- |
| **1. `HOOK`** | Interromper rolagem com conflito visual + frase sem preâmbulo | `00–02s` (1 batida) | `00–03s` (1 batida) | `00–03s` (1 batida) |
| **2. `PROMESSA`** | Definir aposta/risco (MrBeast) ou crença a testar (Veritasium) | `02–05s` | `03–07s` | `03–09s` |
| **3. `PROGRESSAO`** | Escalada de acontecimentos, etapas ou descobertas | `05–12s` (1 bloco) | `07–22s` (2 blocos) | `09–45s` (3–4 blocos) |
| **4. `REHOOK[]`** | Renovar curiosidade / contradizer hipótese antes da queda | `12–19s` (1 *Rehook*) | `22–34s` (2 *Rehooks*) | A cada `18–25s` (3–4 *Rehooks*) |
| **5. `PAYOFF`** | Recompensa emocional + virada cognitiva (permite `BREATHING_ROOM`) | `19–27s` | `34–54s` | Últimos `20–25%` |
| **6. `CONTINUIDADE`** | Próximo interesse serial (`SERIAL_CLIFFHANGER`) ou ponte de loop | `27–30s` | `54–60s` (incl. cartão animado 3–4s) | Últimos `3–5s` |

### 2.3 Estratégia Padrão de Encerramento: `SERIAL_CLIFFHANGER` com Fechamento Duplo
- **Default do MVP:** `ending_strategy = "SERIAL_CLIFFHANGER"` *(com `SEAMLESS_LOOP` suportado via parâmetro em `D-00B`)*.
- **Regra Obrigatória do Fechamento Duplo (`G-01-R1`):** Para evitar rejeição algorítmica por *clickbait* frustrante, **100% da Micro-Promessa** aberta no `HOOK/PROMESSA` do episódio precisa ser resolvida e entregue no `PAYOFF`. Apenas nos últimos **2 a 3 segundos** (`CONTINUIDADE`) abre-se **1 Macro-Tensão** (gancho do próximo episódio/receita/capítulo ou convite concreto ao produto/livro).
- **Extensão Obrigatória de `D-09` (`Canon_State_Ledger`):** Adicionar o array `episode_chain[]` com `ep_id`, `micro_payoff_closed`, `macro_cliffhanger_opened` e `next_ep_hook_seed`. O Episódio `N+1` herda automaticamente `next_ep_hook_seed` do Episódio `N`.

### 2.4 Contrato JSON de `D-53B` (com Fronteira *Anti-Gold Plating* e RTM)

```json
{
  "artifact_id": "D-53B",
  "target_profile": "PROFILE_REEL_VIRAL",
  "duration_target_sec": 55,
  "hybrid_mode": "HYBRID_BEAST_VERITASIUM",
  "source_genre": "FICTION | NON_FICTION | CULINARY_STORY",
  "core_misconception_or_conflict": "Dilema concreto ou crença intuitiva extraída de D-00A",
  "canon_refs": ["D-09#char_01", "D-09#char_02", "D-09#set_cozinha"],
  "ending_strategy": "SERIAL_CLIFFHANGER",
  "micro_promise_closed_in_payoff": "Descrição objetiva da entrega feita no PAYOFF",
  "macro_cliffhanger_opened": "Tensão ou convite concreto aberto nos últimos 2-3s",
  "out_of_scope_constraints": [
    "Proibido lip-sync prolongado de diálogo em close-up",
    "Proibido introduzir utensílio ou cenário fora do Prop_Kit e Set_Plates"
  ],
  "beats": [
    {
      "beat_id": "B01",
      "component": "HOOK",
      "start_sec": 0.0,
      "end_sec": 2.8,
      "tension_axis": "BOTH",
      "visual_disruptor": "Ação física imediata no frame 0 legível no mudo",
      "spoken_line": "Frase direta sem cumprimento nem contexto prévio",
      "pacing_mode": "HIGH_ENERGY | CONTROLLED | BREATHING_ROOM",
      "open_loop_opened": "LOOP_01",
      "open_loop_closed": null,
      "mapped_shot_ids": ["SH-01"]
    }
  ],
  "rtm_traceability": [
    {
      "beat_id": "B01",
      "shot_id": "SH-01",
      "canon_refs": ["D-09#char_01", "D-09#set_cozinha"],
      "qc_gate": "G-01-R2"
    }
  ]
}
```

**Regras Duras Zero-LLM (`G-03` antes de gastar tokens de revisão criativa):**
1. `B01.start_sec == 0.0` e `B01.end_sec <= 3.0`.
2. Proibido iniciar `B01.spoken_line` com saudações ou preâmbulos (*"Olá"*, *"Oi pessoal"*, *"Hoje eu vou falar"*, *"Nesse vídeo"*).
3. Mínimo de blocos `REHOOK`: `1` (até 40s), `2` (41–75s), `3` (76–120s).
4. Todo `open_loop_opened` precisa ter `open_loop_closed` antes do fim (exceto no máximo 1 *loop* serial em `CONTINUIDADE`).
5. Se `ending_strategy == SERIAL_CLIFFHANGER`, `micro_promise_closed_in_payoff` e `macro_cliffhanger_opened` não podem ser vazios.
6. 100% dos `canon_refs` devem existir em `D-09`.
7. Contagem de palavras em PT-BR aderente à janela de duração (`~2.4` a `2.8` palavras/s; ~125–150 palavras para 55s).

---

## 3. Ativos Canônicos Obrigatórios (Correções Empíricas do Benchmark `video_1.mp4`)

A auditoria quadro a quadro e de áudio do vídeo de referência (`video_1.mp4`, 54,7s) identificou 4 defeitos recorrentes de continuidade e acabamento. Para eliminá-los estruturalmente, o **`Canon_Package`** (`D-09`, `D-14`, `D-15`, `D-16`) exige obrigatoriamente estes **4 sub-ativos travados antes da geração de qualquer episódio**:

1. **`DUPLA_Height_Sheet` (em `D-16`):** Os dois protagonistas lado a lado sobre grade métrica com razão de altura explícita (evita oscilação de escala/infantilização nos planos abertos de mesa).
2. **`Set_Plates` + Mapa Top-Down (em `D-15`):** Diagrama espacial da planta de cada um dos 2–3 ambientes fixos + **4 a 6 imagens canônicas vazias por ângulo de câmera** (`WIDE_MASTER`, `TABLE_2SHOT`, `STOVE_SIDE`, `COUNTER_OVERHEAD`, `DOORWAY_REVEAL`) com iluminação fixa (ex.: *golden hour*). Impede que fogão, portas e bancadas troquem de posição entre cortes.
3. **`Prop_Kit` Travado + `Hero_Dish` do Episódio (em `D-15` / `D-10`):** Folha única definindo 1 fogão, 1 frigideira principal, 1 espátula, 1 fouet, 1 tigela e 1 conjunto de pratos reutilizados em todos os episódios. Cada episódio gera apenas **1 imagem-âncora do prato finalizado (`Hero_Dish`)** antes dos planos finais para manter consistência entre o preparo, o empratamento e o encerramento.
4. **`Hands_Sheet` (em `D-16`):** Referência explícita de mãos, antebraço e manga/punho de cada personagem para que inserts fechados culinários nunca exibam "mãos anônimas".

### Regras Invioláveis de Identidade, Áudio e Acabamento do Benchmark
- **Proibição de Fotos de Pessoas Reais:** Jamais enviar fotografias de pessoas reais como imagem de referência para personagens (mesmo se inspirados em pessoas reais). Modelos Google bloqueiam gerações de pessoas reconhecíveis (*prominent/recognizable people*). Utilizar exclusivamente folhas 3D estilizadas originais.
- **Descrição Estética por Atributos (Zero IP de Terceiros):** Descrever o estilo por propriedades observáveis (*3D estilizado cinematográfico, pele com SSS suave, olhos expressivos, luz quente golden hour*) — nunca nomear estúdios ou filmes protegidos por copyright.
- **Narração PT-BR + Cama Musical + Cartão Animado:** O formato padrão mantém **narração expressiva em PT-BR** (em primeira pessoa ou narrador fixo, dispensando *lip-sync* complexo), **cama musical comercial licenciada com *sidechain ducking* sob a voz**, SFX sutis de ação, legendas geradas por **alinhamento forçado sobre o texto conhecido do roteiro (`WhisperX`)**, e **cartão promocional final animado de 3–4 s** (substituindo telas estáticas de 6+ segundos).

---

## 4. Portões Específicos de Mídia Social (Extensão de `G-01` e `G-03`)

| ID do Portão | Tarefa Acoplada | Classe | Execução | Critério Objetivo de Liberação / Bloqueio |
| :--- | :--- | :--- | :--- | :--- |
| **`G-01-R1`** (*Hook, Cognitive Gap & Double-Close Gate*) | `T-04` (*Script Lock*) | `G-01` + `G-03` | Código (`D-53B`) + `Agent_Showrunner_Critic` (HITL no Estágio 1) | 1) Schema `D-53B` 100% válido; 2) Conflito (MrBeast) ou quebra de crença (Veritasium) até `3.0s`; 3) Fechamento Duplo comprovado no `SERIAL_CLIFFHANGER`; 4) Aderência 100% a `D-09` e `out_of_scope_constraints`. |
| **`G-01-R2`** (*Pacing, Mute-Test & Keyframe Gate*) | `T-06` (*Animatic*) / `T-13` (*Keyframes*) | `G-01` + `G-03` | Script de *Timeline* + VLM (HITL no Estágio 1) | 1) Nenhuma janela > `4.0s` sem mudança de estado visual (exceto `BREATHING_ROOM` no `PAYOFF`); 2) **Mute-Test:** legibilidade narrativa nos 5s iniciais sem som; 3) Frame 0 com ação/sujeito visível (proibido *fade-in* preto); 4) 100% dos keyframes aprovados antes de gastar geração de vídeo. |
| **`G-03-R3`** (*9:16 Safe Zones & Kinetic Captions Gate*) | `T-27` (*Motion*) / `T-31` (*Online*) | `G-03` | **100% Determinístico** (`OpenCV` / `FFprobe` / `libass`) | 1) Exatamente `1080x1920` (9:16), `h264 (yuv420p)`, `24` ou `30 fps`, `-movflags +faststart`; 2) Sujeito e legendas na **Interseção Segura Multi-Plataforma** (IG/TikTok/FB/Kwai): topo >= `250px`, base >= `420px`, direita >= `150px`, esquerda >= `60px`; 3) Legendas `D-43B` derivadas de `D-23` (alinhamento forçado), 2–4 palavras/bloco, zona vertical Y `58%–74%`, zero sobreposição facial, contraste WCAG AA (>= 4.5:1). |
| **`G-03-R4`** (*Social Audio, Tail Trim & Loop Gate*) | `T-30` (*Audio QC*) / `T-31` (*Master*) | `G-03` | **100% Determinístico** (`FFmpeg ebur128` + `silencedetect`) | 1) Integrated Loudness `-14.0 ± 1.0 LUFS`; 2) *True Peak* `<= -1.0 dBTP`; 3) *Mono-check* de smartphone sem cancelamento vocal (`300Hz–4kHz`); 4) Zero silêncio morto na cauda (`<= 150ms`; se `SEAMLESS_LOOP`, `<= 80ms` sem estalo na emenda). |

---

## 5. Protocolo de Graduação (`HITL → Autônomo`) e *Early Termination*

### 5.1 Máquina de Estados de Autonomia (Calibrável com *Shadow Mode*)
```json
{
  "autonomy_policy": {
    "current_stage": "STAGE_1_CALIBRATION_HITL",
    "human_gates_stage_1": ["T-04/G-01-R1", "T-06/G-01-R2", "T-31/Master_Release"],
    "hitl_notification_channels": ["telegram", "whatsapp"],
    "shadow_critic_enabled": true,
    "graduation_criteria_to_stage_2": {
      "consecutive_first_pass_approvals": 5,
      "shadow_critic_agreement_rate_min": 0.90,
      "post_publish_3s_hold_rate_avg_min": 0.60
    },
    "stage_2_behavior": "T-04 e T-06 passam para autônomo (Agent_Showrunner_Critic); humano aprova apenas T-31 pré-publicação.",
    "graduation_criteria_to_stage_3_full_auto": {
      "consecutive_t31_first_pass_approvals": 5,
      "zero_visual_or_audio_qc_escapes": true
    },
    "circuit_breaker_rollback_to_stage_1": [
      "3s_hold_rate abaixo de 45% em 2 Reels consecutivos (via T-32B)",
      "Estouro de 90% do teto FinOps (G-04)",
      "3 rodadas de reprovação interna no mesmo portão (trava anti-loop da Camada 0)"
    ]
  }
}
```

### 5.2 Política de *Early Termination* (*Kill / Park Switch* — PMBOK® 8)
Para evitar desperdício em ideias fracas, o sistema pode encerrar ou estacionar um projeto antes de gastar mídia paga:
- **Kill Imediato (Fase 0):** falha em `D-02` (*IP Clearance*) ou falta de licença comercial de trilha/voz.
- **Kill de Roteiro (Fase 1):** se `T-04` reprovar `2x` consecutivas em `G-01-R1` por ausência de conflito real na passagem selecionada da obra, abortar aquele recorte e selecionar outro trecho/receita de `D-00A` (onde o custo de mudança ainda é ~1%).
- **Park de Série (Programa):** se uma série registrar `3` Reels consecutivos com `3s_Hold_Rate < 40%` na `T-32B`, pausar a fila automática e abrir revisão estratégica com `#03`.

---

## 6. *Handover* para Operações (`D-48B`) e Telemetria + *AAR* (`T-32B` / `D-67`)

### 6.1 Pacote de *Handover* Operacional (`D-48B` — Emitido em `T-31`)
`Distribution_Handover_Pack.json` acompanha obrigatoriamente o MP4 master (`D-48`):
- `title_hook`: título curto de capa/feed.
- `cover_frames`: frame-capa `9:16` e recorte `4:5` (grade do perfil) livres de texto cortado.
- `caption_copy`: legenda de postagem contendo o gancho de `CONTINUIDADE` / CTA.
- `hashtags[]` e `episode_chain_ref`: vínculo explícito com o episódio anterior/próximo em `D-09`.
- `ai_disclosure`: **`{"is_ai_generated": true, "reason": "realistic_ai_voiceover_and_synthetic_3d_visuals", "policy": "ALWAYS_DECLARE_NATIVELY"}`** (regra padrão obrigatória para blindar contra *shadowban* e conformidade com Meta/TikTok/YouTube).
- `audio_license_ref`: comprovante de licença comercial da trilha (`G-05`).

### 6.2 Loop Pós-Publicação e *After-Action Review* (`T-32B` → `D-67`)
Executada automaticamente **24h/72h e 7 dias após a publicação**:
1. **KPIs Soberanos (alinhados beat a beat contra `D-53B`):**
   - `3s_Hold_Rate` (meta inicial `>= 65%` / `reels_skip_rate` mínimo) → audita `HOOK`.
   - `Slope_Loss_Per_Beat` → identifica qual `PROGRESSAO` ou `REHOOK` perdeu retenção.
   - `Completion_Rate` (meta `>= 35%` em 50–60s; `>= 55%` em 30s) → audita chegada ao `PAYOFF`.
   - `Rewatch_Ratio` (`avg_watch_time / duration`, meta `> 1.0`).
   - `Share_Save_Rate` → mede valor cognitivo (efeito Veritasium).
2. **Escuta de Stakeholders (Audiência):** ingere amostra de comentários e objeções dos espectadores; perguntas recorrentes viram sementes automáticas de novos roteiros (eixo Veritasium).
3. ***After-Action Review* (AAR — 4 perguntas PMBOK® 8):** *(a) O que era esperado? (b) O que realmente aconteceu? (c) Por que houve desvio? (d) Que regra entra nos próximos episódios?*
4. **Saída (`D-67` — `Retention_Lessons_Ledger.json`):** banco estruturado injetado automaticamente como contexto restritivo em `T-04` e `T-06` dos próximos Reels e consolidado no `D-52` (*Post-Mortem*).

---

## 7. Perfis de Ativação Transmídia sobre o Mesmo Cânone (`D-09`)

A `Matriz_Modulos_Ativos` (`D-04`, criada na `T-02`) recebe `execution_profile` para ativar (`ON`), adaptar (`ADAPT`) ou pular (`BYPASS`) blocos do DAG preservando o mesmo `Canon_Package`:

| Bloco de Tarefas (Camada 0) | `PROFILE_REEL_VIRAL` (MVP 9:16 Keyframe-First) | `PROFILE_AUDIOBOOK_5D_ASMR` (Binaural/Tátil) | `PROFILE_HQ_WEBTOON` (Scroll 9:16 / Páginas) | `PROFILE_LONGFORM_CINEMA` (Camada 0 Integral) |
| :--- | :--- | :--- | :--- | :--- |
| **Fase 0 (`T-01`–`T-03`)** | **ON** (FinOps dual + `D-01B` Premissas + `G-06` Riscos) | **ON** (reuso `D-02` IP) | **ON** (reuso `D-02` IP) | **ON** |
| **`T-04` (Roteiro + Cânone)** | **ADAPT** (+ `D-53B`, `G-01-R1`, `episode_chain`) | **ADAPT** (roteiro auditivo + marcas espaciais 3D/ASMR) | **ADAPT** (roteiro por painéis + balões + *cliffhanger* de scroll) | **ON** |
| **`T-05`–`T-06` (Story/Animatic)** | **ADAPT** (9:16 + `G-01-R2` Mute-Test + *Keyframe-First*) | **BYPASS** | **ADAPT** (`T-05` *Scroll Breakdown*; `T-06` **BYPASS**) | **ON** |
| **`T-07`–`T-09` (Arte/Cor)** | **ADAPT** (`DUPLA_Height_Sheet`, `Set_Plates`, `Prop_Kit`, `Hands_Sheet`, `Show LUT`) | **BYPASS** (apenas capa opcional) | **ON** (Bíblia visual + paleta por capítulo) | **ON** |
| **`T-10`–`T-11` (Voz)** | **ADAPT** (narração PT-BR + alinhamento forçado `WhisperX` → `D-23`) | **ADAPT** (atuação longa, sussurros/proximidade ASMR, múltiplos registros) | **BYPASS** | **ON** |
| **`T-12`–`T-13` (Câmera/Layout)** | **ADAPT** (Seleção de `Set_Plates` + geração/validação de keyframes; Blender só na Fase 2 se deriva > 10%) | **BYPASS** (substituído por Mapa Acústico 360° na `T-29`) | **ADAPT** (enquadramento de painéis sobre `Set_Plates`) | **ON** |
| **`T-14`–`T-21` (3D/Sim/Vídeo)** | **ADAPT (Keyframe-First Video)** — animação via `MediaProviderAdapter` (`flow_dropzone` ou `gemini_api`); `T-19` **BYPASS** | **BYPASS** | **ADAPT** (quadros estáticos em alta resolução sobre referências canônicas) | **ON** |
| **`T-22`–`T-26` (Comp/QA/Cor)** | **ADAPT** (`T-25` via `DINOv2` + VLM + escada `TRIM_TAIL` → `2.5D Fallback`; `T-26` LUT Rec.709 sRGB) | **BYPASS** | **ADAPT** (`T-25` continuidade facial/figurino entre painéis + `T-26` cor de página) | **ON** |
| **`T-27` (Motion/Tipografia)** | **ADAPT** (**ON obrigatório:** Legendas cinéticas `D-43B` + cartão animado 3–4s + `G-03-R3`) | **BYPASS** | **ADAPT** (**ON obrigatório:** *Lettering*, balões, onomatopeias em *Safe Zone*) | **ON** (Sob Demanda) |
| **`T-28`–`T-30` (Áudio/Mix)** | **ADAPT** (cama musical licenciada + *ducking* + SFX + `-14 LUFS` `G-03-R4`) | **ADAPT (Núcleo Principal):** Trilha imersiva + **Foley ASMR** (`T-29` **ON**) + **Binaural HRTF 5D** (`FFmpeg sofalizer`, `-16/-18 LUFS`) | **BYPASS** | **ON** |
| **`T-31`–`T-32` + `T-32B`** | **ADAPT** (`MP4 1080×1920` + `D-48B` + *Resumable Upload* + `T-32B` Retenção/AAR) | **ADAPT** (`WAV/FLAC` binaural + `MP3/M4B` capítulos + RSS/Audible) | **ADAPT** (`PNG/WebP` fatiado Webtoon + `CBZ/PDF` + `T-32B` leitura) | **ON** (`DCP/IMF`) |
