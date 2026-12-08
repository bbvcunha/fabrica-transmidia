
Inventário consolidado de **todo o ecossistema de software, hardware, infraestrutura, templates e insumos** citados nas 32 tarefas (incluindo os 22 itens complementares identificados na auditoria — **100% de paridade** com o Arquivo 04). Cada item já está classificado pelo seu modo de integração na futura fábrica de software agêntica.

---

## 1. Orquestração, Estado, Planejamento e Documentação

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-01**|Autodesk Flow Production Tracking (`ShotGrid`) / Orquestrador Central|T-01 a T-03, T-05, T-06, T-13, T-15 a T-25, T-32|#03, #04, #05, #06, #19, Supervisores|**Banco de Estado Único (State Machine / DB)** + API de despacho de tarefas.|
|**M-02**|Repositório Central de Documentos & _Knowledge Base_ (Lições Aprendidas)|T-01, T-32|#01, #03, #04, #05|Armazenamento versionado (Git/Markdown) de Manifestos, Bíblias, Atas e _Post-Mortems_.|
|**M-03**|Banco Canônico Estruturado (`Wiki / JSON State Ledger`)|T-04, T-06, T-09, T-13, T-22, T-25|#05, #07, #19, #34|**Memória Canônica Compartilhada (Graph/JSON DB)** anti-_drift_ de continuidade.|
|**M-04**|Ferramenta de Gantt / Caminho Crítico (CPM) e Alocação (`Farmerswife` / mapa de capacidade)|T-02|#04, #05, #06|Motor determinístico de cálculo de caminho crítico (CPM) e filas de recursos.|
|**M-05**|`SyncSketch` / `RV` / Player de Revisão por Timecode|T-05, T-06, T-18, T-23, T-24, T-25|#01, #02, #08, #24, #30, #32, #34|**Interface de Dailies & Aprovação** (anotações e _draw-overs_ indexados por frame).|

---

## 2. Templates, Frameworks e Checklists Operacionais

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-06**|Matriz de _Bidding / Unit Economics_, Checklist Jurídico de IP e Modelos Contratuais (Voz/Música)|T-01, T-10|#03, #37, #45|Schemas estruturados de validação econômica e _compliance_ legal de direitos.|
|**M-07**|Matriz de Arco Dramático, _Audio Spotting Sheet_, _Music Cue Sheet_ e _Foley Cue Sheet_|T-04, T-10, T-28, T-29|#07, #37, #38, #41, #42|Templates estruturados (JSON/CSV) que padronizam passagens entre Story e Áudio.|
|**M-08**|Checklist de Auditoria Visual e Canônica (QA)|T-25|#34|Matriz de regras executáveis do futuro Agente Crítico de Continuidade e Finaling.|

---

## 3. Roteiro e Pré-Produção 2D

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-09**|`Fountain` / `Final Draft`|T-04, T-10, T-11|#02, #07, #08, #39|**Formato Estruturado de Roteiro** (`Fountain` é texto puro, ideal para parsing/geração por LLM).|
|**M-10**|`Toon Boom Storyboard Pro` / Gerador Sequencial Estruturado de _Storyboard_|T-05, T-06|#08, #09|Motor de decupagem visual 2D com camadas (`FG/MG/BG`) e metadados de plano.|
|**M-11**|`Adobe Photoshop` / `Procreate`|T-05, T-07, T-08, T-09, T-27|#09, #11, #12, #13, #14, #36|Criação de _concepts_, _styleframes_, _color scripts_, _matte paintings_ e _paint-overs_.|

---

## 4. Pipeline, Intercâmbio de Dados, Testes e Segurança

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-12**|`OpenUSD` (Universal Scene Description) + `Alembic` + `OpenVDB`|T-03, T-13 a T-23, T-32|#16 a #19, #21 a #31|**Protocolo Universal de Intercâmbio 3D** (edição em camadas não-destrutiva por múltiplos agentes).|
|**M-13**|`Python` / `VEX` / `C++` / `Git` / `Docker` / `Rez`|T-03, T-14, T-17, T-19, T-21, T-22|#18, #19, #23, #26, #28, #44|**Camada Determinística de Execução** (_publishers_, _loaders_, automações e ambientes reprodutíveis).|
|**M-14**|Framework de Testes Automatizados de Cena (`pytest` / Validadores USD / CI-CD)|T-14, T-15 a T-24|#18, #19|Motor determinístico dos _Sanity Checkers_ (`D-30`) — validação zero-token antes de _dailies_.|
|**M-15**|Servidor de Licenças Flutuantes (`RLM / FlexLM`) e `VPN` / Acessos Criptografados (TPN)|T-03, T-32|#44|Gestão automatizada de _seats_ de software e blindagem de segurança de dados.|
|**M-16**|Sistema de Manifesto e Verificação de Integridade (`SHA-256`)|T-31, T-32|#10, #19, #44|Auditoria criptográfica obrigatória de _masters_ finais e arquivamento frio.|

---

