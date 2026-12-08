
Inventário exaustivo de **todos os 69 artefatos produtivos** (`D-00A/B/C` + `D-01` a `D-66`) que transitam pela Fábrica de Animação e Vídeo 3D, estruturados como um **Grafo Acíclico Direcionado (DAG)** auditado, sem _deadlocks_ e sem artefatos órfãos. _(Os artefatos transversais de governança `G-01` a `G-05` estão detalhados no Arquivo 06)._

---

## 1. Topologia Completa do Grafo de Dependências (DAG)

### Tronco Inicial (Sequencial Bloqueante)

```
[Entradas Externas] D-00A + D-00B + D-00C
  └──> T-01 (Greenlight): D-01 + D-02 + D-03
        ├──> T-02 (Schedule Lock): D-04 + D-05 + D-64(inicial)
        ├──> T-03 (Infra Ready): D-06 + D-07
        └──> T-04 (Script Lock / Braintrust): D-53 -> D-08 + D-09(Canon) + D-10
              └──> T-05 (Boards Approved): D-54 -> D-11
                    └──> T-06 (Animatic Lock / Braintrust): + D-55 -> D-12 + D-13 + D-09(upd)
```

### Bifurcação em 4 Ramos Paralelos Pós-`T-06` (_Animatic Lock_)

- **Ramo A — Identidade Visual & Arquitetura de Cor:** `D-01 + D-09 + D-10 + D-12` ──> `T-07` (`D-14`, `D-15`, `D-56`, `D-59[Env/Prop]`) └──> `T-08` (`D-16`, `D-17`, `D-59[Char]`) └──> `T-09` (`D-18`, `D-19[Show LUT/OCIO]`, `D-57`)
- **Ramo B — Identidade Sonora & Voz Travada (Bloqueante para Animação):** `D-08 + D-09 + D-12 + D-16` ──> `T-10` (`D-20`, `D-21`, `D-58[Briefs]`) └──> `T-11` (`D-58[Takes]`, `D-22[Voice Lock]`, `D-23[Fonemas]`)
- **Ramo C — Cinematografia Virtual & Layout 3D (Desbloqueado por `D-59`):** `D-12 + D-13 + D-15 + D-16 + D-22 + D-59` ──> `T-12` (`D-24`, `D-25`) └──> `T-13` (`D-26`, `D-27`, `D-28[Frustum Report]`)
- **Ramo D — Tech Core & Ativos 3D (Desbloqueado por `D-28` e `D-60`):** `D-06 + D-14 + D-17 + D-19 + D-24 + D-57` ──> `T-14` (`D-29`, `D-30`, `D-60[Master AOV/Nuke]`) `D-15 + D-16 + D-17 + D-28 + D-29` ──> `T-15` (`D-31[Hi-Res]`, `D-61[Static Groom/Cloth]`, `D-62`) ├──> `T-16` (`D-32[Lookdev]`, `D-62`) └──> `T-17` (`D-33[Rig Lock]`)

### Convergência 1 — Performance, _Picture Lock_ e Simulações

```
D-22(Voice) + D-23(Fonemas) + D-26/D-27(Layout) + D-33(Rig)
  └──> T-18 (Animation / Picture Lock): D-34(Anim Caches) + D-62 + D-63(Picture Lock)
        ├──> T-19 (Crowds - Sob Demanda): D-35 + D-62
        ├──> T-20 (CFX - usa D-61): D-36 + D-62
        └──> T-21 (VFX - usa D-60): D-37 + D-62
```

### Convergência 2 — Pipeline Final de Imagem (Paralelo à Convergência 3)

```
D-09(Canon) + D-26 + D-27 + D-31 + D-32 + D-34 + D-35 + D-36 + D-37
  └──> T-22 (Assembly Pass): D-38 + D-62
        └──> T-23 (Lighting Lock - usa D-18/D-19/D-57/D-60): D-39 + D-62
              └──> T-24 (Comp Lock - usa D-24/D-43[FUI]/D-56/D-60): D-40 + D-62
                    └──> T-25 (Visual QC Pass - usa D-09/D-14/D-16): D-41
                          └──> T-26 (Color Lock - usa D-18/D-19/D-63): D-42 + D-66(Cor)
[Em paralelo sob demanda] D-03 + D-04 + D-14 + D-64 ──> T-27 (Graphics Lock): D-43 + D-64(Fontes)
```

### Convergência 3 — Pós-Produção Final de Áudio (Paralelo à Convergência 2 pós-`D-63`)

