Visão panorâmica executável de todo o processo produtivo da Fábrica de Animação e Vídeo 3D, organizado em **10 Fases (Fase 0 a Fase 9)** e **32 Work Packages (`T-01` a `T-32`)** livres de _deadlocks_, com cobertura comprovada de **100% dos 45 cargos**.

---

## 1. Tabela Mestre de Tarefas (Visão Panorâmica E2E)

|ID|Fase|Título da Tarefa|Setor Principal|Execução Principal (IDs)|Inputs-Chave (`D-XX`)|Outputs-Chave (`D-XX`)|Portão (_Gate_ `G-01`)|
|---|---|---|---|---|---|---|---|
|**T-01**|0 — Abertura|Ingestão da Obra, Manifesto Criativo e _Greenlight_|Governança Executiva / Fin.|#01, #03, #45|D-00A, D-00B, D-00C|D-01, D-02, D-03|**Greenlight** _(Bloqueante)_|
|**T-02**|0 — Abertura|_Breakdown_ de Produção, Cronograma Mestre e Alocação|Operações e Produção|#04, #05, #06|D-00B, D-01, D-02, D-03 _(+D-10/D-13 em re-baseline)_|D-04, D-05, D-64 _(inicial)_|**Schedule Lock**|
|**T-03**|0 — Abertura|Setup de Pipeline, Infraestrutura, Storage e FinOps|Pipeline / TI / FinOps|#19, #44, #45|D-03, D-04|D-06, D-07|**Infra Ready**|
|**T-04**|1 — Story|Adaptação Literária, Roteiro Master e Bíblia Narrativa|Desenvolvimento / Story|#07 _(+ #02 Treatment)_|D-00A, D-01, D-02|D-53, D-08, D-09, D-10|**Script Lock** _(Braintrust)_|
|**T-05**|1 — Story|Decupagem Visual e Storyboard por Sequência|Desenvolvimento / Story|#09 _(Handout: #08)_|D-08, D-09|D-54, D-11|**Boards Approved**|
|**T-06**|1 — Story|Montagem do _Story Reel / Animatic_ e _Braintrust_|Editorial / Story / Áudio|#10 _(Scratch: #37, #41)_|D-08, D-11, D-55|D-12, D-13, D-09 _(upd)_|**Animatic Lock** _(Braintrust)_|
|**T-07**|2 — Arte|_Art Bible_, _Styleframes_, Cenários, _Props_ e _Proxies_ Base|Departamento de Arte|#11, #12 _(+ #21 Blockout)_|D-01, D-09, D-10, D-12|D-14, D-15, D-56, D-59 _(Cenários/Props)_|**Env Art Lock**|
|**T-08**|2 — Arte|Design de Personagens (_Line-up_, _Model/Expression Sheets_)|Departamento de Arte|#13 _(+ #21 Blockout)_|D-09, D-10, D-14|D-16, D-17, D-59 _(Personagens)_|**Char Art Lock**|
|**T-09**|2 — Arte/Cor|Arquitetura Unificada de Cor e Luz (_Color Script_ + _Show LUT_)|Comitê Cor e Luz / Pipeline|#14, #30, #35, #19|D-03, D-12, D-14, D-15|D-18, D-19, D-57|**Color Pipeline Lock**|
|**T-10**|3 — Voz|Concepção da _Sonic Bible_, _Spotting_ Inicial e _Casting_ Vocal|Produção de Áudio|#37, #39 _(+ #38, #41)_|D-08, D-09, D-12, D-16|D-20, D-21, D-58 _(Briefs)_|**Casting Lock**|
|**T-11**|3 — Voz|Direção, Gravação e Montagem das Faixas de Voz Travadas|Produção de Áudio / Editorial|#40, #39, #10 _(+ #06)_|D-08, D-12, D-21, D-58|D-58 _(Takes)_, D-22, D-23|**Voice Lock** _(Bloqueante)_|
|**T-12**|4 — Câmera|Definição da _Camera Bible_ e Pré-Visualização 3D (_Previs_)|Cinematografia / Layout|#15, #16|D-12, D-13, D-15, D-16, D-22, D-59|D-24, D-25|**Previs Approved**|
|**T-13**|4 — Câmera|Layout 3D Final, _Frustum Check_ e Travamento de Câmeras|Cinematografia / Layout|#16 _(+ #10 Layout Edit)_|D-13, D-22, D-24, D-25, D-59|D-26, D-27, D-28|**Layout Lock** _(Braintrust)_|
|**T-14**|5 — Assets 3D|Arquitetura 3D, R&D, _Master AOV Spec_ e _Sanity Checkers_|Tech Core / Pipeline / Comp|#17, #18, #19, #32|D-06, D-14, D-17, D-19, D-24, D-57|D-29, D-30, D-60|**Tech Ready**|
|**T-15**|5 — Assets 3D|Modelagem 3D _Hi-Res_, Retopologia, UV/UDIM e _Groom/Cloth_ Base|Produção de Ativos 3D|#21, #20 _(+ #27 Groom/Cloth)_|D-15, D-16, D-17, D-28, D-29|D-31, D-61, D-62|**Model Lock**|
|**T-16**|5 — Assets 3D|Lookdev, Texturização UDIM e Calibração de _Shaders_ ACES|Produção de Ativos 3D|#22|D-14, D-17, D-18, D-19, D-31, D-56, D-57, D-61|D-32, D-62|**Lookdev Lock**|
|**T-17**|5 — Assets 3D|Rigging Corporal, Facial (_FACS / Lip-Sync_) e Testes ROM|Produção de Ativos 3D|#23|D-16, D-29, D-31|D-33|**Rig Lock**|
|**T-18**|6 — Animação|_Style Tests_, Animação 3D, _Lip-Sync_ e _Picture Lock_|Animação / Editorial|#25, #24, #10|D-22, D-23, D-26, D-27, D-33|D-34, D-62, D-63|**Animation / Picture Lock**|
|**T-19**|6 — Animação|Simulação e Animação de Multidões _(Módulo Sob Demanda)_|Animação / Simulação|#26 _[Leaf]_|D-04, D-27, D-32, D-34|D-35, D-62|**Crowd Lock**|
|**T-20**|6 — Simulação|Simulação de Personagens: Tecido, Cabelo e _Shot Sculpt_|CFX / Tech Anim|#27|D-17, D-26, D-34, D-61|D-36, D-62|**CFX Lock**|
|**T-21**|6 — Simulação|Simulações Dinâmicas e Efeitos Visuais Ambientais (VFX)|Efeitos Visuais (FX)|#28|D-07, D-14, D-26, D-27, D-29, D-34, D-60|D-37, D-62|**VFX Lock**|
|**T-22**|7 — Finaliz. 3D|Montagem de Cena Mestre (_Shot Assembly_) e Otimização|Finalização 3D|#29|D-09, D-26, D-27, D-31, D-32, D-34, D-35, D-36, D-37|D-38, D-62|**Assembly Pass**|
|**T-23**|7 — Luz/Render|Iluminação Mestre de Sequência, _Shot Lighting_ e Render AOVs|Iluminação / Farm|#30, #31, #44|D-18, D-19, D-37, D-38, D-57, D-60|D-39, D-62|**Lighting Lock**|
|**T-24**|7 — Pós|Composição Digital, Integração VFX/FUI e Acabamento Óptico|Pós-Produção / Comp|#33, #32|D-19, D-24, D-39, D-43 _(FUI)_, D-56, D-60|D-40, D-62|**Comp Lock**|
|**T-25**|7 — QA|Auditoria de Continuidade Global e _Shot Finaling_ Técnico|Qualidade / Finaling|#34 _(Apoio: #27, #33)_|D-09, D-14, D-16, D-24, D-40, D-62|D-41|**Visual QC Pass** _(Bloqueante)_|
|**T-26**|7 — Cor|_Color Grading_ Final e Masterização HDR / Dolby Vision / SDR|Cor / DI|#35|D-03, D-18, D-19, D-41, D-57, D-63|D-42, D-66 _(Cor)_|**Color Lock**|
|**T-27**|7 — Design|Títulos, Créditos e Grafismos Integrados _(Módulo Sob Demanda)_|Pós-Produção / Design|#36 _[Leaf]_|D-03, D-04, D-14, D-64|D-43, D-64 _(Fontes)_|**Graphics Lock**|
|**T-28**|8 — Áudio|Composição, Orquestração e Entrega de _Stems_ da Trilha|Produção de Áudio|#38|D-20, D-22, D-63|D-44, D-65|**Music Lock**|
|**T-29**|8 — Áudio|Sound Design e Captação/Edição de Foley Sincronizados|Produção de Áudio|#41, #42 _[Leaf]_|D-04, D-14, D-20, D-22, D-62, D-63, D-65|D-45|**Sound Lock**|
|**T-30**|8 — Áudio|Mixagem Final (Atmos/5.1/Stereo), _Loudness_ e _M&E_|Produção de Áudio|#43|D-03, D-22, D-44, D-45, D-63|D-46, D-47, D-66 _(Áudio)_|**Audio QC Pass** _(Bloqueante)_|
|**T-31**|9 — Entrega|Conformação _Online_, Masterização Final de Vídeo e QC Global|Editorial / Entrega|#10|D-03, D-42, D-43, D-46, D-47|D-48, D-49|**Master Release**|
|**T-32**|9 — Fecho|Arquivamento Frio, _Actual vs. Budget_ e _Post-Mortem_|TI / Fin. / Operações|#44, #19, #45, #04, #05|D-03, D-07, D-44, D-47, D-48, D-49, D-66|D-50, D-51, D-52|**Project Close**|