## 5. Cinematografia Virtual, Layout 3D e _Previs_

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-17**|Biblioteca de Lentes Virtuais Físicas e _Proxy Meshes_ Leves (manequins/caixas métricas)|T-12, T-13|#15, #16, #21|Parâmetros ópticos padronizados da _Camera Bible_ e bloqueio espacial ultraleve.|
|**M-18**|`Camera Frustum Analyzer` e Visualizador `Viewport / Hydra`|T-13, T-22|#16, #29|Cálculo determinístico de visibilidade de cena (_culling_ de escopo 3D fora de quadro).|

---

## 6. Produção 3D (DCCs), Escultura, Tecido, _Groom_, _Crowds_ e Textura

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-19**|`Autodesk Maya` (+ `mGear`, `AnimBot`, `Studio Library`, `nCloth`, `XGen`, `Yeti`)|T-07, T-12 a T-20, T-22, T-23|#15 a #25, #27, #29 a #31|**DCC Principal de Layout, Rigging, Animação e CFX** (automatizável via `mayapy` headless).|
|**M-20**|`SideFX Houdini` (+ `Solaris`, `Vellum`, `Groom`, `Pyro`, `FLIP`, `RBD`, `POPs`, `Crowds`)|T-14, T-15, T-19 a T-23|#17, #18, #26 a #31|**Motor Procedural Central** (R&D, FX, CFX, Crowds, USD Assembly e Lighting via `hython`).|
|**M-21**|`Blender` / `Unreal Engine`|T-07, T-08, T-12, T-15, T-27|#12, #13, #15, #16, #21, #36|**DCC Ágil / Previs em Tempo Real** (Blender possui API Python headless leve e sem custo de licença).|
|**M-22**|`ZBrush` / `Marvelous Designer` / `SpeedTree` / `RizomUV`|T-08, T-15, T-20|#13, #20, #21, #27|Especialistas de escultura orgânica, moldes de vestuário simulável, vegetação e UVs/UDIMs.|
|**M-23**|`Substance 3D Painter` & `Designer` / `Mari` / `MaterialX`|T-16|#22|Sistema de texturização UDIM e materiais PBR portáveis (`MaterialX`) entre renderizadores.|
|**M-24**|Sistema de _Blendshapes_ `FACS`|T-17|#23|Padrão universal de unidades de ação facial para _lip-sync_ e atuação automatizável.|
|**M-25**|`Golaem` / `Miarmy` _(alternativas dedicadas a Houdini Crowds)_|T-19|#26|Motores especializados sob demanda para simulação comportamental de multidões (_Leaf Node_).|

---

## 7. Renderização e Ciência de Cor

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-26**|`Arnold` / `Redshift` / `Karma` (Path-Traced Renderers)|T-14, T-16, T-21, T-23|#17, #18, #22, #28, #30, #31|Motores de renderização física _multi-layer EXR_ executados em lote na _render farm_.|
|**M-27**|`OpenColorIO (OCIO)` / `ACES 1.3+` / `Show LUT` (`.cube`)|T-09, T-14, T-16, T-23, T-24, T-26|#14, #19, #22, #30, #32, #35|**Padrão Global Imutável de Cor** injetado automaticamente em todos os softwares/agentes.|
|**M-28**|Cena Padronizada de _Lookdev Turntable_ (`Macbeth Chart` + Esfera Cinza 18% + Cromada)|T-09, T-16|#14, #22, #30, #35|Ambiente determinístico de calibração PBR/ACES para validação objetiva de todo _asset_.|
|**M-29**|Monitores de Referência Calibrados (`HDR 1000 nits / P3 / Rec.709`) ou Perfis de Referência|T-09, T-26|#14, #30, #35|Garantia de fidelidade tonal física na validação humana de luz e _Color Grading_.|

---

## 8. Pós-Produção, Composição, Grading, Grafismos e QC de Vídeo

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-30**|`Foundry Nuke` / `NukeX` / `Nuke Studio` (+ `Deep Comp`, `Cryptomatte`, `Z-Defocus`, `OpticalGlow`, `FilmGrain`, `2D Paint/Warp/Deflicker`)|T-14, T-21, T-23, T-24, T-25|#28, #31, #32, #33, #34|**Motor Nodal de Composição e Finaling** (100% automatizável via templates `.nk` e Python CLI).|
|**M-31**|`DaVinci Resolve Studio` / `Baselight` (+ Ferramentas de Análise/_Trim_ `Dolby Vision`)|T-06, T-09, T-12, T-13, T-18, T-25, T-26, T-31|#10, #16, #34, #35|Grading HDR/Dolby Vision/P3/SDR, conformação `EDL/XML` e masterização _online_ (API Python).|
|**M-32**|`Adobe Premiere Pro` / `Avid Media Composer`|T-06, T-12, T-13, T-18, T-31|#10, #16|Montagem narrativa contínua (_Animatic_ ao _Picture Lock_) e emissão de _turnovers_ `EDL/XML/AAF`.|
|**M-33**|`Adobe After Effects` / `Illustrator` / `Cinema 4D`|T-27|#36|Geração de títulos, créditos, FUI e _templates_ parametrizados (`MOGRT`/JSON) de localização.|
|**M-34**|Gerador de DCP (`DCP-o-matic` / `EasyDCP`) e Ferramentas de Legendagem (`SRT / VTT / TTML`)|T-31|#10|Empacotamento cinematográfico oficial (DCP) e geração/sincronização de legendas fechadas.|
|**M-35**|Validadores de QC Automatizado (`Baton` / `Vidchecker` / `MediaInfo` / `FFmpeg`)|T-25, T-31, T-32|#10, #19, #34, #44|**Gate Determinístico de Qualidade de Vídeo** (detecta _black/flash frames_, codecs, canais e transcodificação).|