```
D-20(Sonic Bible) + D-22(Voice) + D-63(Picture Lock)
  ├──> T-28 (Music Lock): D-44(Music Stems + Cue Sheet) + D-65(Music Ref)
  └──> T-29 (Sound Lock - usa D-14/D-62[FX]/D-65): D-45(SFX + Foley Stems)
        └──> T-30 (Audio QC Pass): D-46(Final Master Mix) + D-47(M&E + Splits) + D-66(Áudio)
```

### Convergência Global e Encerramento

```
D-03 + D-42(Color) + D-43(Graphics) + D-46(Master Mix) + D-47(M&E)
  └──> T-31 (Master Release): D-48(Final Masters Package) + D-49(Global QC + SHA-256)
        └──> T-32 (Project Close - usa D-07/D-21/D-44/D-66): D-50(Cold Archive) + D-51(DRE/Direitos) + D-52(Post-Mortem)
```

---

## 2. Entradas Externas Primárias (Inputs do Solicitante — Pré-`T-01`)

|ID|Deliverable (Entrada Externa)|Formato Padrão|Origem / Provedor|Consumidores (Tarefas)|Natureza|
|---|---|---|---|---|---|
|**D-00A**|Obra Original em Texto Completo (livro, conto, sinopse ou transcrição de história contada)|`.txt` / `.md` / `.pdf` / `.docx`|Solicitante / Usuário|T-01, T-04|Input Primário Obrigatório|
|**D-00B**|Parâmetros do Solicitante (duração-alvo, formato de saída, público-alvo, teto de orçamento/prazo)|`.json` / `.md`|Solicitante / Usuário|T-01, T-02|Input Primário Obrigatório|
|**D-00C**|Documentos de Titularidade / Comprovantes de Direitos Autorais da Obra|`.pdf`|Solicitante / Jurídico|T-01|Input Condicional (Obrigatório se obra não for de domínio público/própria)|

---

## 3. Deliverables Principais de Produção (`D-01` a `D-52`)

