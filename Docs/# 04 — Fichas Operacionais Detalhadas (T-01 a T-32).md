
Procedimentos operacionais padrão (SOPs) completos de todas as **32 tarefas da Fábrica de Animação e Vídeo 3D**, já revisados pós-auditoria (com referências cruzadas exatas aos cargos `#01`–`#45`, deliverables `D-00A`–`D-66` e registros de governança `G-01`–`G-05`).

---

## Fase 0 — Abertura, Planejamento e Infraestrutura

### T-01 — Ingestão da Obra, Manifesto Criativo e _Greenlight_ de Viabilidade

1. **Setor / Área Responsável:** Governança Executiva, Criativa e Financeira (Núcleos 1 e 9).
2. **Objetivo:** Receber a obra bruta e os parâmetros do solicitante, validar viabilidade jurídica (_IP Clearance_), técnica e econômica, e emitir a decisão formal de _Greenlight_ que autoriza a abertura do projeto.
3. **Responsáveis:**
    - **Execução:** CCO (#01), Produtor Executivo (#03) e Analista Financeiro/Direitos (#45).
    - **Validação:** Diretor de Cena (#02), Diretor de Produção (#04), Diretor de CGI (#17) e Diretor Musical / Audio EP (#37).
    - **Aprovação:** CCO (#01) [criativo] e Produtor Executivo (#03) [econômico/jurídico].
4. **Artefatos de Entrada (_Inputs_):** `D-00A` (Obra original completa), `D-00B` (Parâmetros do solicitante) e `D-00C` (Comprovantes de titularidade/direitos, se aplicável).
5. **Materiais, Ferramentas ou Sistemas:** Repositório central de documentos, matriz de _bidding/unit economics_, checklist jurídico de IP e sistema de gestão de projetos (ShotGrid/Flow).
6. **Passo a Passo (Execução):**
    1. **#03** registra o projeto e distribui `D-00A/B/C` para análise simultânea de **#01** e **#45**.
    2. **#45** executa auditoria bloqueante de propriedade intelectual (_IP Clearance_) verificando domínio público, cessões e restrições territoriais. **[Ponto de Atenção: nenhuma hora de criação avança com status jurídico indefinido.]**
    3. **#01** e **#02** redigem o _Manifesto Criativo_ (`D-01`) definindo formato, tom dramático, público e estética macro.
    4. **#04**, **#17** e **#37** estimam a ordem de grandeza de complexidade (elenco, cenários, simulações, áudio e teto de _compute/APIs_).
    5. **#03** consolida o Orçamento Mestre e a Matriz de _Deliverables_ (`D-03`) e submete o pacote ao portão de _Greenlight_.
7. **Artefatos de Saída (_Outputs_):** `D-01` (`Manifesto_Criativo`), `D-02` (`Relatorio_IP_Clearance`), `D-03` (`Orcamento_Mestre` + `Matriz_Deliverables`) e `G-01` (Registro oficial de _Greenlight_: `Aprovado / Aprovado com cortes / Rejeitado`).
8. **Ações Corretivas / Exceções:** _Falha de direitos autorais:_ bloqueio imediato até regularização contratual por **#03/#45** ou troca da obra. _Orçamento acima do teto:_ **#01** e **#17** cortam complexidade estrutural antes de liberar `T-04`.
9. **Registros e Controle:** `G-03` (Checklist de _IP Clearance_), `G-01` (Ata de _Greenlight_ assinada), `G-05` (Registro contratual) e KPI **Acurácia da Estimativa Inicial** (aferido na `T-32`).

---

### T-02 — _Breakdown_ de Produção, Cronograma Mestre e Alocação de Fila

1. **Setor / Área Responsável:** Operações e Produção (Núcleo 1).
2. **Objetivo:** Traduzir o escopo aprovado em lista de módulos ativos, cronograma de caminho crítico (CPM) com todos os _Locks_ e fila operacional de dependências bloqueantes.
3. **Responsáveis:**
    - **Execução:** Diretor de Produção (#04), Produtor de Linha (#05) e Coordenador de Agenda (#06).
    - **Validação:** Diretor de CGI (#17), Diretor Musical (#37) e Diretor de Cena (#02).
    - **Aprovação:** Produtor Executivo (#03).
4. **Artefatos de Entrada (_Inputs_):** `D-00B`, `D-01`, `D-02`, `D-03` _(e em re-baseline após `T-04`/`T-06`: `D-10` e `D-13`)_.
5. **Materiais, Ferramentas ou Sistemas:** ShotGrid/Flow (orquestrador central), ferramenta de Gantt/CPM, ferramenta de alocação (`Farmerswife` / mapa de capacidade).
6. **Passo a Passo (Execução):**
    1. **#05** realiza o _breakdown_ inicial definindo a ativação de módulos sob demanda (`Crowds`, `Foley`, `Motion`) e iniciando a lista preliminar de créditos (`D-64`).
    2. **#04** constrói o `Master_Schedule_CPM` em engenharia reversa a partir da data-alvo, validando durações e folgas com **#17**, **#37** e **#02**.
    3. **#06** configura a matriz de dependências bloqueantes do DAG e o mapa de filas (`D-05`). **[Ponto de Atenção: reservar margem explícita de contingência para duas rodadas de revisão em cada portão crítico.]**
    4. **#05** instancia toda a árvore de entidades no _tracker_ central e **#03** valida orçamento vs. prazo emitindo _Schedule Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-04` (`Master_Schedule_CPM` + `Matriz_Modulos_Ativos`), `D-05` (`Booking_Queue_Board`), rascunho de `D-64` (`Official_Credits_List`) e `G-01` (_Schedule Lock_).
8. **Ações Corretivas / Exceções:** _Prazo inviável no CPM:_ **#04** propõe paralelização, ampliação de _compute_ ou renegociação com **#03**. _Mudança de escopo pós-`T-04`/`T-06`:_ emite `G-04` (Re-baseline formal do cronograma).
9. **Registros e Controle:** Relatório CPM, log de versionamento de cronograma (`G-04`) e KPI **On-Time Delivery (OTD) dos _Locks_**.

---

### T-03 — Setup de Pipeline, Infraestrutura, Storage e Controle de Custos (FinOps)

1. **Setor / Área Responsável:** Engenharia de Pipeline, Infraestrutura e Governança Financeira (Núcleos 5 e 9).
2. **Objetivo:** Provisionar armazenamento seguro, convenções de dados, filas de _render farm_ e telemetria FinOps para garantir uma única fonte da verdade antes de iniciar a produção.
3. **Responsáveis:**
    - **Execução:** Pipeline TD (#19), Engenheiro de TI / Render Farm (#44) e Analista Financeiro (#45).
    - **Validação:** Diretor de Produção (#04).
    - **Aprovação:** Diretor de CGI (#17) e Produtor Executivo (#03).
4. **Artefatos de Entrada (_Inputs_):** `D-03` (Orçamento Mestre) e `D-04` (Cronograma e Módulos Ativos).
5. **Materiais, Ferramentas ou Sistemas:** Storage NAS/SAN/Cloud, Git, Docker/Rez, Deadline/Tractor (_render farm_), servidor de licenças (`RLM/FlexLM`), VPN/acessos criptografados, ShotGrid/Flow API e Dashboard FinOps.
6. **Passo a Passo (Execução):**
    1. **#44** provisiona volumes de _storage_, _backup_ 3-2-1, VPN/acessos padrão TPN, servidores de licença e filas prioritárias da _render farm_.
    2. **#19** instancia diretórios padronizados, convenções de nomenclatura (`PROJ_SEQ_SHOT_DEPT_v001`), schemas OpenUSD/JSON e conectores DCC-Tracker. **[Ponto de Atenção: bloquear escrita manual fora dos _publishers_ automáticos para eliminar arquivos órfãos.]**
    3. **#45** vincula tags de centro de custo às contas de nuvem, GPUs e APIs de IA, ativando alertas automáticos em 70% e 90% do orçamento (`D-07`).
    4. **#17** executa um _Smoke Test_ ponta a ponta (_publish → load → render_) validando o ambiente antes de emitir _Infra Ready_.
7. **Artefatos de Saída (_Outputs_):** `D-06` (`Naming_and_Schema_Spec` + `Smoke_Test_Log`), `D-07` (`Render_Queue_Config` + `Cost_Telemetry_Dashboard`), `G-05` (Log de provisionamento) e `G-01` (_Infra Ready_).
8. **Ações Corretivas / Exceções:** _Falha no Smoke Test:_ **#19** e **#44** corrigem permissões/dependências antes de abrir o projeto aos criativos. _Alerta de custo anômalo:_ bloqueio automático de _jobs_ em loop por **#44** + tíquete `G-04` para **#03/#45**.
9. **Registros e Controle:** `G-03` (Log _Smoke Test_ + Checklist TPN), `G-05` (Acessos) e KPI **Uptime de Infraestrutura (maior que 99,8%)**.

---

## Fase 1 — Desenvolvimento Narrativo, Adaptação e Editorial (Story)

### T-04 — Adaptação Literária, Roteiro Master e Bíblia Narrativa (_Script Lock_)

1. **Setor / Área Responsável:** Desenvolvimento Narrativo e Story (Núcleo 2).
2. **Objetivo:** Transformar a obra original em um roteiro cinematográfico visual e enxuto, acompanhado da Bíblia Narrativa Canônica que ancore toda a continuidade da obra.
3. **Responsáveis:**
    - **Execução:** Roteirista / Adaptador Literário (#07) [e Diretor de Cena (#02) para o _Treatment_].
    - **Validação:** Supervisor de História (#08), Designer de Produção (#11) e Supervisor de Continuidade (#34 — Regime 1: _Script Supervisor_).
    - **Aprovação:** Diretor de Cena (#02) e CCO / Showrunner (#01) [via _Braintrust_].
4. **Artefatos de Entrada (_Inputs_):** `D-00A` (Obra original), `D-01` (Manifesto Criativo) e `D-02` (_IP Clearance_ aprovado).
5. **Materiais, Ferramentas ou Sistemas:** Fountain / Final Draft, matriz de arco dramático e banco canônico estruturado (`Wiki / JSON State Ledger`).
6. **Passo a Passo (Execução):**
    1. **#07** decompõe `D-00A`, extrai conflito central, arcos e cenas essenciais, e entrega _Beat Sheet_ e Escaleta (`D-53`) para validação rápida de **#02** e **#01**.
    2. **#07** redige o Roteiro Master (`D-08`) priorizando _show, don't tell_ e diálogos concisos, além da **Bíblia Narrativa Canônica (`D-09`)** e da **Lista Oficial de Assets Narrativos (`D-10`)**.
    3. **#34** audita consistência cronológica, geográfica, de figurinos e objetos na Bíblia (`D-09`); **#08** e **#11** validam viabilidade visual. **[Ponto de Atenção: toda inconsistência textual ignorada aqui custa 10x mais caro para corrigir no 3D.]**
    4. **#02** redige o _Director’s Treatment_ sobre o roteiro aprovado e **#01/#02** oficializam _Script Lock_ (disparando re-baseline de `T-02` via `D-10`).
7. **Artefatos de Saída (_Outputs_):** `D-53` (`Beat_Sheet`), `D-08` (`Roteiro_Master` + `Director_Treatment`), `D-09` (`Biblia_Narrativa_Canonica` / `Canon_State_Ledger`), `D-10` (`Lista_Assets_Narrativos`) e `G-01` (_Script Lock_).
8. **Ações Corretivas / Exceções:** _Furo dramático ou ritmo fraco no Braintrust:_ retorna a **#07** com lista estruturada `G-02` para reescrita direcionada (`v2/v3`). _Erro canônico:_ atualização versionada imediata em `D-09` por **#34**.
9. **Registros e Controle:** `G-03` (Checklist Dramatúrgico + Auditoria Canônica), `G-02` (Notas de revisão) e `G-01` (_Script Lock_).

---

### T-05 — Decupagem Visual e Produção de Storyboard por Sequência

1. **Setor / Área Responsável:** Desenvolvimento Narrativo e Story (Núcleo 2).
2. **Objetivo:** Traduzir o roteiro em painéis sequenciais claros definindo encenação (_staging_), atuação visual, ritmo e intenção de câmera antes do _Animatic_ e do 3D.
3. **Responsáveis:**
    - **Execução:** Artista de Storyboard (#09), com _handouts_ de Supervisor de História (#08).
    - **Validação:** Supervisor de História (#08) e DP – Câmera (#15).
    - **Aprovação:** Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-08` (Roteiro Master + _Treatment_) e `D-09` (Bíblia Narrativa).
5. **Materiais, Ferramentas ou Sistemas:** Toon Boom Storyboard Pro (ou gerador sequencial estruturado de storyboard), Photoshop e SyncSketch/ShotGrid para _dailies_.
6. **Passo a Passo (Execução):**
    1. **#08** divide o roteiro em sequências (`SEQ###`) e emite os _Sequence Handouts_ (`D-54`) especificando objetivo emocional e viradas dramáticas.
    2. **#09** desenha _thumbnails_ rápidos (`D-54`) para aprovação prévia de _staging_ por **#08** e **#02**.
    3. **#09** produz painéis limpos numerados com camadas separadas (`FG/MG/BG`), setas de ação/câmera e `Shot_List_Preliminar` (`D-11`). **[Ponto de Atenção: respeitar rigorosamente regra dos 180°, linha de olhar e clareza visual mesmo no mudo.]**
    4. **#15** audita continuidade espacial/geográfica e **#02** aprova as sequências para montagem imediata na `T-06`.
7. **Artefatos de Saída (_Outputs_):** `D-54` (`Sequence_Handout`, `Thumbnails` e notas de _pitch_), `D-11` (`Painéis_Storyboard` + `Shot_List_Preliminar`) e `G-01` (_Boards Approved_).
8. **Ações Corretivas / Exceções:** _Sequência confusa no pitch:_ **#08** comanda re-board direcionado ou pede ajuste de fala a **#07**. _Quebra de eixo apontada por **#15**:_ redesenho imediato do plano de transição.
9. **Registros e Controle:** `G-03` (Checklist de Legibilidade Visual), `G-02` (Notas de _pitch_) e KPI **Aprovação de Sequências em menos de 2 Rodadas**.

---

### T-06 — Montagem do _Story Reel / Animatic_ e Revisão de _Braintrust_ (_Animatic Lock_)

1. **Setor / Área Responsável:** Editorial, Governança Criativa e Áudio Guia (Núcleos 2, 1 e 8).
2. **Objetivo:** Validar no tempo real o ritmo, a emoção, a clareza narrativa e a duração exata do filme unindo storyboards e áudio temporário, travando o corte 2D antes de acionar os ramos paralelos de Arte, Voz e 3D.
3. **Responsáveis:**
    - **Execução:** Editor Contínuo (#10), com suporte de Diretor Musical (#37) e Sound Designer (#41) para _scratch audio_.
    - **Validação:** Supervisor de História (#08), DP – Câmera (#15), Supervisor de Continuidade (#34) e Produtor de Linha (#05).
    - **Aprovação:** Diretor de Cena (#02) e CCO / Showrunner (#01) [via Comitê _Braintrust_].
4. **Artefatos de Entrada (_Inputs_):** `D-08`, `D-11` (Storyboards + _Shot List_) e `D-55` (Pacote de _Scratch Audio_).
5. **Materiais, Ferramentas ou Sistemas:** Premiere Pro / Avid / DaVinci Resolve, banco de SFX/música guia e SyncSketch/ShotGrid.
6. **Passo a Passo (Execução):**
    1. **#37** e **#41** fornecem o `D-55` (_scratch dialogue_, música de referência e SFX temporários); **#10** monta os painéis em camadas com movimentos simples de câmera 2D sincronizados ao áudio.
    2. **#10** e **#02** afinam o corte quadro a quadro até atingir tensão dramática e duração-alvo.
    3. **#01** preside a sessão formal de **Braintrust** avaliando a obra de ponta a ponta. **[Ponto de Atenção: portão de maior alavancagem financeira da fábrica — cortar ou refazer cenas aqui custa 1% do custo em Animação/Lighting.]**
    4. **#34** atualiza `D-09` (_Canon State Ledger_) com quaisquer cortes/adições e **#05** atualiza o _Shot Tracker_ e o re-baseline (`T-02`).
    5. **#01/#02** decretam _Animatic Lock_ e **#10** emite o `Turnover_2D_Package` (`D-13`).
7. **Artefatos de Saída (_Outputs_):** `D-55` (_Scratch Audio_), `D-12` (`Animatic_Locked` com _timecode burn-in_), `D-13` (`Turnover_2D_Package`: `EDL/XML/AAF/Shot_List`), `D-09` atualizado, `G-02` (Ata _Braintrust_) e `G-01` (_Animatic Lock_).
8. **Ações Corretivas / Exceções:** _Reprovação estrutural no Braintrust:_ retorno formal a `T-04`/`T-05` apenas das sequências reprovadas, bloqueando avanço para `T-12`. _Estouro de duração:_ corte enxuto por **#10/#02** antes do _Lock_.
9. **Registros e Controle:** `G-02` (Ata do _Braintrust_), `G-03` (Checklist de _Turnover_ `frame count` = 100%) e KPI **Cortes Alterados Pós-_Animatic Lock_ (menor que 5%)**.

---

## Fase 2 — Direção de Arte, Design Visual e Arquitetura de Cor

### T-07 — _Art Bible_, _Styleframes_, Cenários, _Props_ e _Proxies_ Base (_Env Art Lock_)

1. **Setor / Área Responsável:** Departamento de Arte e Apoio 3D (Núcleos 3 e 5).
2. **Objetivo:** Consolidar a identidade estética global da obra, projetar cenários/_props_ ortográficos (e _matte paintings_ sob demanda) e entregar _blockout proxies_ métricos que destravem Previs/Layout sem esperar a modelagem _hi-res_.
3. **Responsáveis:**
    - **Execução:** Designer de Produção (#11) e Artista Conceitual (#12) [com Artista de Modelagem (#21) apoiando _Blockout Proxies_ `D-59`].
    - **Validação:** Supervisor de Modelagem (#20), Artista de Lookdev (#22) e Supervisor de Continuidade (#34).
    - **Aprovação:** Diretor de Cena (#02) e Designer de Produção (#11).
4. **Artefatos de Entrada (_Inputs_):** `D-01`, `D-09`, `D-10` e `D-12` (_Animatic Lock_ para priorização por tempo de tela).
5. **Materiais, Ferramentas ou Sistemas:** Photoshop, Blender/Maya (para _blockouts_ métricos), bibliotecas de referência arquitetônica/material e _Asset Tracker_.
6. **Passo a Passo (Execução):**
    1. **#11** produz a `Art_Bible` e 3 a 5 `Hero_Styleframes` (`D-14`) definindo _shape language_, estilização e superfícies.
    2. **#12** cria _Environment Concepts_, plantas baixas com medidas reais em metros, `Prop_Callout_Sheets` ortográficos (`D-15`), `Material_Reference_Guides` e _Matte Paintings_ 2D sob demanda (`D-56`). **[Ponto de Atenção: todo _prop_ manipulado por personagem precisa exibir referência de escala ao lado da silhueta humana.]**
    3. **#12** / **#21** exportam rapidamente os **Blockout Proxies de Cenários e Props (`D-59`)** em escala métrica 1:1 para destravar imediatamente `T-12` e `T-13`.
    4. **#20**, **#22** e **#34** validam construibilidade 3D, materiais e aderência canônica; **#11** e **#02** decretam _Env Art Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-14` (`Art_Bible` + `Hero_Styleframes`), `D-15` (`Env_Concepts/Floorplans` + `Prop_Callouts`), `D-56` (`Material_Guides` + `Matte_Paintings`), `D-59` (`Blockout_Proxies` de cenários/props) e `G-01` (_Env Art Lock_).
8. **Ações Corretivas / Exceções:** _Complexidade inviável para o orçamento 3D:_ **#20/#17** sinalizam e **#11** simplifica mantendo silhueta heroica. _Vista ou escala faltante:_ **#20** devolve o _call-out_ a **#12**.
9. **Registros e Controle:** `G-03` (Checklist de completude de _call-outs_ e escala 1:1) e KPI **Zero Dúvidas Bloqueantes na Passagem para Modelagem**.

---

### T-08 — Design de Personagens (_Line-up_, _Model Sheets_ e _Expression Sheets_)

1. **Setor / Área Responsável:** Departamento de Arte e Apoio 3D (Núcleos 3 e 5).
2. **Objetivo:** Projetar o elenco completo com silhuetas icônicas, régua de escalas travada, guias ortográficos, expressões, especificação de figurino/_groom_ e manequins _proxy_ de escala.
3. **Responsáveis:**
    - **Execução:** Designer de Personagem (#13) [com Artista de Modelagem (#21) gerando _Blockout Proxies_ de personagens `D-59`].
    - **Validação:** Supervisor de Modelagem (#20), Artista de Rigging (#23) e Supervisor de CFX (#27).
    - **Aprovação:** Designer de Produção (#11) e Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-09` (Perfis de elenco), `D-10` e `D-14` (`Art_Bible`).
5. **Materiais, Ferramentas ou Sistemas:** Photoshop / Procreate, ZBrush/Blender (validação volumétrica e _proxies_ de escala) e _Asset Tracker_.
6. **Passo a Passo (Execução):**
    1. **#13** valida silhuetas e cria o `Character_Lineup_Scale_Chart` posicionando todo o elenco lado a lado em escala métrica oficial.
    2. **#13** produz `Model_Sheets` ortográficos (`A-Pose` frente/lado/costas/3-4), `Expression_Sheets` (8+ emoções e fonemas-chave) e `Pose_Sheets` (`D-16`).
    3. **#13** especifica camadas de vestuário simulável vs. fixo e guias de cabelo/pelo em `CHAR_Costume_Groom_Spec` (`D-17`). **[Ponto de Atenção: capas, golas e cabelos longos devem ser validados por #27 antes do _Lock_ para evitar explosão de custo em CFX.]**
    4. **#21** gera manequins `Blockout_Proxies` (`D-59`) nas proporções exatas do _line-up_ para `T-12`/`T-13`.
    5. **#20**, **#23** e **#27** auditam deformabilidade e viabilidade mecânica; **#11** e **#02** decretam _Char Art Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-16` (`Lineup` + `Model/Expression/Pose_Sheets`), `D-17` (`CHAR_Costume_Groom_Spec`), `D-59` (`Blockout_Proxies` de personagens) e `G-01` (_Char Art Lock_).
8. **Ações Corretivas / Exceções:** _Proporção impede atuação prevista no roteiro:_ **#23** aponta conflito e **#13** ajusta mantendo _appeal_. _Groom/roupa inviável no prazo:_ **#27** e **#11** simplificam camadas antes do _Lock_.
9. **Registros e Controle:** `G-03` (Checklist Anatômico/Rig/CFX) e KPI **Zero Redesenho de Personagem Pós-Início de Rigging**.

---

### T-09 — Arquitetura Unificada de Cor e Luz (_Color Script_, ACES e _Show LUT_)

1. **Setor / Área Responsável:** Comitê Unificado de Cor e Luz + Pipeline (Núcleos 3, 5 e 7).
2. **Objetivo:** Integrar arco cromático 2D, física de iluminação 3D e ciência de cor HDR/Dolby Vision desde a pré-produção, travando _Color Script_, `OCIO/ACEScg` e `Show LUT` para toda a fábrica.
3. **Responsáveis:**
    - **Execução:** Artista de Color Script (#14), DP – Iluminação (#30), Colorista (#35) e Pipeline TD (#19).
    - **Validação:** Artista de Lookdev (#22) e Supervisor de Composição (#32).
    - **Aprovação:** Designer de Produção (#11) e Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-03` (formatos de entrega HDR/P3/SDR), `D-12` (_Animatic_), `D-14` (_Art Bible/Styleframes_) e `D-15`.
5. **Materiais, Ferramentas ou Sistemas:** Photoshop, DaVinci Resolve, OpenColorIO (`OCIO / ACES 1.3+`), monitores de referência calibrados (`HDR 1000 nits / P3 / Rec.709`) e cena de _Lookdev Turntable_ (`Macbeth Chart` + esferas).
6. **Passo a Passo (Execução):**
    1. **#14** pinta o `Master_Color_Script` cobrindo todos os atos e sequências do filme.
    2. **#35** define o espaço linear `ACEScg`, constrói a configuração `OCIO`, gera a `Show_LUT_Official.cube` (`D-19`) e redige a `Color_Pipeline_Spec` (`D-57`). **[Ponto de Atenção: nenhum departamento 3D ou Comp pode trabalhar fora do perfil OCIO/Show LUT oficial.]**
    3. **#30** e **#14** criam os `Sequence_Lighting_Keys` (`D-18`) detalhando direção de luz, contraste e densidade de sombras.
    4. **#22** e **#32** testam a `Show LUT` sobre _Macbeth Chart_ e esferas verificando ausência de _clipping_ destrutivo.
    5. **#11/#02** aprovam _Color Pipeline Lock_ e **#19** distribui o pacote `OCIO/LUT` globalmente com carga automática nos DCCs.
7. **Artefatos de Saída (_Outputs_):** `D-18` (`Master_Color_Script` + `Lighting_Keys`), `D-19` (`Show_LUT_Official.cube` + `OCIO_ACES_Config`), `D-57` (`Color_Pipeline_Spec`) e `G-01` (_Color Pipeline Lock_).
8. **Ações Corretivas / Exceções:** _Paleta 2D estoura gamut PBR:_ **#35**, **#30** e **#14** ajustam curva de _tone mapping_ da _Show LUT_ antes do Lookdev. _Desvio de tela:_ **#19** trava carga automática do perfil `OCIO`.
9. **Registros e Controle:** `G-03` (Relatório de Calibração `OCIO/Macbeth` + _hash_ da _Show LUT_) e KPI **Zero Desvio de Espaço de Cor entre Lookdev, Lighting e Grading**.

---

## Fase 3 — Identidade Sonora, _Casting_ e Voz Travada

### T-10 — Concepção da _Sonic Bible_, _Spotting_ Inicial e _Casting_ Vocal

1. **Setor / Área Responsável:** Produção de Áudio e Governança de Direitos (Núcleos 8 e 9).
2. **Objetivo:** Estabelecer a identidade sonora global da obra, mapear eventos musicais/acústicos e fechar o elenco vocal definitivo com contratos regularizados antes do estúdio.
3. **Responsáveis:**
    - **Execução:** Diretor Musical / Audio EP (#37) e Diretor de Voz e Elenco (#39), com contribuição de Compositor (#38) e Sound Designer (#41).
    - **Validação:** Analista Financeiro/Direitos (#45) [contratos] e Produtor Executivo (#03) [orçamento].
    - **Aprovação:** Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-08`, `D-09`, `D-12` (_Animatic_) e `D-16` (_Expression/Pose Sheets_).
5. **Materiais, Ferramentas ou Sistemas:** Banco de talentos vocais/modelos licenciados, DAW de referência, _Audio Spotting Sheet_ e modelos contratuais de voz/música.
6. **Passo a Passo (Execução):**
    1. **#37** conduz a _Spotting Session_ inicial com **#02**, **#38** e **#41**, consolidando a `Sonic_Bible` e a `Audio_Spotting_Sheet_v1` (`D-20`).
    2. **#39** elabora os `Casting_Briefs` (`D-58`), conduz audições e entrega _Shortlists_ (3 opções por papel) sincronizadas sobre o rosto do personagem. **[Ponto de Atenção: testar obrigatoriamente a química e o contraste de timbre entre personagens que contracenam juntos.]**
    3. **#02** e **#37** selecionam titulares e reservas (`D-21`).
    4. **#37** e **#45** formalizam contratos de cessão/licenciamento de voz e música (`G-05`) antes de liberar o agendamento da `T-11`.
7. **Artefatos de Saída (_Outputs_):** `D-20` (`Sonic_Bible` + `Audio_Spotting_Sheet`), `D-21` (`Casting_Final_Approved`), `D-58` (`Casting_Briefs/Shortlists`), `G-05` (Contratos de voz) e `G-01` (_Casting Lock_).
8. **Ações Corretivas / Exceções:** _Falta de contraste entre vozes:_ rodada extra direcionada de testes de química por **#39**. _Impedimento contratual/orçamentário:_ acionamento imediato do reserva por **#37**.
9. **Registros e Controle:** `G-02` (Ata de _Spotting_), `G-05` (Checklist de contratos) e KPI **Aprovação de Casting dentro da Janela Pré-Gravação**.

---

### T-11 — Direção, Gravação e Montagem das Faixas de Voz Travadas (_Voice Lock_)

1. **Setor / Área Responsável:** Produção de Áudio e Editorial (Núcleos 8, 2 e 1).
2. **Objetivo:** Captar interpretações vocais definitivas de alta expressividade e entregar faixas limpas, montadas no corte com _timecode_ e alinhamento fonético antes da Animação 3D.
3. **Responsáveis:**
    - **Execução:** Locutores e Atores de Voz (#40) _[Leaf Node]_ sob direção/captação de Diretor de Voz (#39) [com suporte técnico de #43 em setups complexos], agendamento por Agenda (#06) e conformação editorial por Editor Contínuo (#10).
    - **Validação:** Supervisor de Animação (#24) [usabilidade para _acting/lip-sync_].
    - **Aprovação:** Diretor de Cena (#02) e Diretor Musical / Audio EP (#37).
4. **Artefatos de Entrada (_Inputs_):** `D-08` (Roteiro marcado), `D-12` (_Animatic_), `D-21` (_Casting_) e `D-58` (_Recording Script_).
5. **Materiais, Ferramentas ou Sistemas:** Estúdio vocal tratado (ou pipeline licenciado de síntese vocal), Pro Tools (48kHz/24-bit), Source-Connect e ferramenta de alinhamento de fonemas (_Forced Alignment_).
6. **Passo a Passo (Execução):**
    1. **#06** e **#39** preparam o `Recording_Script` marcado por personagem (`D-58`).
    2. **#39** e **#02** dirigem **#40** captando no mínimo 3 _alt takes_ por fala + bateria completa de _efforts_ orgânicos (`D-58`), gravando vídeo de referência de atuação em estúdio sempre que possível. **[Ponto de Atenção: o vídeo de referência facial/corporal do ator acelera e eleva drasticamente o nível da atuação na `T-18`.]**
    3. **#39** executa _comping/selects_ limpos (sem remover respirações naturais) e gera a transcrição sincronizada de fonemas (`D-23`).
    4. **#10** substitui o _scratch dialogue_ na _timeline_ mestra, ajusta micro-espaçamentos e exporta `Locked_Voice_Tracks` + `Animatic_Updated_LockedVoice` (`D-22`).
    5. **#24** valida energia dramática; **#02** e **#37** oficializam _Voice Lock_ (portão bloqueante para `T-18`).
7. **Artefatos de Saída (_Outputs_):** `D-58` (`Raw_Voice_Takes` + `Efforts`), `D-22` (`Locked_Voice_Tracks` `.wav` + `Animatic_Updated`), `D-23` (`Phoneme_Timing_Transcript` + `Voice_Ref_Video`) e `G-01` (_Voice Lock_).
8. **Ações Corretivas / Exceções:** _Ruído, distorção ou falta de intenção:_ sessão cirúrgica de _pickup_ (`G-04`) antes de liberar _Animation Start_. _Fala mais longa que o corte:_ **#10/#02** ajustam _frame range_ e atualizam `D-13` antes do _Layout Lock_.
9. **Registros e Controle:** `G-03` (Relatório técnico de piso de ruído/clipping), `G-01` (_Voice Lock_) e KPI **Índice de _Pickups_ Pós-Animação (menor que 3%)**.

---

## Fase 4 — Cinematografia Virtual, _Previs_ e Layout 3D

### T-12 — Definição da _Camera Bible_ e Pré-Visualização 3D (_Previs_)

1. **Setor / Área Responsável:** Cinematografia Virtual e Layout 3D (Núcleo 4).
2. **Objetivo:** Definir a assinatura fotográfica de câmera da obra (_Camera Bible_) e validar rapidamente em 3D cenas de ação complexas (_Previs_) antes do detalhamento de cenário e animação.
3. **Responsáveis:**
    - **Execução:** DP – Câmera (#15) e Artista de Layout 3D e Previs (#16).
    - **Validação:** Editor Contínuo (#10) e Diretor de CGI (#17).
    - **Aprovação:** Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-12`, `D-13`, `D-22` (_Animatic_ com voz travada), `D-15` (plantas), `D-16` (_Line-up_) e `D-59` (_Blockout Proxies_ em escala real).
5. **Materiais, Ferramentas ou Sistemas:** Maya / Blender / Unreal Engine, biblioteca de lentes virtuais físicas, _proxy meshes_ leves e Premiere/Resolve.
6. **Passo a Passo (Execução):**
    1. **#15** redige a `Camera_Bible_Master` (`D-24`) travando sensor virtual, kit restrito de lentes, estilo de movimentação, DOF e regras de eixo por ato.
    2. **#15** e **#02** selecionam as sequências de alta complexidade espacial que demandam _Previs_.
    3. **#16** constrói bloqueios 3D ultraleves usando `D-59` e plantas métricas, testando física de câmera, velocidade e transições. **[Ponto de Atenção: no modo _Previs_ é proibido gastar tempo com estética, luz ou animação polida — o foco exclusivo é espaço, câmera e ritmo.]**
    4. **#10** corta os `Previs_Validation_Clips` (`D-25`) na _timeline_ mestra validando o ritmo real 3D; **#15** e **#02** aprovam para consolidação na `T-13`.
7. **Artefatos de Saída (_Outputs_):** `D-24` (`Camera_Bible_Master`), `D-25` (`Previs_Validation_Clips` com HUD de lente) e `G-01` (_Previs Approved_).
8. **Ações Corretivas / Exceções:** _Plano do Storyboard 2D mostra-se desorientador em 3D:_ **#15** propõe alternativa cinematográfica e valida corte imediato com **#02/#10**. _Erro de escala de planta:_ alerta imediato a **#12/#20**.
9. **Registros e Controle:** `G-03` (Checklist de adesão à _Camera Bible_) e KPI **Redução de Mudanças de Câmera Pós-_Layout Lock_**.

---

### T-13 — Montagem de Layout 3D Final, _Frustum Check_ e Travamento de Câmeras (_Layout Lock_)

1. **Setor / Área Responsável:** Cinematografia Virtual e Layout 3D (Núcleo 4).
2. **Objetivo:** Consolidar 100% dos _shots_ no espaço 3D com lentes/enquadramentos travados, gerar o corte editorial 3D e emitir o _Frustum Report_ para eliminar modelagem desperdiçada fora de quadro.
3. **Responsáveis:**
    - **Execução:** Artista de Layout 3D e Previs (#16), com montagem editorial por Editor Contínuo (#10).
    - **Validação:** DP – Câmera (#15), Supervisor de Animação (#24), Supervisor de Modelagem (#20) e Supervisor de Continuidade (#34).
    - **Aprovação:** Diretor de Cena (#02) e Produtor de Linha (#05) [fechamento de escopo / _Braintrust_].
4. **Artefatos de Entrada (_Inputs_):** `D-13`, `D-22`, `D-24`, `D-25` e `D-59` (_Blockout Proxies_).
5. **Materiais, Ferramentas ou Sistemas:** Maya / Houdini Solaris (OpenUSD), `Camera Frustum Analyzer`, ShotGrid/Flow e Premiere/Resolve.
6. **Passo a Passo (Execução):**
    1. **#16** monta todos os _shots_ em espaço 3D com `D-59`, posicionamento inicial/final de elenco e câmeras calibradas pela `Camera_Bible`.
    2. **#15** audita composição, altura de câmera, lentes e continuidade espacial de cada sequência.
    3. **#16** executa o **Camera Frustum Check** gerando `D-28` (`Hero / Mid / Far / Out-of-Frame`). **[Ponto de Atenção: enviar `D-28` imediatamente para `T-15` economiza 25%–40% de modelagem e texturização invisíveis.]**
    4. **#34** cruza posição de personagens/_props_ com `D-09` (_Canon State Ledger_) e **#24** valida espaço físico de atuação.
    5. **#10** substitui o _Animatic_ 2D pelos _Layout Playblasts_ (`Layout_Edit_Locked`); **#02/#05** oficializam _Layout Lock_ e **#16** publica câmeras e cenas-base.
7. **Artefatos de Saída (_Outputs_):** `D-26` (`SHOT_Camera_Locked`), `D-27` (`SHOT_Layout_Base_Scene` + `Layout_Edit_Locked` + `Turnover_3D`), `D-28` (`Frustum_Optimization_Report`) e `G-01` (_Layout Lock_).
8. **Ações Corretivas / Exceções:** _Falta espaço para atuação:_ **#24** e **#15** ajustam _props_ ou recuo de câmera antes do _Lock_. _Mudança de câmera pós-Lock:_ exige tíquete `G-04` aprovado por **#02/#05** com recálculo automático do _Frustum_.
9. **Registros e Controle:** `G-03` (Layout _Sanity Check_ + Relatório de Economia de _Frustum_) e KPI **Câmeras Estáveis até a Iluminação (maior que 95%)**.

---

## Fase 5 — Tech Core e Produção de Ativos 3D (Assets)

### T-14 — Arquitetura Técnica 3D, R&D, _Master AOV Spec_ e _Sanity Checkers_ (_Tech Ready_)

1. **Setor / Área Responsável:** Engenharia de Pipeline, Tech Core 3D e Composição (Núcleos 5 e 7).
2. **Objetivo:** Definir a especificação técnica 3D, validar R&Ds críticos, publicar antecipadamente a matriz oficial de AOVs/Nuke Template (resolvendo o deadlock de Lighting/Comp) e ativar os _Sanity Checkers_ automáticos.
3. **Responsáveis:**
    - **Execução:** Diretor Técnico de CGI (#18), Pipeline TD (#19), Diretor de CGI (#17) e Supervisor de Composição (#32) [para `D-60`].
    - **Validação:** Supervisores de Modelagem (#20), Animação (#24), CFX (#27) e Engenheiro de TI (#44).
    - **Aprovação:** Diretor de CGI / Supervisor Técnico (#17).
4. **Artefatos de Entrada (_Inputs_):** `D-06`, `D-14`, `D-17`, `D-19`, `D-24` e `D-57`.
5. **Materiais, Ferramentas ou Sistemas:** Maya, Houdini, OpenUSD, Nuke, Python/VEX, Arnold/Redshift/Karma, Git e framework de testes automatizados de cena (`pytest`/CI).
6. **Passo a Passo (Execução):**
    1. **#17** publica o `Tech_Spec_3D_Master` (`D-29`) travando versões, unidades métricas, padrões UDIM, OpenUSD e teto de tempo de render por frame.
    2. **#18** executa provas de conceito (R&D) para efeitos/materiais de alto risco e cria _HDAs_ reutilizáveis com benchmark medido. **[Ponto de Atenção: nenhum efeito inédito entra em produção sem R&D validado com custo de render/VRAM aprovado.]**
    3. **#32** define antecipadamente a **Master AOV Spec** e o esqueleto inicial do **Master Nuke Template (`D-60`)** calibrados sob `OCIO/Show LUT`, desbloqueando VFX (`T-21`) e Lighting (`T-23`).
    4. **#19** codifica e ativa os **Pipeline Sanity Checkers (`D-30`)** em todos os _publishers_ e **#44** valida RAM/VRAM na _farm_.
    5. **#17** aprova _Tech Ready_.
7. **Artefatos de Saída (_Outputs_):** `D-29` (`Tech_Spec_3D` + `RD_Prototypes/HDAs`), `D-30` (`Pipeline_Sanity_Checkers`), `D-60` (`Master_AOV_Spec` + `Master_Nuke_Template` inicial) e `G-01` (_Tech Ready_).
8. **Ações Corretivas / Exceções:** _R&D estoura teto de render:_ **#18** propõe solução alternativa (_baking_ ou 2.5D/Comp) validada com **#11/#17**. _Falso positivo em Sanity Checker:_ _hotfix_ imediato por **#19** com log Git.
9. **Registros e Controle:** `G-03` (Benchmark R&D + suite de testes _Sanity Checkers_) e KPI **Bloqueio Preventivo de Arquivos Inválidos (maior que 95%)**.

---

### T-15 — Modelagem 3D _Hi-Res_, Retopologia, UV/UDIM e _Groom/Cloth_ Base (_Model Lock_)

1. **Setor / Área Responsável:** Produção de Ativos 3D e CFX (Núcleos 5 e 6).
2. **Objetivo:** Construir todas as geometrias definitivas podadas pelo _Frustum Check_, entregar topologia/UVs impecáveis e estruturar os ativos estáticos mestres de _Groom_ e _Cloth_ para Lookdev e simulação.
3. **Responsáveis:**
    - **Execução:** Artista de Modelagem 3D (#21), Supervisor de Modelagem (#20) e Supervisor de CFX (#27) [para `D-61` _Static Groom & Cloth_].
    - **Validação:** Artista de Rigging (#23), Artista de Lookdev (#22), Designer de Personagem (#13) e Supervisor de Continuidade (#34).
    - **Aprovação:** Supervisor de Modelagem (#20) [técnico] e Designer de Produção (#11) [estético].
4. **Artefatos de Entrada (_Inputs_):** `D-15`, `D-16`, `D-17`, `D-28` (_Frustum Report_) e `D-29` (_Tech Spec_).
5. **Materiais, Ferramentas ou Sistemas:** ZBrush, Maya, Blender, Marvelous Designer, SpeedTree, RizomUV, Houdini Groom/XGen/Yeti e _Model Sanity Checker_.
6. **Passo a Passo (Execução):**
    1. **#20** filtra e prioriza a fila de ativos usando `D-28` (_Frustum Report_) e distribui tarefas a **#21**.
    2. **#21** esculpe/modela em escala métrica exata; **#13** e **#11** revisam _turntables_ em _clay_ emitindo _draw-overs_ (`G-02`).
    3. **#21** executa retopologia _quad-based_, gera mapas de _baking_ (`Displacement/Normal/AO` 32-bit) e abre UVs/UDIMs com densidade uniforme de _texel_. **[Ponto de Atenção: vestuário simulável deve ser entregue em estado de repouso limpo, sem dobras esculpidas conflitantes.]**
    4. **#27** (com apoio de **#21**) constrói os **Static Groom & Cloth Master Assets (`D-61`)** ancorados sobre a malha travada para consumo de Lookdev (`T-16`) e simulação (`T-20`).
    5. **#23**, **#22** e **#34** validam deformação, UVs e escala; após aprovação no _Sanity Checker_ (`D-30`), **#20/#11** decretam _Model Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-31` (`ASSET_Geo_HiRes.usd` + mapas de _baking_), `D-61` (`Static_Groom_Cloth_Master_Assets`), `D-62` (`Model_Turntables`) e `G-01` (_Model Lock_).
8. **Ações Corretivas / Exceções:** _Rejeição pelo Sanity Checker ou Rigger (#23):_ retorno imediato a **#21** antes de abrir `T-16`/`T-17`. _Desvio de escala detectado por #34:_ reajuste na raiz e conferência no _Line-up_.
9. **Registros e Controle:** `G-03` (Log _Model Sanity Checker_) e KPI **Taxa de Retorno Pós-_Model Lock_ (meta: 0%)**.

---

### T-16 — Lookdev, Texturização UDIM e Calibração de _Shaders_ ACES (_Lookdev Lock_)

1. **Setor / Área Responsável:** Produção de Ativos 3D (Núcleo 5).
2. **Objetivo:** Aplicar texturas UDIM e _shaders_ PBR/estilizados calibrados em ACES sob a `Show LUT` oficial a todas as geometrias e _grooms_ aprovados, garantindo previsibilidade fotográfica e performance de render.
3. **Responsáveis:**
    - **Execução:** Artista de Lookdev / Sombreamento (#22).
    - **Validação:** DP – Iluminação (#30), Artista de Color Script (#14) e Diretor de CGI (#17) [apoio de #18 se precisar otimização].
    - **Aprovação:** Designer de Produção (#11) e Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-14`, `D-17`, `D-18`, `D-19`, `D-31`, `D-56`, `D-57` e `D-61` (_Static Groom/Cloth_).
5. **Materiais, Ferramentas ou Sistemas:** Substance 3D Painter/Designer, Mari, MaterialX, Maya/Houdini Solaris, Arnold/Redshift/Karma e cena padronizada de _Lookdev Turntable_ (`Macbeth Chart` + esferas cinza/cromada).
6. **Passo a Passo (Execução):**
    1. **#22** carrega `D-31`/`D-61` sob `OCIO/ACEScg` + `Show LUT` (`D-19`) e pinta/constrói canais UDIM (`Albedo`, `Roughness`, `Metallic`, `SSS`, `Coat`, `Displacement`) seguindo `D-14` e `D-56`.
    2. **#22** monta redes MaterialX/USD (incluindo _groom shaders_) e renderiza _Lookdev Turntables_ calibrados em múltiplos HDRIs (neutro, dia, noite, chave do filme). **[Ponto de Atenção: respeitar faixas físicas reais de albedo — brancos abaixo de 0.85 e pretos acima de 0.02 — para evitar ruído extremo na iluminação global.]**
    3. **#30** e **#14** testam o _asset_ sob luz extrema de sequência verificando SSS, reflexos e tempo de cálculo.
    4. **#11** e **#02** decretam _Lookdev Lock_, publicando texturas mipmapped (`.tx`/`.rat`) e _shaders_ vinculados ao USD.
7. **Artefatos de Saída (_Outputs_):** `D-32` (`Textures_UDIM` + `Shader_Network.usd/.mtlx`), `D-62` (`Lookdev_Turntables_Approved`) e `G-01` (_Lookdev Lock_).
8. **Ações Corretivas / Exceções:** _Shader gera fireflies ou estoura render:_ **#22** e **#18** otimizam nós pesados ou fazem _baking_. _Desvio cromático:_ ajuste de _albedo/roughness_ sem alterar a `Show LUT`.
9. **Registros e Controle:** `G-03` (Checklist PBR/ACES e _mipmaps_) e KPI **Zero Re-texturização por Falha Técnica na Iluminação**.

---

### T-17 — Rigging Corporal, Facial (_FACS / Lip-Sync_) e Testes ROM (_Rig Lock_)

1. **Setor / Área Responsável:** Produção de Ativos 3D (Núcleo 5).
2. **Objetivo:** Construir esqueletos digitais, deformadores e controles corporais/faciais (_FACS/lip-sync_) rápidos em _viewport_ (meta >= 24 FPS) para sustentar atuação cinematográfica sem travamentos.
3. **Responsáveis:**
    - **Execução:** Artista de Rigging / Character TD (#23).
    - **Validação:** Supervisor de Animação (#24), Supervisor de CFX (#27) e Pipeline TD (#19).
    - **Aprovação:** Diretor de CGI (#17) e Supervisor de Animação (#24).
4. **Artefatos de Entrada (_Inputs_):** `D-16` (_Expression/Pose Sheets_), `D-29` (_Tech Spec_) e `D-31` (_Model Lock_).
5. **Materiais, Ferramentas ou Sistemas:** Maya, mGear (ou framework modular), Python API, sistema de _blendshapes_ `FACS` e _Rig Sanity Checker_.
6. **Passo a Passo (Execução):**
    1. **#23** constrói controles corporais (IK/FK, _space switches_, _squash & stretch_) e _rigs_ mecânicos de _props/veículos_.
    2. **#23** constrói o sistema facial híbrido (_joints_ + _FACS blendshapes_) cobrindo todas as expressões de `D-16` e fonemas de _lip-sync_, além de _skinning_ e _corrective shapes_.
    3. **#23** executa o **ROM Test** em vídeo e mede o FPS real no _viewport_. **[Ponto de Atenção: rigs abaixo de 12 FPS destroem a velocidade da Animação (`T-18`) — otimizar antes de aprovar.]**
    4. **#24** valida um teste prático de pose extrema + fala; **#27** verifica malha de colisão e **#19** valida exportação limpa de _cache_. **#17/#24** decretam _Rig Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-33` (`ASSET_Anim_Rig`, `ROM_Test_Video`, `Rig_Control_Guide`), `G-03` (Benchmark FPS) e `G-01` (_Rig Lock_).
8. **Ações Corretivas / Exceções:** _Colapso de volume em pose extrema:_ **#23** cria _corrective shape_ ou aciona **#20** se faltar _edge loop_. _FPS baixo:_ otimização de avaliação paralela/GPU e modo _viewport proxy_ com **#19**.
9. **Registros e Controle:** `G-03` (Benchmark FPS + Checklist FACS) e KPI **Zero Horas Paradas na Animação por Falha de _Rig_**.

---

## Fase 6 — Animação, Simulação e Efeitos Visuais

### T-18 — _Style Tests_, Animação 3D, _Lip-Sync_ e _Picture Lock_ (_Animation Lock_)

1. **Setor / Área Responsável:** Animação, Movimento e Editorial (Núcleos 6 e 2).
2. **Objetivo:** Executar a atuação completa, peso físico, ritmo e sincronia labial de todos os personagens e consolidar o _Picture Lock_ definitivo que libera simultaneamente Simulações e Pós-Produção de Áudio.
3. **Responsáveis:**
    - **Execução:** Animador 3D (#25), Supervisor de Animação (#24) e Editor Contínuo (#10) [atualização do corte e _Picture Lock_].
    - **Validação:** DP – Câmera (#15) [_camera polish_], Supervisor de CFX (#27) [_preroll_/penetração] e Supervisor de Continuidade (#34).
    - **Aprovação:** Diretor de Cena (#02) e Supervisor de Animação (#24).
4. **Artefatos de Entrada (_Inputs_):** `D-22` (_Locked Voice_), `D-23` (Fonemas + _Ref Video_), `D-26`, `D-27` (_Layout Lock_) e `D-33` (_Rig Lock_).
5. **Materiais, Ferramentas ou Sistemas:** Maya, AnimBot, Studio Library, SyncSketch/ShotGrid, Premiere/Resolve e exportador automático USD/Alembic.
6. **Passo a Passo (Execução):**
    1. **#24** produz e aprova com **#02** os `Animation_Style_Bible_Tests` (`D-62`) travando a linguagem física de cada personagem.
    2. **#25** planeja com _video reference_ e executa `Blocking -> Spline -> Polish + Lip-Sync` sobre `D-22`/`D-23`, respeitando obrigatoriamente **20–50 frames de _preroll_** em transição da `A-Pose`. **[Ponto de Atenção: sem _preroll_ limpo, as simulações de tecido e cabelo na `T-20` explodem no frame 1.]**
    3. **#15** realiza _camera polish_ acompanhando a atuação; **#34** audita continuidade de poses, olhares e objetos entre cortes.
    4. **#10** monta o corte completo atualizado e emite o **Picture Lock (`D-63` + `EDL/XML`)**, liberando `T-28` (Música) e `T-29` (Sound/Foley) em paralelo.
    5. **#02/#24** oficializam _Animation Lock_ e o _publisher_ exporta `SHOT_Anim_Cache` (`D-34`).
7. **Artefatos de Saída (_Outputs_):** `D-34` (`SHOT_Anim_Cache` com _preroll_), `D-62` (`Style_Bible` + _Playblasts_), `D-63` (`Picture_Lock_Master_Cut` + `EDL/XML`) e `G-01` (_Animation/Picture Lock_).
8. **Ações Corretivas / Exceções:** _Atuação ou lip-sync imprecisos:_ _draw-overs_ quadro a quadro (`G-02`) por **#24**. _Penetração severa apontada por #27:_ correção obrigatória na curva antes do _cache_.
9. **Registros e Controle:** `G-02` (Logs de _dailies_), `G-03` (_Sanity Check_ de _preroll/frame range_) e KPI **Retorno Pós-_Animation Lock_ (menor que 2%)**.

---

### T-19 — Simulação e Animação de Multidões (_Crowds_ — Módulo Sob Demanda)

1. **Setor / Área Responsável:** Animação e Simulação (Núcleo 6 — _Leaf Node_).
2. **Objetivo:** Povoar cenas amplas com figuração secundária crível e instanciada sob especificação fechada, sem desviar atenção dos protagonistas nem estourar memória.
3. **Responsáveis:**
    - **Execução:** Artista de Multidão (#26) _[Leaf Node]_.
    - **Validação:** Supervisor de Animação (#24) e Montador de Cena (#29).
    - **Aprovação:** Diretor de Cena (#02) e Diretor de CGI (#17).
4. **Artefatos de Entrada (_Inputs_):** `D-04` (`Crowds = ON`), `D-27`, `D-32` (_BG Assets_), `D-34` (protagonistas) e `Crowd_Brief_Spec` (emitido por #24/#17).
5. **Materiais, Ferramentas ou Sistemas:** Houdini Crowds / Golaem / Miarmy, USD Instancing e variação procedural de _shaders_.
6. **Passo a Passo (Execução):**
    1. **#24** e **#17** entregam o `Crowd_Brief_Spec` (densidade, fluxo, zonas de exclusão e limite de agentes).
    2. **#26** configura ciclos, desvio de obstáculos, terreno, _foot locking_ e randomização de escala/tempo/cor via USD. **[Ponto de Atenção: proibido cruzar agentes desfocados na frente do rosto dos protagonistas sem aprovação expressa.]**
    3. **#24** e **#02** aprovam _playblasts_; **#29** valida leveza de instâncias e **#26** publica `D-35`.
7. **Artefatos de Saída (_Outputs_):** `D-35` (`SHOT_Crowd_Cache_Instanced`), `D-62` (`Crowd_Playblast`) e `G-01` (_Crowd Lock_).
8. **Ações Corretivas / Exceções:** _Deslizamento de pés ou colisões:_ recalibração de malha de navegação por **#26**. _Estouro de RAM:_ redução de LOD ao fundo ou _cards_ 2.5D com **#18**.
9. **Registros e Controle:** `G-03` (Checklist _Crowd QC_ — clones, colisões, RAM) e `G-01` (_Crowd Lock_).

---

### T-20 — Simulação de Personagens: Tecido, Cabelo, Pelo e _Shot Sculpt_ (_CFX Lock_)

1. **Setor / Área Responsável:** Animação Técnica / CFX (Núcleo 6).
2. **Objetivo:** Simular com realismo orgânico e controle artístico roupas, cabelos, pelos e colisões sobre a animação travada, entregando _caches_ livres de _jitter_ e penetrações.
3. **Responsáveis:**
    - **Execução:** Supervisor Técnico de Animação / CFX (#27).
    - **Validação:** Supervisor de Animação (#24) e Supervisor de Continuidade (#34).
    - **Aprovação:** Diretor de Cena (#02) e Diretor de CGI (#17).
4. **Artefatos de Entrada (_Inputs_):** `D-17`, `D-26`, `D-34` (_Animation Caches_ com _preroll_) e `D-61` (_Static Groom & Cloth Master Assets_).
5. **Materiais, Ferramentas ou Sistemas:** Houdini Vellum / Groom, Maya nCloth / XGen / Yeti, Marvelous Designer, ferramentas de _shot sculpt_ (ZBrush/Maya) e _CFX Sanity Checker_.
6. **Passo a Passo (Execução):**
    1. **#27** audita malhas de colisão e _preroll_ de `D-34`.
    2. **#27** simula primeiro _cloth_ e em seguida _hair/fur_ colidindo sobre roupa/corpo já resolvidos, aplicando forças dirigidas quando necessário para proteger a legibilidade facial. **[Ponto de Atenção: se a física realista cobrir os olhos no clímax emocional, a direção artística prevalece via _pinning_ ou vento dirigido.]**
    3. **#27** aplica _shot sculpting_ localizado para remover dobras feias ou micro-penetração e submete _playblasts_ a **#02**, **#24** e **#34** (verificando coerência de vento/cabelo entre cortes).
    4. Publicação de `D-36` com vetores de velocidade intactos para _motion blur_.
7. **Artefatos de Saída (_Outputs_):** `D-36` (`SHOT_CFX_Cloth_Cache` + `Groom_Cache`), `D-62` (`CFX_Playblast`) e `G-01` (_CFX Lock_).
8. **Ações Corretivas / Exceções:** _Explosão de simulação por salto rápido de frame:_ aumento de _substeps_ ou suavização de curva com **#24**. _Jitter em plano calmo:_ _damping_ localizado ou _blend_ parcial rígido.
9. **Registros e Controle:** `G-03` (Log _CFX Sanity Check_) e KPI **Reabertura de CFX no _Shot Finaling_ (menor que 5%)**.

---

### T-21 — Simulações Dinâmicas e Efeitos Visuais Ambientais (_VFX Lock_)

1. **Setor / Área Responsável:** Efeitos Visuais / FX (Núcleo 6).
2. **Objetivo:** Produzir fenômenos físicos e fantásticos (água, fogo, fumaça, destruição, partículas, magia) integrados à estética do filme dentro da cota de _storage_ e _render farm_.
3. **Responsáveis:**
    - **Execução:** Artista de VFX / FX Artist (#28).
    - **Validação:** DP – Iluminação (#30), Supervisor de Composição (#32) e Engenheiro de TI (#44) [cota disco/farm].
    - **Aprovação:** Diretor de Cena (#02), Designer de Produção (#11) e Diretor de CGI (#17).
4. **Artefatos de Entrada (_Inputs_):** `D-07`, `D-14`, `D-26`, `D-27`, `D-29` (_HDAs_), `D-34` e `D-60` (_Master AOV Spec_).
5. **Materiais, Ferramentas ou Sistemas:** Houdini (Pyro, FLIP, RBD, POPs, Solaris/Karma), OpenVDB, Nuke (_slap comps_) e gerenciador de filas de simulação na _farm_.
6. **Passo a Passo (Execução):**
    1. **#28** instancia os _HDAs_ de `D-29` e roda _wedge tests_ leves para aprovar _timing_, escala e silhueta com **#02** e **#11**.
    2. **#28** executa simulações _hi-res_ na _farm_ recortando emissores pelo _camera frustum_ para respeitar a cota de **#44**. **[Ponto de Atenção: simular volumes fora de quadro desperdiça terabytes e horas de farm — aplicar _frustum clipping_ obrigatório.]**
    3. **#28** otimiza _caches_ (_pruning_ de voxels vazios, mantendo `density/temperature/vel/Cd`), produz `SHOT_FX_SlapComp` (`D-62`) e fecha `FX_Required_AOVs` com **#30/#32**.
    4. Publicação de `D-37` e decreto de _VFX Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-37` (`SHOT_FX_Caches` `.vdb/.usd` + `FX_Shader_Specs` + `FX_Required_AOVs`), `D-62` (`FX_SlapComp`) e `G-01` (_VFX Lock_).
8. **Ações Corretivas / Exceções:** _Estouro de disco/tempo:_ _resampling_ seletivo, _retime_ ou _sprites_ 2D ao fundo com **#18**. _Falta de atributo de velocidade:_ bloqueio no _Sanity Checker_ e re-exportação imediata por **#28**.
9. **Registros e Controle:** `G-03` (Relatório de Consumo Disco/Farm + Checklist VDB) e KPI **Aderência ao Orçamento de Storage/Simulação**.

---

## Fase 7 — Montagem de Cena, Iluminação, Composição, QA, Cor e Grafismos

### T-22 — Montagem de Cena Mestre (_Shot Assembly_) e Otimização Pré-Render

1. **Setor / Área Responsável:** Finalização 3D (Núcleo 7).
2. **Objetivo:** Consolidar exclusivamente versões com selo `Lock` de todos os departamentos 3D em uma cena mestre USD otimizada, barrando qualquer erro antes da Iluminação.
3. **Responsáveis:**
    - **Execução:** Assembler / Montador de Cena (#29).
    - **Validação:** Designer de Produção (#11) [_set dressing_ estético], DP – Câmera (#15) [enquadramento], DP – Iluminação (#30) [prontidão] e Supervisor de Continuidade (#34) [conferência canônica].
    - **Aprovação:** Diretor de CGI (#17) e DP – Iluminação (#30).
4. **Artefatos de Entrada (_Inputs_):** `D-09`, `D-26`, `D-27`, `D-31`, `D-32`, `D-34`, `D-35` (se ativo), `D-36` e `D-37`.
5. **Materiais, Ferramentas ou Sistemas:** Houdini Solaris / Maya (OpenUSD Layering), _Assembly Sanity Checker_, visualizador `Viewport / Hydra` e ShotGrid/Flow.
6. **Passo a Passo (Execução):**
    1. **#29** monta a cena mestre USD carregando exclusivamente versões travadas de cada núcleo.
    2. **#29** executa _set dressing_ fino por câmera validado por **#11** e **#15** sem violar geografia.
    3. **#29** audita vínculos UDIM, `frame range` + _handles_, vetores de _motion blur_ e aplica _culling/proxies_. **[Ponto de Atenção: o Assembler é barreira sanitária — proibido remendar cache quebrado na cena; devolver sempre à origem.]**
    4. **#34** confere presença e estado de _props_ contra `D-09` no _check_ visual (`D-62`); **#17/#30** emitem _Assembly Pass_.
7. **Artefatos de Saída (_Outputs_):** `D-38` (`SHOT_Master_Assembled.usd` + `Assembly_QC_Report` com manifesto de versões), `D-62` (`Assembly_Check.mov`) e `G-01` (_Assembly Pass_).
8. **Ações Corretivas / Exceções:** _Cache corrompido ou textura quebrada:_ **#29** trava o _shot_ e abre tíquete `G-04` urgente para o departamento de origem. _Estouro de RAM:_ _instancing/LOD_ com **#18**.
9. **Registros e Controle:** `G-03` (Manifesto de Versões USD + _Assembly Sanity Check_) e KPI **Cenas Entregues ao Lighting com Zero Erro Bloqueante (maior que 98%)**.

---

### T-23 — Iluminação Mestre de Sequência, _Shot Lighting_ e Renderização de AOVs (_Lighting Lock_)

1. **Setor / Área Responsável:** Iluminação, Cor e Infraestrutura (Núcleos 7 e 9).
2. **Objetivo:** Traduzir o _Color Script_ em fotografia luminosa 3D consistente por sequência e renderizar sequências _multi-layer EXR_ limpas em ACES linear com 100% dos AOVs exigidos.
3. **Responsáveis:**
    - **Execução:** DP – Iluminação (#30) [_Master Rigs_], Artista de Iluminação (#31) [_Shot Lighting_] e Engenheiro de TI / Render Farm (#44) [operação da _farm_].
    - **Validação:** Artista de Color Script (#14), Supervisor de Composição (#32) e Diretor de CGI (#17).
    - **Aprovação:** Diretor de Cena (#02), Designer de Produção (#11) e DP – Iluminação (#30).
4. **Artefatos de Entrada (_Inputs_):** `D-18`, `D-19`, `D-37` (AOVs FX), `D-38` (Cena Montada), `D-57` e `D-60` (_Master AOV Spec_).
5. **Materiais, Ferramentas ou Sistemas:** Houdini Solaris / Maya, Arnold / Redshift / Karma, Nuke (_slap comps_), Deadline/Tractor e telemetria FinOps de GPU/CPU.
6. **Passo a Passo (Execução):**
    1. **#30** ilumina os _hero shots_ de cada sequência criando o `SEQ_Master_Lighting_Rig` fiel a `D-18` e validado sob `Show_LUT` (`D-19`).
    2. **#31** propaga o _Master Rig_ por _shot_, esculpindo luz facial (_key/fill/rim_, _eye pings_), sombras, volumetria e iluminação sobre FX.
    3. **#31** configura todos os AOVs (`D-60` + `D-37`), gera `SlapComps` (`D-62`) em baixa resolução para aprovação em _dailies_. **[Ponto de Atenção: nunca disparar render final 4K/alta amostragem sem aprovação prévia do _slap comp_ e auditoria da lista de AOVs por #32.]**
    4. **#44** gerencia a fila prioritária na _farm_ monitorando nós e custo/frame; **#30/#32/#02/#11** aprovam os _renders_ finais decretando _Lighting Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-39` (`SEQ_Master_Lighting_Rig` + `SHOT_Render_MultiLayer_EXR` 16/32-bit ACEScg), `D-62` (`Light_SlapComp`), `G-03` (Relatório _Render QC_/Custo) e `G-01` (_Lighting Lock_).
8. **Ações Corretivas / Exceções:** _Estouro de tempo/frame:_ **#30** e **#18** otimizam _light linking_ e _sampling adaptativo_. _AOV ausente ou ruído pontual:_ re-render cirúrgico apenas da camada afetada.
9. **Registros e Controle:** `G-03` (Integridade de frames, ausência de _black frames_, custo real vs. orçado) e KPI **Taxa de Re-render por Falha Técnica (menor que 5%)**.

---

### T-24 — Composição Digital, Integração VFX/FUI e Acabamento Óptico (_Comp Lock_)

1. **Setor / Área Responsável:** Pós-Produção e Acabamento (Núcleo 7).
2. **Objetivo:** Integrar camadas 3D, VFX, _matte paintings_ 2.5D, FUI e óptica real de câmera em uma imagem final linear imaculada pronta para _Shot Finaling_ e _Color Grading_ HDR.
3. **Responsáveis:**
    - **Execução:** Artista de Composição (#33) e Supervisor de Composição (#32).
    - **Validação:** DP – Iluminação (#30), DP – Câmera (#15) [lentes/DOF] e Colorista (#35) [integridade linear ACES].
    - **Aprovação:** Diretor de Cena (#02), Designer de Produção (#11) e Supervisor de Composição (#32).
4. **Artefatos de Entrada (_Inputs_):** `D-19`, `D-24`, `D-39`, `D-43` (_FUI Plates_, se houver), `D-56` (_Matte Paintings_) e `D-60` (_Master Nuke Template_).
5. **Materiais, Ferramentas ou Sistemas:** Foundry Nuke / NukeX (`Deep Comp`, `Cryptomatte`), plugins ópticos (`Z-Defocus`, `OpticalGlow`, `FilmGrain`) e _Comp Sanity Checker_.
6. **Passo a Passo (Execução):**
    1. **#32** refina e valida o `Master_Nuke_Template` (`D-60`) com a gestão ACES travada.
    2. **#33** reconstrói _Light Groups_, integra volumes FX, projeta _matte paintings_ 2.5D (`D-56`) e integra grafismos FUI (`D-43`).
    3. **#33** aplica óptica coerente com `D-24` (_Z-Defocus_, _motion blur_, aberrações sutis, _halation_ e grão). **[Ponto de Atenção: proibido aplicar `clamp` destrutivo nas altas luzes — preservar latitude linear completa ACEScg para o Grading HDR na `T-26`.]**
    4. **#33** resolve ajustes pontuais em 2D (_relighting_ via `Normals/Pref`, _paint-outs_) economizando re-renders 3D; **#32** audita `NaN/Inf = 0` e apresenta em _dailies_ para _Comp Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-40` (`SHOT_Comp_Script.nk` + `SHOT_Comped_Linear.exr` ACEScg), `D-62` (`Comp_Review_LUT.mov`) e `G-01` (_Comp Lock_).
8. **Ações Corretivas / Exceções:** _Artefato de borda em DOF/Cryptomatte:_ uso de _Deep Compositing_ ou _holdouts_. _NaNs ou clipping de gama:_ correção imediata no nó causador antes de liberar `T-25`.
9. **Registros e Controle:** `G-03` (_Comp Sanity Checker_) e KPI **Re-renders 3D Economizados via Solução em Comp**.

---

### T-25 — Auditoria de Continuidade Global e _Shot Finaling_ Técnico (_Visual QC Pass_)

1. **Setor / Área Responsável:** Qualidade, Continuidade e Acabamento (Núcleo 7).
2. **Objetivo:** Auditar o filme montado contra o cânone visual/narrativo e limpar cirurgicamente microdefeitos pós-composição, emitindo o selo bloqueante _Visual QC Pass_ antes do _Color Grading_.
3. **Responsáveis:**
    - **Execução:** Supervisor de Continuidade & Shot Finaling (#34 — Regime 2), com apoio cirúrgico de CFX (#27) e Compositor (#33).
    - **Validação:** Editor Contínuo (#10) e Diretor de CGI (#17).
    - **Aprovação:** Diretor de Cena (#02) e Supervisor de Continuidade & Shot Finaling (#34).
4. **Artefatos de Entrada (_Inputs_):** `D-09` (_Canon State Ledger_), `D-14`, `D-16`, `D-24`, `D-40` e `D-62` (`Comp_Review_LUT` montados em sequência).
5. **Materiais, Ferramentas ou Sistemas:** Player calibrado quadro a quadro (`RV / Nuke Studio / DaVinci`), ferramentas de `2D Paint / Warp / Deflicker`, _shot sculpt_ rápido e Checklist de Auditoria Visual/Canônica.
6. **Passo a Passo (Execução):**
    1. **#34** assiste cada sequência montada por **#10** em velocidade real (checando continuidade de corte, olhar, luz e ritmo) e em seguida inspeciona cada plano quadro a quadro.
    2. **#34** confronta cada cena com `D-09`, `D-14` e `D-16` barrando desvios de identidade, figurino, acessórios ou objetos.
    3. **#34** cataloga microdefeitos (_clipping_ de dedos/roupa, _jitter_ de cabelo, _flickering_, _pixel pops_, perda de _lip-sync_) e executa ou coordena com **#33/#27** os reparos rápidos. **[Ponto de Atenção: reparos abaixo de 4h em 2D/micro-sculpt resolvem-se aqui; apenas falhas catastróficas reabrem departamentos 3D.]**
    4. Validação via _A/B wipe_ (`G-02`) e emissão do selo bloqueante `Visual_QC_Pass`.
7. **Artefatos de Saída (_Outputs_):** `D-41` (`SHOT_Finaled_Linear.exr` + `Continuity_Finaling_Audit_Report`), `G-02` (_A/B wipes_), `G-03` (Log QA) e `G-01` (_Visual QC Pass_).
8. **Ações Corretivas / Exceções:** _Erro grave de continuidade (figurino errado/objeto ausente):_ tíquete `P0` (`G-04`) com **#17/#05** para reprocessamento dirigido. _Falha recorrente:_ retroalimenta _Sanity Checker_ (`T-14`) e _Post-Mortem_ (`T-32`).
9. **Registros e Controle:** `G-03` (Relatório por frame + _First-Pass Yield_) e KPI **Defeitos Escapando para o Master Final (meta: 0%)**.

---

### T-26 — _Color Grading_ Final e Masterização HDR / Dolby Vision / SDR (_Color Lock_)

1. **Setor / Área Responsável:** Iluminação, Cor e Finalização (Núcleo 7).
2. **Objetivo:** Aplicar gradação tonal cinematográfica definitiva em continuidade e gerar masters conformes para Dolby Vision/HDR, Cinema P3 e SDR Rec.709.
3. **Responsáveis:**
    - **Execução:** Colorista / DI Colorist (#35).
    - **Validação:** DP – Iluminação (#30), Artista de Color Script (#14) e Editor Contínuo (#10).
    - **Aprovação:** Diretor de Cena (#02) e Designer de Produção (#11).
4. **Artefatos de Entrada (_Inputs_):** `D-03`, `D-18`, `D-19`, `D-41` (_Finaled Shots_ com _Visual QC Pass_), `D-57` e `D-63` (`EDL/XML` do _Picture Lock_).
5. **Materiais, Ferramentas ou Sistemas:** DaVinci Resolve Studio / Baselight, monitor de referência calibrado (`HDR 1000 nits / P3 / Rec.709`), ACES 1.3+ e ferramentas de análise/_trim_ `Dolby Vision`.
6. **Passo a Passo (Execução):**
    1. **#35** conforma `D-41` sobre `D-63` sob a `Show_LUT` (`D-19`) estabelecida na `T-09`.
    2. **#35** equilibra exposição, contraste, tons de pele e janelas sutis de direcionamento de olhar fielmente ao `Master_Color_Script` (`D-18`); **#02**, **#11** e **#30** aprovam o _Hero Grade_.
    3. **#35** masteriza em **HDR / Dolby Vision** (gerando metadados `.xml`) e executa _trim passes_ manuais para **Cinema DCI P3-D65** e **SDR Rec.709**. **[Ponto de Atenção: nunca usar conversão automática cega HDR→SDR — os _trim passes_ manuais preservam contraste e detalhe em telas comuns.]**
    4. Exportação de `Graded_Master_Plates` completos e _textless_ + arquivamento da sessão (`D-66`).
7. **Artefatos de Saída (_Outputs_):** `D-42` (`Graded_Master_Plates` HDR/DV, P3, SDR + `Color_Compliance_QC_Report`), `D-66` (Sessão de cor arquivável) e `G-01` (_Color Lock_).
8. **Ações Corretivas / Exceções:** _Banding revelado sob HDR:_ re-exportação limpa 16/32-bit ou ajuste de grão com **#32**. _Estouro de gamut legal:_ aplicação de _soft-clip_ preservando estética.
9. **Registros e Controle:** `G-03` (Relatório de Escópio/Dolby Vision) e KPI **Zero Reprovação Técnica de Cor em Plataformas**.

---

### T-27 — Títulos, Créditos e Grafismos Integrados (_Motion Graphics_ — Sob Demanda)

1. **Setor / Área Responsável:** Pós-Produção e Design (Núcleo 7 — _Leaf Node_).
2. **Objetivo:** Produzir sequências de abertura, créditos finais, interfaces em cena (FUI) e _templates_ multilíngues sob especificação fechada com canal _alpha_ limpo.
3. **Responsáveis:**
    - **Execução:** Motion Designer (#36) _[Leaf Node]_.
    - **Validação:** Supervisor de Composição (#32) [FUI/cor], Supervisor de Continuidade (#34) [ortografia] e Produtor Executivo (#03) [contratos de crédito].
    - **Aprovação:** Designer de Produção (#11), Diretor de Cena (#02) e Editor Contínuo (#10).
4. **Artefatos de Entrada (_Inputs_):** `D-03`, `D-04` (`Motion = ON`), `D-14` (_Art Bible_), `D-64` (`Official_Credits_List`) e _plates_ de cena (para FUI).
5. **Materiais, Ferramentas ou Sistemas:** After Effects, Illustrator, Photoshop, Cinema 4D/Blender e fontes licenciadas.
6. **Passo a Passo (Execução):**
    1. **#11** e **#10** emitem `Graphics_Spec_Sheet` (tipografia, durações em frames, proporções e _title safe_).
    2. **#36** produz _main/end titles_, créditos rolantes em múltiplos inteiros de pixels/frame (sem _strobing_), FUI e _templates_ `MOGRT`/JSON de localização. **[Ponto de Atenção: grafismos sobre imagem nunca são "colados" no _plate_ mestre para preservar intacta a versão _Textless_.]**
    3. **#34** e **#03** auditam 100% dos textos e créditos contratuais; **#11/#02/#10** aprovam e **#36** exporta com _alpha_ limpo.
7. **Artefatos de Saída (_Outputs_):** `D-43` (`Title/Credit/FUI_Plates` com _alpha_ + `Localization_Templates`), `D-64` (Pacote de fontes licenciadas) e `G-01` (_Graphics Lock_).
8. **Ações Corretivas / Exceções:** _Erro ortográfico ou omissão contratual:_ correção imediata no _template_ mestre. _Strobing em rolagem:_ recálculo da velocidade vertical para 24fps.
9. **Registros e Controle:** `G-03` (Checklist ortográfico/contratual e _Title Safe_) e `G-01` (_Graphics Lock_).

---

## Fase 8 — Pós-Produção de Áudio, Trilha, Som e Mixagem

### T-28 — Composição, Orquestração e Entrega de _Stems_ da Trilha Sonora (_Music Lock_)

1. **Setor / Área Responsável:** Produção de Áudio (Núcleo 8).
2. **Objetivo:** Compor, produzir e entregar a trilha sonora original em _stems_ sincronizados ao _Picture Lock_ sem mascarar diálogos nem efeitos sonoros.
3. **Responsáveis:**
    - **Execução:** Compositor de Trilha Sonora (#38).
    - **Validação:** Sound Designer (#41) [espectro/transições], Engenheiro de Mixagem (#43) [_stems_], Editor Contínuo (#10) [sincronia/_Change Lists_] e Analista Financeiro/Direitos (#45) [_Music Cue Sheet_].
    - **Aprovação:** Diretor Musical / Audio EP (#37) e Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-20` (_Sonic Bible_ + _Spotting_), `D-22` (_Locked Voice_) e `D-63` (_Picture Lock_).
5. **Materiais, Ferramentas ou Sistemas:** Logic Pro / Cubase / Nuendo / Pro Tools, bibliotecas orquestrais/sintetizadores, estúdio de captação acústica (se houver músicos) e _Music Cue Sheet_.
6. **Passo a Passo (Execução):**
    1. **#37**, **#02** e **#38** conduzem o _Final Spotting_ sobre `D-63` travando _in/out points_, _hit points_ e silêncios.
    2. **#38** compõe _leitmotifs_ e _mockups_ (`D-65`) sobre os diálogos ligados e alinha transientes/subgraves com **#41**. **[Ponto de Atenção: o arranjo precisa abrir espaço natural na faixa de 1kHz–4kHz das falas para evitar que a música seja comprimida na mixagem.]**
    3. Aprovados os _mockups_ por **#37/#02**, **#38** produz a trilha final e exporta _stems_ separados (`Strings/Brass/Perc/Synths/Solos`) com _2-pop_ e _headroom_ limpo (-6 dBFS) + `Official_Music_Cue_Sheet`.
    4. **#43** valida fase/sincronia, **#10** confere _timecode_ e **#45** valida _Cue Sheet_ de direitos; decreta-se _Music Lock_.
7. **Artefatos de Saída (_Outputs_):** `D-65` (`Music_Full_Ref_Mix` + demos), `D-44` (`Music_Stems_Master` + `Official_Music_Cue_Sheet`) e `G-01` (_Music Lock_).
8. **Ações Corretivas / Exceções:** _Alteração tardia no Picture Lock:_ **#10** emite _Change List_ (`G-04`) e **#38** reconforma _cues_. _Excesso de compressão nos stems:_ re-exportação sem _limiter_ destrutivo a pedido de **#43**.
9. **Registros e Controle:** `G-03` (Checklist técnico de _stems_), `G-05` (_Music Cue Sheet_ validada) e `G-01` (_Music Lock_).

---

### T-29 — Sound Design e Captação/Edição de Foley Sincronizados (_Sound Lock_)

1. **Setor / Área Responsável:** Produção de Áudio (Núcleo 8).
2. **Objetivo:** Construir ambientes, efeitos especiais originais e camadas táteis de Foley sincronizadas ao frame, garantindo imersão e cobertura completa para M&E internacional.
3. **Responsáveis:**
    - **Execução:** Sound Designer (#41) [desenho de som + operação de captação Foley] e Artista de Foley (#42) _[Leaf Node Sob Demanda]_.
    - **Validação:** Compositor (#38) e Engenheiro de Mixagem (#43).
    - **Aprovação:** Diretor Musical / Audio EP (#37) e Diretor de Cena (#02).
4. **Artefatos de Entrada (_Inputs_):** `D-04` (`Foley=ON`), `D-14` (materiais), `D-20`, `D-22`, `D-62` (`FX_SlapComp`), `D-63` (_Picture Lock_) e `D-65` (_Music Ref_).
5. **Materiais, Ferramentas ou Sistemas:** Pro Tools / Nuendo, sintetizadores dedicados, gravadores de _field recording_, estúdio/motor físico de Foley, bibliotecas licenciadas e _Foley Cue Sheet_.
6. **Passo a Passo (Execução):**
    1. **#41** organiza a sessão (`Ambience`, `Hard FX`, `Design/Magic FX`) e entrega o `Foley_Cue_Sheet` fechado a **#42**.
    2. **#41** desenha, sintetiza e edita efeitos originais sincronizados à animação e aos VFX (sem repetir _samples_ idênticos).
    3. **#42** performa (com captação operada por **#41**) faixas de `Feet`, `Cloth` e `Props` cobrindo 100% das ações visíveis. **[Ponto de Atenção: toda ação física sob diálogo ainda exige cobertura de Foley para não deixar "buracos mudos" no M&E internacional.]**
    4. **#41** integra os _stems_, valida com **#38/#43/#37/#02** e publica a sessão pronta para espacialização.
7. **Artefatos de Saída (_Outputs_):** `D-45` (`Sound_Design_Session`, `SFX_Stems`, `Foley_Stems` e `Foley_Cue_Sheet`) e `G-01` (_Sound Lock_).
8. **Ações Corretivas / Exceções:** _Som genérico/sem peso:_ substituição por síntese em camadas (_sub+body+transient_) ou _field recording_. _Dessincronia:_ realinhamento em sub-frame por **#41**.
9. **Registros e Controle:** `G-03` (Checklist de completude M&E + organização de _tracks_) e `G-01` (_Sound Lock_).

---

### T-30 — Mixagem Final (Atmos / 5.1 / Stereo), _Loudness_ e Geração de _M&E_ (_Audio QC Pass_)

1. **Setor / Área Responsável:** Produção de Áudio (Núcleo 8).
2. **Objetivo:** Integrar todos os elementos sonoros em uma mixagem cinematográfica espacializada, masterizada nas normas globais de _loudness_ e acompanhada de M&E internacional imaculado.
3. **Responsáveis:**
    - **Execução:** Engenheiro de Mixagem e Masterização (#43).
    - **Validação:** Diretor Musical / Audio EP (#37) e Editor Contínuo (#10) [sincronia/_2-pop_].
    - **Aprovação:** Diretor de Cena (#02) e Diretor Musical / Audio EP (#37).
4. **Artefatos de Entrada (_Inputs_):** `D-03`, `D-22`, `D-44`, `D-45` e `D-63` (_Picture Lock_).
5. **Materiais, Ferramentas ou Sistemas:** Pro Tools HDX, `Dolby Atmos Renderer`, sala de mixagem calibrada, medidores `ITU-R BS.1770 / EBU R128` e `Audio QC Validator`.
6. **Passo a Passo (Execução):**
    1. **#43** valida _2-pop/tail pop_ de todos os _stems_ (`D-22`, `D-44`, `D-45`), executa limpeza espectral e pré-mixagem por grupo.
    2. **#43** realiza a mixagem final equilibrando inteligibilidade de diálogos, dinâmica de FX e música em **Dolby Atmos / 5.1** e _fold-down_ **Estéreo** otimizado; **#02/#37** aprovam o _Final Mix Playback_.
    3. **#43** masteriza cada versão-alvo (DCI Cinema, -24 LKFS Streaming/TV, -14 LUFS Web; _True Peak_ dentro da norma) e audita fase em _mono check_. **[Ponto de Atenção: auditar o M&E isoladamente com diálogo mutado garantindo zero vazamento de voz no reverb e cobertura acústica 100%.]**
    4. Exportação do pacote mestre de áudio + sessão arquivável (`D-66`) com selo _Audio QC Pass_.
7. **Artefatos de Saída (_Outputs_):** `D-46` (`Final_Master_Mix` Atmos/5.1/Stereo + `Audio_Loudness_QC_Report`), `D-47` (`ME_International_Mix` + `Splits`), `D-66` (Sessão mestre arquivável) e `G-01` (_Audio QC Pass_).
8. **Ações Corretivas / Exceções:** _Vazamento de diálogo no M&E:_ isolamento do retorno de reverb em _bus_ exclusivo `DX` e re-exportação. _Desvio de Loudness/True Peak:_ recalibração final sem achatar dinâmica.
9. **Registros e Controle:** `G-03` (Relatório certificado _Loudness/True Peak_ + Auditoria M&E) e KPI **Zero Reprovação Técnica de Áudio**.

---

## Fase 9 — Conformação _Online_, Masterização Final e Encerramento

### T-31 — Conformação _Online_, Masterização Final de Vídeo e QC Global (_Master Release_)

1. **Setor / Área Responsável:** Editorial, Finalização e Governança (Núcleos 2, 7, 8 e 1).
2. **Objetivo:** Unir definitivamente imagem colorida, títulos/créditos e áudio masterizado em sincronia exata ao frame, executando QC global de ponta a ponta para liberação oficial dos _masters_.
3. **Responsáveis:**
    - **Execução:** Editor Contínuo – Offline & Online (#10).
    - **Validação:** Supervisor de Continuidade & Shot Finaling (#34) [QC visual/sincronia], Colorista (#35) [fidelidade de cor nos codecs], Engenheiro de Mixagem (#43) [canais/sincronia] e Diretor Musical (#37).
    - **Aprovação:** Diretor de Cena (#02), CCO / Showrunner (#01) e Produtor Executivo (#03).
4. **Artefatos de Entrada (_Inputs_):** `D-03`, `D-42` (_Graded Plates_), `D-43` (_Title/Credit Plates_, se ativo), `D-46` (_Final Master Mix_) e `D-47` (_M&E Mix_).
5. **Materiais, Ferramentas ou Sistemas:** DaVinci Resolve / Premiere / Avid, gerador de DCP (`DCP-o-matic / EasyDCP`), validadores de QC automatizado (`Baton / Vidchecker / MediaInfo / FFmpeg`), ferramentas de legendagem (`SRT/VTT/TTML`) e gerador `SHA-256`.
6. **Passo a Passo (Execução):**
    1. **#10** conforma `D-42`, integra títulos/créditos (`D-43`) e sincroniza `D-46`/`D-47` via _2-pop_ (removendo os _pops_ antes da exportação).
    2. **#10** renderiza todas as entregas contratuais de `D-03`: Master Completo, Master _Textless_, DCP Cinema, Streaming HDR/SDR (IMF/ProRes 4444), Web (H.265/H.264) e legendas fechadas (`CC/SRT`), gerando checksums `SHA-256`.
    3. **#34**, **#35** e **#43** executam o **Global QC** automatizado e assistido em tempo real sobre os arquivos finais exportados (checando _black/flash frames_, mapeamento de canais e _lip-sync_). **[Ponto de Atenção: o QC final é sempre realizado sobre o arquivo exportado definitivo — nunca sobre a timeline aberta.]**
    4. **#02**, **#01** e **#03** assinam o termo oficial de _Master Release_.
7. **Artefatos de Saída (_Outputs_):** `D-48` (`Final_Masters_Package` completo + _Textless_ + legendas), `D-49` (`Global_Master_QC_Certificate` + `SHA-256`) e `G-01` (_Master Release_).
8. **Ações Corretivas / Exceções:** _Qualquer falha de sincronia (>0,5 frame), black frame ou erro de canal:_ bloqueio imediato, correção _online_, re-exportação e novo QC integral. _Erro de legenda/crédito:_ _patch_ cirúrgico sem reprocessar cor ou mixagem.
9. **Registros e Controle:** `G-03` (Certificado QC Automatizado + Manual + `SHA-256`), `G-01` (_Master Release_) e KPI **Zero Rejeição em Plataformas/Cinema**.

---

### T-32 — Arquivamento Frio, Apuração _Actual vs. Budget_ e _Post-Mortem_ (_Project Close_)

1. **Setor / Área Responsável:** Infraestrutura, Pipeline, Financeiro e Governança Executiva (Núcleos 9, 5 e 1).
2. **Objetivo:** Preservar permanentemente os ativos reprodutíveis em armazenamento frio verificado, fechar o DRE real (_unit economics_ por minuto) e transformar aprendizados em melhorias do pipeline.
3. **Responsáveis:**
    - **Execução:** Engenheiro de TI (#44), Pipeline TD (#19), Analista Financeiro (#45), Diretor de Produção (#04) e Produtor de Linha (#05).
    - **Validação:** Diretor de CGI (#17) e Diretor Musical (#37).
    - **Aprovação:** Produtor Executivo (#03) e CCO / Showrunner (#01).
4. **Artefatos de Entrada (_Inputs_):** `D-03`, `D-07`, `D-21`, `D-44`, `D-47`, `D-48`, `D-49`, `D-66` (sessões finais), repositórios USD/Nuke e todos os registros `G-01`–`G-05` do projeto.
5. **Materiais, Ferramentas ou Sistemas:** Armazenamento frio (`S3 Glacier / LTO`), verificador de integridade `SHA-256`, ERP/BI financeiro e repositório central de lições aprendidas (_Knowledge Base_).
6. **Passo a Passo (Execução):**
    1. **#44** e **#19** executam _purge_ seletivo de _caches_ descartáveis e empacotam em _Cold Storage_ apenas o pacote 100% reprodutível (_Masters_, _Textless_, _M&E_, sessões finais, ativos travados e Bíblias) com validação `SHA-256`. **[Ponto de Atenção: proibido liberar o storage ativo antes de confirmar a leitura íntegra do arquivo frio via checksum.]**
    2. **#45** consolida o **DRE Real (`Actual vs. Budget`)**, calcula o custo real por minuto finalizado e fecha a `Matriz_Vigencia_Direitos_Final` (`D-51`).
    3. **#04** e **#05** consolidam métricas de OTD, retrabalho e eficácia dos portões; **#01**, **#03**, **#17** e **#37** conduzem o **Post-Mortem** gerando o _backlog_ priorizado de upgrades (`D-52`).
    4. **#03** decreta _Project Close_ e **#44** executa revogação formal de acessos temporários (`G-05`).
7. **Artefatos de Saída (_Outputs_):** `D-50` (`Cold_Archive_Manifest_SHA256`), `D-51` (`DRE_Actual_vs_Budget` + `Unit_Economics` + `Matriz_Direitos`), `D-52` (`Post_Mortem_e_Backlog`), `G-05` (Revogação de acessos) e `G-01` (_Project Close_).
8. **Ações Corretivas / Exceções:** _Divergência de checksum:_ repetição obrigatória do empacotamento antes de apagar _storage_ quente. _Estouro de custo >10% em categoria:_ ação obrigatória de revisão de estimativa/processo em `D-52`.
9. **Registros e Controle:** `G-03` (Manifesto `SHA-256`), `G-05` (Revogação), `G-01` (_Project Close_) e KPI **Redução Contínua de Custo por Minuto e Retrabalho entre Obras**.