---

## 9. Produção de Áudio, Voz, Trilha, Foley, Mixagem e QC Sonoro

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-36**|`Avid Pro Tools HDX` / `Nuendo` / `Logic Pro` / `Cubase`|T-10, T-11, T-28, T-29, T-30|#37, #38, #39, #41, #42, #43|DAWs de composição, edição de diálogo/SFX/Foley e mixagem cinematográfica (48kHz/24-bit).|
|**M-37**|Estúdio Vocal Tratado / `Source-Connect` / Pipeline Licenciado de Voz + Alinhamento de Fonemas (_Forced Alignment_)|T-10, T-11|#39, #40|Captação ou síntese vocal ética + gerador determinístico de timestamps de fonemas para _lip-sync_.|
|**M-38**|Estúdio de Captação Acústica (músicos) e Estúdio / Motor Físico de `Foley`|T-28, T-29|#38, #41, #42|Captação orgânica de instrumentação real e camadas táteis de Foley (`Feet/Cloth/Props`).|
|**M-39**|Gravadores de _Field Recording_ e Sintetizadores Dedicados|T-29|#41|Geração de matéria-prima acústica autoral livre de clichês repetitivos de biblioteca.|
|**M-40**|Sala de Mixagem Calibrada, `Dolby Atmos Renderer`, Medidores `ITU-R BS.1770 / EBU R128` e `Audio QC Validator`|T-30|#43|Espacialização imersiva e validação determinística de _Integrated Loudness_, _True Peak_, fase e M&E.|

---

## 10. Infraestrutura, Render Farm, Armazenamento e FinOps/Jurídico

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-41**|Storage `NAS/SAN/Cloud`, `Render Farm` (`Deadline` / `Tractor`), GPUs Locais/AWS/GCP e `Cold Storage` (`S3 Glacier` / `LTO`)|T-03, T-14, T-21, T-23, T-32|#44, #19|**Substrato Computacional Elástico** (_cloud bursting_ para picos de simulação/render + arquivamento frio).|
|**M-42**|ERP / BI Financeiro, Dashboard FinOps (Nuvem/APIs) e Repositório Jurídico de IP|T-01, T-03, T-10, T-28, T-32|#03, #37, #45|Camada de telemetria econômica (alertas 70%/90%), apuração _unit economics_ e controle de vigência de direitos.|

---

## 11. Insumos Primários e Bibliotecas Licenciadas (Materiais)

|ID|Ferramenta / Sistema / Material|Tarefas Usuárias|Cargos Operadores|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**M-43**|Obra Original (`D-00A`), Referências Arquitetônicas/Materiais, Bancos de Voz/SFX/Orquestrais e Fontes Licenciadas|T-01, T-04, T-06, T-07, T-10, T-27, T-28, T-29|#01, #07, #12, #36, #37, #38, #41|Matéria-prima criativa e ativos licenciados — 100% sujeitos à rastreabilidade de `D-02` e `G-05`.|

---

## 12. Síntese para a Próxima Etapa (Classificação por Modo de Execução Agêntica)

- **Camada Determinística (Scripts/CLI/APIs sem LLM — Zero Alucinação):** `M-01` (State DB), `M-04` (CPM), `M-12` (OpenUSD/VDB), `M-13` (Python/VEX), `M-14` (`pytest`/Sanity Checkers), `M-16` (`SHA-256`), `M-18` (_Frustum_), `M-27` (`OCIO/ACES`), `M-35` (`FFmpeg/Baton`), `M-37` (_Forced Alignment_), `M-40` (_Loudness Validator_) e `M-42` (Alertas FinOps).
- **Motores de Execução Headless (Controláveis por Agentes via MCP/CLI):** `M-19` (`mayapy`), `M-20` (`hython`), `M-21` (`blender --background`), `M-26` (Renderers), `M-30` (`nuke -t`), `M-31` (Resolve API) e `M-41` (Deadline/Cloud API).
- **Camada de Criação, Curadoria e Portões Humanos (_Human-in-the-Loop_):** `M-03` (Cânone), `M-05` (_Dailies_), `M-09` (`Fountain`), `M-10`/`M-11` (Visual 2D), `M-29` (Monitores Calibrados) e `M-36`/`M-38` (Direção/Captação Artística).