|ID|Deliverable (Artefato)|Formato Padrão|Produtor (Tarefa / Cargos)|Consumidores (Tarefas)|Portão (_Gate_ `G-01`)|
|---|---|---|---|---|---|
|**D-01**|Manifesto Criativo do Projeto|`.md` / `.pdf`|T-01 / #01, #02|T-02, T-04, T-07|_Greenlight_|
|**D-02**|Relatório de _IP Clearance_ (Direitos)|`.pdf`|T-01 / #45|T-02, T-04, T-32|_Greenlight_ _(Bloqueante)_|
|**D-03**|Orçamento Mestre & Matriz de _Deliverables_|`.xlsx` / `.json`|T-01 / #03|T-02, T-03, T-09, T-26, T-27, T-30, T-31, T-32|_Greenlight_|
|**D-04**|_Master Schedule_ (CPM) & Matriz de Módulos Ativos|`.json` / Gantt|T-02 / #04, #05|T-03, T-19, T-27, T-29, T-32|_Schedule Lock_|
|**D-05**|_Booking & Execution Queue Board_|DB / Tracker|T-02 / #06|T-03 a T-31 (todas)|_Schedule Lock_|
|**D-06**|_Naming & Schema Spec_ + Log de _Smoke Test_|`.md` / `.log`|T-03 / #19|T-14 e todos _publishers_|_Infra Ready_|
|**D-07**|_Render Queue Config_ & _Cost Telemetry Dashboard_|Config / Dashboard|T-03 / #44, #45|T-14, T-21, T-23, T-32|_Infra Ready_|
|**D-08**|Roteiro Master Versionado + _Director’s Treatment_|`.fountain` / `.pdf`|T-04 / #07, #02|T-05, T-06, T-10, T-11|_Script Lock_|
|**D-09**|Bíblia Narrativa Canônica & _Canon State Ledger_|`.json`|T-04 / #07, #34 _(atualizado T-06+)_|T-05, T-07, T-08, T-10, T-13, T-22, T-25|_Script Lock_ _(Vivo)_|
|**D-10**|Lista Oficial de _Assets_ Narrativos|`.csv` / `.json`|T-04 / #07|T-02 _(re-baseline)_, T-07, T-08|_Script Lock_|
|**D-11**|Painéis de Storyboard (camadas) + _Shot List_ Inicial|`.sbp` / `.png` / `.csv`|T-05 / #09, #08|T-06|_Boards Approved_|
|**D-12**|_Story Reel / Animatic Locked_|`.mov` (TC burn-in)|T-06 / #10|T-07, T-09, T-10, T-11, T-12|_Animatic Lock_|
|**D-13**|Pacote _Turnover 2D_ (`EDL / XML / AAF / Shot List`)|`.edl` / `.xml` / `.csv`|T-06 / #10|T-02 _(re-baseline)_, T-12, T-13|_Animatic Lock_|
|**D-14**|_Art Bible_ & _Hero Styleframes_|`.pdf` / `.png` / `.exr`|T-07 / #11|T-08, T-09, T-14, T-16, T-21, T-25, T-27, T-29|_Env Art Lock_|
|**D-15**|_Environment Concepts_, Plantas Métricas & _Prop Call-outs_|`.png` / `.pdf`|T-07 / #12|T-09, T-12, T-15|_Env Art Lock_|
|**D-16**|_Character Line-up_, _Model_, _Expression_ & _Pose Sheets_|`.png` / `.pdf`|T-08 / #13|T-10, T-12, T-15, T-17, T-25|_Char Art Lock_|
|**D-17**|Especificação de Figurino e _Groom_ (`CHAR_Costume_Groom`)|`.pdf`|T-08 / #13|T-14, T-15, T-16, T-20|_Char Art Lock_|
|**D-18**|_Master Color Script_ & _Sequence Lighting Keys_|`.pdf` / `.png`|T-09 / #14, #30|T-16, T-23, T-26|_Color Pipeline Lock_|
|**D-19**|_Show LUT_ Oficial + Pacote `OCIO / ACES`|`.cube` / `.ocio`|T-09 / #35, #19|T-14, T-16, T-23, T-24, T-26|_Color Pipeline Lock_|
|**D-20**|_Sonic Bible_ & _Audio Spotting Sheet_|`.pdf` / `.xlsx`|T-10 / #37|T-28, T-29|_Casting Lock_|
|**D-21**|_Casting_ Final Aprovado (titulares e reservas)|`.json`|T-10 / #39, #37|T-11, T-32|_Casting Lock_|
|**D-22**|_Locked Voice Tracks_ + _Animatic_ Atualizado|`.wav` (48k/24b) / `.mov`|T-11 / #39, #40, #10|T-12, T-13, T-18, T-28, T-29, T-30|_Voice Lock_ _(Bloqueante)_|
|**D-23**|Transcrição de Fonemas & _Voice Ref Video_|`.json` / `.mov`|T-11 / #39|T-18 (_Lip-Sync_)|_Voice Lock_|
|**D-24**|_Camera Bible Master_|`.pdf`|T-12 / #15|T-13, T-14, T-24, T-25|_Previs Approved_|
|**D-25**|_Previs Validation Clips_ (com HUD de lente)|`.mov`|T-12 / #16|T-13|_Previs Approved_|
|**D-26**|Câmeras 3D Travadas (`SHOT_Camera_Locked`)|`.usd` / `.abc`|T-13 / #16|T-18, T-20, T-21, T-22|_Layout Lock_|
|**D-27**|Cenas Base de Layout + _Layout Edit_ (`Turnover 3D`)|`.usd` / `.mov` / `.xml`|T-13 / #16, #10|T-18, T-19, T-21, T-22|_Layout Lock_|
|**D-28**|_Frustum Optimization Report_ (`Hero/Mid/Far/Out`)|`.json`|T-13 / #16|T-15 _(poda de escopo 3D)_|_Layout Lock_|
|**D-29**|_Tech Spec 3D Master_ & Protótipos R&D / _HDAs_|`.md` / `.hda`|T-14 / #17, #18|T-15, T-17, T-21|_Tech Ready_|
|**D-30**|_Pipeline Sanity Checkers_ Automatizados|Scripts Python|T-14 / #19|T-15 a T-24 _(todos publishers)_|_Tech Ready_|
|**D-31**|Malhas 3D _Hi-Res_ Limpas + Mapas de _Baking_|`.usd` / `.exr`|T-15 / #21, #20|T-16, T-17, T-22|_Model Lock_|
|**D-32**|Texturas UDIM (`.tx`) + Redes de _Shaders_|`.tx` / `.usd` / `.mtlx`|T-16 / #22|T-19, T-22|_Lookdev Lock_|
|**D-33**|_Animation Rigs_ + _ROM Tests_ + _Control Guides_|`.ma` / `.usd` / `.pdf`|T-17 / #23|T-18|_Rig Lock_|
|**D-34**|_Animation Caches_ (com _preroll_ 20–50 frames)|`.usd` / `.abc`|T-18 / #25, #24|T-19, T-20, T-21, T-22|_Animation Lock_|
|**D-35**|_Crowd Caches_ Instanciados _(Módulo Sob Demanda)_|`.usd` / `.abc`|T-19 / #26 _[Leaf]_|T-22|_Crowd Lock_|
|**D-36**|_CFX Caches_ (_Cloth_, _Groom_ e _Shot Sculpt_)|`.usd` / `.abc`|T-20 / #27|T-22|_CFX Lock_|
|**D-37**|_VFX Caches_ + _FX Shader Specs_ + _FX Required AOVs_|`.vdb` / `.usd` / `.json`|T-21 / #28|T-22, T-23|_VFX Lock_|
|**D-38**|Cena Mestre Montada + Manifesto de Versões USD|`.usd` / `.json`|T-22 / #29|T-23|_Assembly Pass_|
|**D-39**|_Master Lighting Rigs_ + _Multi-Layer EXRs_ (ACEScg)|`.usd` / `.exr`|T-23 / #30, #31, #44|T-24|_Lighting Lock_|
|**D-40**|_Nuke Scripts_ + _Comped Shots_ Lineares (ACEScg)|`.nk` / `.exr`|T-24 / #33, #32|T-25|_Comp Lock_|
|**D-41**|_Finaled Shots_ + _Continuity & Finaling Audit Report_|`.exr` / `.json`|T-25 / #34|T-26|_Visual QC Pass_ _(Bloqueante)_|
|**D-42**|_Graded Master Plates_ (HDR/DV, P3, SDR) + QC Cor|`.exr` / `.mov` / `.xml`|T-26 / #35|T-31|_Color Lock_|
|**D-43**|_Title/Credit/FUI Plates_ (com _alpha_) + _Templates_ _(Sob Demanda)_|`.exr` / `.mov` / `.mogrt`|T-27 / #36 _[Leaf]_|T-24 _(FUI)_, T-31 _(Títulos)_|_Graphics Lock_|
|**D-44**|_Music Stems Master_ + _Official Music Cue Sheet_|`.wav` (48k/24b) / `.xlsx`|T-28 / #38|T-30, T-32 _(direitos)_|_Music Lock_|
|**D-45**|Sessão Sound Design + _SFX Stems_ + _Foley Stems_ + _Cue Sheet_|`.wav` (48k/24b) / `.ptx`|T-29 / #41, #42 _[Leaf]_|T-30|_Sound Lock_|
|**D-46**|_Final Master Mix_ (Atmos/5.1/Stereo) + _Loudness QC_|`.wav` / `.bwf` / `.pdf`|T-30 / #43|T-31|_Audio QC Pass_ _(Bloqueante)_|
|**D-47**|_M&E International Mix_ + _Printmasters/Splits_ (`DX/SFX/MX`)|`.wav` (48k/24b)|T-30 / #43|T-31, T-32|_Audio QC Pass_|
|**D-48**|_Final Masters Package_ (DCP/IMF/ProRes/Web/_Textless_/SRT)|DCP / `.mov` / `.mp4` / `.srt`|T-31 / #10|Distribuição & T-32|_Master Release_|
|**D-49**|Certificado de QC Global + Checksums `SHA-256`|`.pdf` / `.json`|T-31 / #10, #34|T-32|_Master Release_|
|**D-50**|_Cold Archive_ Verificado + Manifesto `SHA-256`|S3 Glacier / LTO / `.json`|T-32 / #44, #19|Governança Permanente|_Project Close_|
|**D-51**|DRE _Actual vs. Budget_, _Unit Economics_ & Matriz Direitos|`.xlsx` / `.json`|T-32 / #45|#03, Projetos Futuros|_Project Close_|
|**D-52**|_Post-Mortem_ e _Backlog_ de Melhorias da Fábrica|`.md`|T-32 / #04, #01|Próximo Ciclo da Fábrica|_Project Close_|