---

## 2. Resolução dos Deadlocks e Arquitetura de Paralelismo

1. **Desbloqueio de Previs/Layout vs. Modelagem (Deadlock 1 resolvido):** `T-07` e `T-08` entregam _Blockout Proxies_ em escala métrica real (`D-59`), permitindo que `T-12` (Previs) e `T-13` (Layout + _Frustum Check_ `D-28`) rodem antes da modelagem _hi-res_ (`T-15`). Assim, `T-15` modela exclusivamente o que entra em quadro.
2. **Desbloqueio de Lighting vs. Composição (Deadlock 2 resolvido):** o Supervisor de Composição (#32) entra na `T-14` (_Tech Ready_) para publicar antecipadamente `D-60` (_Master AOV Spec_ + esqueleto do _Nuke Template_), eliminando espera circular entre `T-23` e `T-24`.
3. **Três Grandes Trilhos Paralelos (Redução de _Lead Time_):**
    - **Após `T-06` (_Animatic Lock_):** Arte/Cor (`T-07 -> T-09`), Voz (`T-10 -> T-11`) e preparação de _Proxies_ rodam simultaneamente.
    - **Após `T-15` (_Model Lock_):** Lookdev (`T-16`), Rigging (`T-17`) e _Static Groom/Cloth_ rodam em paralelo.
    - **Após `T-18` (_Animation / Picture Lock_):** toda a pós-produção de Áudio (`T-28`, `T-29`, `T-30`) roda 100% em paralelo com Simulações (`T-19`, `T-20`, `T-21`), Assembly (`T-22`), Iluminação (`T-23`), Composição (`T-24`), Shot Finaling (`T-25`) e Cor (`T-26`), convergindo finalmente na `T-31`.

---

## 3. Matriz de Cobertura Comprovada (45/45 Cargos Alocados)

|Cargo (ID)|Tarefas onde Atua (Execução / Validação / Aprovação)|Cargo (ID)|Tarefas onde Atua (Execução / Validação / Aprovação)|
|---|---|---|---|
|**#01 CCO**|T-01, T-04, T-06, T-31, T-32|**#24 Anim. Sup.**|T-11, T-13, T-14, T-17, T-18, T-19, T-20|
|**#02 Film Dir.**|T-01, T-02, T-04 a T-13, T-16, T-18 a T-31|**#25 Animator**|T-18|
|**#03 Exec. Prod.**|T-01, T-02, T-03, T-10, T-27, T-31, T-32|**#26 Crowds [L]**|T-19|
|**#04 Head Prod.**|T-01, T-02, T-03, T-32|**#27 CFX Sup.**|T-08, T-14, T-15, T-17, T-18, T-20, T-25|
|**#05 Line Prod.**|T-02, T-06, T-13, T-32 _(+dailies T-05 a T-30)_|**#28 VFX Artist**|T-21|
|**#06 Agenda**|T-02, T-11 _(+filas T-03 a T-31)_|**#29 Assembler**|T-19, T-22|
|**#07 Roteirista**|T-04|**#30 DP-Light**|T-09, T-16, T-21, T-22, T-23, T-24, T-26|
|**#08 Head Story**|T-04, T-05, T-06|**#31 Lighting**|T-23|
|**#09 Story Art.**|T-05|**#32 Comp Sup.**|T-09, T-14, T-21, T-23, T-24, T-27|
|**#10 Editor**|T-06, T-11, T-12, T-13, T-18, T-25 a T-28, T-30, T-31|**#33 Compositor**|T-24, T-25|
|**#11 Prod. Des.**|T-04, T-07, T-08, T-09, T-15, T-16, T-21, T-22 a T-27|**#34 Cont./Fin.**|T-04, T-06, T-07, T-13, T-15, T-18, T-20, T-22, T-25, T-27, T-31|
|**#12 Concept**|T-07|**#35 Colorista**|T-09, T-24, T-26, T-31|
|**#13 Character**|T-08, T-15|**#36 Motion [L]**|T-27|
|**#14 Color Scr.**|T-09, T-16, T-23, T-26|**#37 Music Dir.**|T-01, T-02, T-06, T-10, T-11, T-28 a T-32|
|**#15 DP-Camera**|T-05, T-06, T-12, T-13, T-18, T-22, T-24|**#38 Composer**|T-10, T-28, T-29|
|**#16 Layout 3D**|T-12, T-13|**#39 Voice Dir.**|T-10, T-11|
|**#17 CGI Dir.**|T-01 a T-03, T-12, T-14, T-16, T-17, T-19 a T-25, T-32|**#40 Voice [L]**|T-11|
|**#18 CGI TD**|T-14 _(+suporte R&D T-16, T-19, T-21 a T-23)_|**#41 Sound Des.**|T-06, T-10, T-28, T-29|
|**#19 Pipe TD**|T-03, T-09, T-14, T-17, T-32|**#42 Foley [L]**|T-29|
|**#20 Model Sup.**|T-07, T-08, T-13, T-14, T-15|**#43 Mixer**|T-28, T-29, T-30, T-31|
|**#21 Modeler**|T-07 _(Proxies)_, T-08 _(Proxies)_, T-15|**#44 TI / Farm**|T-03, T-14, T-21, T-23, T-32|
|**#22 Lookdev**|T-07, T-09, T-15, T-16|**#45 Fin./Dir.**|T-01, T-03, T-10, T-28, T-32|
|**#23 Rigging**|T-08, T-15, T-17|—|**Cobertura Total: 45/45 cargos (100%)**|