---

## 4. Artefatos de Trabalho, Intermediários e de Desbloqueio (`D-53` a `D-66`)

Estes **14 deliverables complementares** garantem 100% de rastreabilidade entre passos intermediários, eliminando os dois _deadlocks_ e todos os _inputs_ órfãos detectados na auditoria.

|ID|Deliverable Intermediário / de Desbloqueio|Formato Padrão|Produtor (Tarefa / Cargos)|Consumidores (Tarefas)|Função Crítica no Grafo|
|---|---|---|---|---|---|
|**D-53**|_Beat Sheet_ e Escaleta Narrativa|`.md` / `.pdf`|T-04 / #07|T-04 _(validação pré-diálogo)_|Valida estrutura dramática antes da escrita completa.|
|**D-54**|_Sequence Handout_, _Thumbnails_ e Notas de _Pitch_|`.pdf` / `.png`|T-05 / #08, #09|T-05, T-06|Guia de encenação antes do acabamento dos _boards_.|
|**D-55**|Pacote de Áudio Guia (_Scratch Dialogue_, SFX e Música Temp)|`.wav` (48k/24b)|T-06 / #37, #41|T-06 (_Animatic_)|Alimenta ritmo e _timing_ do _Story Reel_ 2D.|
|**D-56**|_Material Reference Guides_ e _Matte Paintings_ 2D _(sob demanda)_|`.png` / `.exr` / `.pdf`|T-07 / #12|T-16 (Lookdev), T-24 (Comp)|Formaliza dono de referências táteis e _matte paintings_.|
|**D-57**|_Color Pipeline Spec_ (exposição, _white point_, alvos HDR/SDR)|`.md`|T-09 / #35, #30|T-14, T-16, T-23, T-26|Regra técnica imutável da ciência de cor da obra.|
|**D-58**|_Casting Briefs_, _Shortlists_, _Recording Script_ e _Raw Voice Takes/Efforts_|`.pdf` / `.wav`|T-10 & T-11 / #39, #40 _[Leaf]_|T-11 (_Comping_), T-30 (ADR)|Formaliza I/O completo do _Leaf Node_ Ator de Voz (#40).|
|**D-59**|_Blockout Proxies_ em Escala Real (`Env/Prop/Char`)|`.usd` / `.abc`|T-07 & T-08 / #12, #21|T-12 (Previs), T-13 (Layout)|**Resolve Deadlock 1:** destrava Layout antes da `T-15`.|
|**D-60**|_Master AOV Spec_ & _Master Nuke Template_ Inicial|`.json` / `.nk`|T-14 / #32|T-21 (VFX), T-23 (Lighting), T-24|**Resolve Deadlock 2:** destrava Lighting antes da `T-24`.|
|**D-61**|_Static Groom & Cloth Master Assets_ (setup estático)|`.usd` / `.hip` / `.ma`|T-15 / #27, #21|T-16 (_Groom Lookdev_), T-20|Formaliza ativo-ponte entre Modelagem e Simulação CFX.|
|**D-62**|_Animation Style Bible Tests_ + _Playblasts / Turntables / Slap Comps_|`.mov` (HUD TC)|T-15, T-16, T-18 a T-24|_Dailies_, T-25 (`Comp_LUT`), T-29 (`FX_SlapComp`)|Artefatos visuais leves de revisão rápida em _dailies_.|
|**D-63**|_Picture Lock Master Cut_ (`Editorial Cut` + `EDL/XML` + _Change Lists_)|`.mov` / `.edl` / `.xml`|T-18 / #10|T-26 (Cor), T-28, T-29, T-30|Destrava simultaneamente Áudio Final e conformação de Cor.|
|**D-64**|Lista Oficial de Créditos, Textos e Pacote de Fontes Licenciadas|`.md` / `.otf`/`.ttf`|T-02 & T-27 / #03, #05, #36|T-27 (Motion), T-31 (Online)|Garante conformidade contratual e licenciamento tipográfico.|
|**D-65**|_Music Full Reference Mix_ e Demos de _Leitmotifs_|`.wav`|T-28 / #38|T-28 _(aprovação)_, T-29 _(ref. Sound)_|Sincroniza escolhas acústicas entre Compositor e Sound Designer.|
|**D-66**|Sessões Mestras Consolidadas de Cor e Áudio (para arquivamento)|`.drp` / `.ptx`|T-26 (#35) & T-30 (#43)|T-32 (_Cold Archive_)|Garante 100% de reprodutibilidade futura da obra.|

---

## 5. Resumo de Validação de Integridade do Grafo

- **Total de Nós Produtivos:** 69 deliverables (`3` entradas externas + `52` entregáveis mestres + `14` artefatos intermediários/de desbloqueio).
- **Artefatos Órfãos:** **0** (todo _input_ listado em `T-01`–`T-32` possui um produtor explícito nesta tabela ou entra via Solicitante `D-00A/B/C`).
- **Ciclos / Deadlocks:** **0** (grafo estritamente acíclico — pronto para tradução direta em máquina de estados ou orquestrador DAG).