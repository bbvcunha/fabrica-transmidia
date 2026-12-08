# 01 — Organograma Básico da Fábrica Audiovisual (Versão Higienizada)

> **Nota de Integridade Canônica:** Este arquivo preserva integralmente as Seções 1 a 4 da especificação organizacional (Camada 0). O apêndice legado duplicado das Job Descriptions foi removido para evitar conflito de contexto em agentes de código. A fonte canônica única das 45 fichas detalhadas é o **Arquivo 02 (`# 02 — Lista Completa de Job Descriptions`)**.

Documento de arquitetura organizacional de referência para produção audiovisual CGI/3D de padrão cinematográfico, estruturado a partir da convergência entre a espinha técnica e sonora de boutique CGI (modelo Zombie Studio) e o motor narrativo e cinematográfico de estúdio de cinema (modelo Pixar), já auditado e preparado para tradução em arquitetura multi-agente (entrada: livro ou história; saída: obra audiovisual masterizada).

---

## 1. Premissas e Regras Estruturais da Arquitetura

- **Total de Cargos / Funções:** 45 funções granulares distribuídas em 9 núcleos operacionais.
- **Integridade Referencial (Pós-Auditoria):**
  - **Sem Atendimento ao Cliente (*Client Services*) no núcleo padrão:** como a fábrica recebe obra própria (livro/história), o papel comercial B2B fica fora do núcleo principal (acionável apenas em operação comercial externa).
  - **Regime Duplo de Continuidade (#34):** atua desde a Fase 1 como *Guardião de Cânone / Script Supervisor* (evitando *drift* de identidade, figurino e geografia) e na Fase 7 como *Shot Finaling Técnico*.
  - **Portão Bloqueante de IP e Custos na Fase 0 (#45):** nenhuma hora de produção avança sem *IP Clearance* e teto de *compute/APIs* configurados.
  - **Separação Limpa no Núcleo 1 (#04, #05 e #06):** #04 governa capacidade e caminho crítico; #05 gerencia estado de *assets/shots* e *dailies*; #06 governa filas e dependências bloqueantes *(na etapa de agentes, #05 e #06 fundem-se com #04 no `Core_DAG_Orchestrator`)*.
  - **Classificação de 4 *Leaf Nodes* (#26, #36, #40 e #42):** funções de execução pura sob especificação fechada, sem autoridade de validação/aprovação sobre etapas anteriores (candidatos prioritários a ferramentas/APIs dedicadas).
  - **Escopos Específicos Formalizados:** *Matte Painting* 2D/2.5D atribuído a #12 (Conceito) e #33 (Composição); *Static Groom & Cloth Master Assets* atribuído a #27 (CFX) em parceria com #21 (Modelagem) e #22 (Lookdev); captação técnica de voz operada por #39/#43 e captação de Foley operada por #41 (eliminando qualquer cargo fantasma de gravação).

---

## 2. Comitês Transversais de Governança

1. **Comitê *Braintrust* (Narrativa e Qualidade Criativa):** presidido por `#01 CCO / Showrunner`, com participação obrigatória de `#02 Film Director`, `#07 Roteirista`, `#08 Head of Story`, `#10 Editor Contínuo`, `#15 DP – Câmera` e `#34 Supervisor de Continuidade`. Atua com poder de veto e corte nos portões *Script Lock* (`T-04`), *Animatic Lock* (`T-06`) e *Layout Lock* (`T-13`).
2. **Comitê Unificado de Cor e Luz (Pré-Produção à Masterização):** composto por `#11 Production Designer`, `#14 Color Script Artist`, `#30 DP – Iluminação` e `#35 Colorista`, com suporte técnico de `#19 Pipeline TD`. Opera desde a `T-09` para travar `ACEScg`, `OCIO` e `Show LUT` antes de Lookdev, Lighting, Composição e Grading.

---

## 3. Estrutura Hierárquica por Núcleo (45 Cargos)

### Núcleo 1: Governança Executiva, Criativa e Orquestração (6 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **01** | Diretor Criativo Executivo / CCO (Showrunner) | Fundador / Conselho | Liderança Executiva | Visão artística global, régua autoral e presidência do *Braintrust*. |
| **02** | Diretor de Cena (Film Director) | #01 CCO | Liderança Criativa | Líder narrativo, estético, performático e sonoro da obra do início ao fim. |
| **03** | Produtor Executivo (Executive Producer) | Fundador / Conselho | Liderança Executiva | Viabilidade econômica, orçamento mestre, direitos autorais e estratégia de entrega. |
| **04** | Diretor de Produção / Gerente de Produção (Head of Production) | #03 Executive Producer | Liderança Operacional | Cronograma mestre (CPM), capacidade produtiva e arbitragem entre núcleos. |
| **05** | Produtor de Linha / Coordenador de Produção (Line Producer) | #04 Head of Production | Coordenação *(Fusão Agêntica c/ #06)* | Gestão diária de estado de *assets/shots*, *dailies* e pacotes de *turnover*. |
| **06** | Coordenador de Agenda e Recursos (Agenda & Resource Coordinator) | #04 Head of Production | Coordenação *(Fusão Agêntica c/ #05)* | Fila de execução, matriz de dependências bloqueantes e alocação de recursos. |

### Núcleo 2: Desenvolvimento Narrativo, Adaptação e Editorial (4 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **07** | Roteirista / Adaptador Literário (Screenwriter) | #01 CCO / #02 Diretor | Especialista Core | Converte livro/história em roteiro audiovisual master e Bíblia Narrativa. |
| **08** | Supervisor de História (Head of Story) | #02 Film Director | Supervisão | Protege clareza narrativa, arco emocional e encenação no *storyboard*. |
| **09** | Artista de Storyboard (Story Artist) | #08 Head of Story | Especialista Core | Decupa o roteiro em quadros sequenciais de ação, expressão e *staging*. |
| **10** | Editor Contínuo – Offline & Online (Film Editor) | #02 Diretor / #05 Line | Especialista Transversal | Monta do *Story Reel / Animatic* inicial ao *Picture Lock* e conformação *Online*. |

### Núcleo 3: Direção de Arte e Design Visual (4 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **11** | Designer de Produção / Diretor de Arte (Production Designer) | #02 Diretor / #01 CCO | Liderança Visual | Define *Art Bible*, linguagem estética global e coerência visual do universo. |
| **12** | Artista Conceitual – Cenários e Objetos (Concept Artist) | #11 Production Designer | Especialista Core | Cria *environment concepts*, plantas métricas, *prop call-outs* e *matte paintings* 2D. |
| **13** | Designer de Personagem (Character Designer) | #11 Production Designer | Especialista Core | Desenvolve silhuetas, *line-up* de escalas, *model/expression sheets* e guias de *groom*. |
| **14** | Artista de Color Script (Color Script Artist) | #11 Production Designer | Especialista Core | Mapeia o arco emocional de cor e luz da obra (integrado a #30 e #35). |

### Núcleo 4: Cinematografia Virtual e Layout 3D (2 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **15** | Diretor de Fotografia – Câmera (DP – Camera) | #02 Film Director | Liderança Fotográfica | Define *Camera Bible*, kit de lentes, linguagem de câmera e geografia espacial. |
| **16** | Artista de Layout 3D e Previs (3D Layout & Previs Artist) | #15 DP – Camera | Especialista Core | Executa *Previs* de cenas complexas, monta *Layout 3D*, *Frustum Check* e trava câmeras. |

### Núcleo 5: Engenharia de Pipeline e Produção de Ativos 3D (7 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **17** | Diretor de CGI / Supervisor Técnico (CGI Director / Supervising TD) | #04 Head Prod. / #01 CCO | Liderança Técnica 3D | Governa arquitetura técnica 3D, padrões de qualidade e viabilidade de render. |
| **18** | Diretor Técnico de CGI (CGI Technical Director / Generalist TD) | #17 CGI Director | Especialista Sênior R&D | Executa provas de conceito (R&D), *HDAs* procedurais e destrava gargalos de cena. |
| **19** | Pipeline TD (Pipeline Technical Director) | #17 CGI Director | Engenharia de Software | Constrói integrações entre DCCs/agentes, *publishers*, schemas USD e *Sanity Checkers*. |
| **20** | Supervisor de Modelagem (Modeling Supervisor) | #17 CGI Director | Supervisão 3D | Garante excelência escultural, topologia de deformação e *Model Lock*. |
| **21** | Artista de Modelagem 3D (3D Modeler) | #20 Modeling Supervisor | Especialista Core | Modela *blockout proxies*, malhas *hi-res*, retopologia, *baking* e UVs/UDIMs. |
| **22** | Artista de Lookdev / Sombreamento (Look Development Artist) | #17 CGI / #11 Art Dir. | Especialista Core | Produz texturas UDIM, materiais PBR/MaterialX e *shaders* calibrados em ACES. |
| **23** | Artista de Rigging (Rigging Artist / Character TD) | #17 CGI Director | Especialista Core | Constrói esqueletos digitais, deformadores e controles faciais (*FACS / lip-sync*). |

### Núcleo 6: Animação, Simulação e Efeitos (5 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **24** | Supervisor / Diretor de Animação (Animation Supervisor) | #02 Diretor / #17 CGI | Supervisão Performática | Define bíblia de movimento, aprova atuação/lip-sync e garante coesão estilística. |
| **25** | Animador 3D (3D Character Animator) | #24 Animation Supervisor | Especialista Core | Executa *blocking*, *spline*, *polish*, atuação corporal/facial e *lip-sync* por *shot*. |
| **26** | Artista de Multidão (Crowds Artist / Crowd TD) | #24 Anim. / #17 CGI | **Leaf Node (Sob Demanda)** | Simula figuração secundária em grande escala sob especificação fechada. |
| **27** | Supervisor Técnico de Animação / CFX (Technical Animation Supervisor) | #17 CGI Director | Supervisão Simulação | Constrói ativos estáticos e simula tecidos, cabelos/pelos, colisões e *shot sculpt*. |
| **28** | Artista de VFX (FX / VFX Artist) | #17 CGI Director | Especialista Core | Produz simulações dinâmicas ambientais/especiais (água, fogo, fumaça, destruição, magia). |

### Núcleo 7: Montagem de Cena, Iluminação, Composição, Cor e Finaling (8 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **29** | Assembler / Montador de Cena (Scene Assembler) | #17 CGI / #30 DP-Light | Especialista Core | Consolida *caches*, cenários, câmeras e *lookdev* na cena mestre USD otimizada. |
| **30** | Diretor de Fotografia – Iluminação (DP – Lighting) | #02 Diretor / #11 Art Dir. | Liderança Fotográfica | Traduz *Color Script* em *Master Lighting Rigs* e direção luminosa cinematográfica. |
| **31** | Artista de Iluminação (Lighting Artist) | #30 DP – Lighting | Especialista Core | Propaga iluminação por *shot*, otimiza *sampling* e renderiza *multi-layer EXRs* (AOVs). |
| **32** | Supervisor de Composição (Compositing Supervisor) | #17 CGI / #02 Diretor | Supervisão Pós | Define *Master AOV Spec*, *Nuke Template* e consistência óptica final da imagem. |
| **33** | Artista de Composição (Compositor) | #32 Comp Supervisor | Especialista Core | Integra passes 3D, VFX, *matte paintings* 2.5D, óptica de lente e acabamento linear. |
| **34** | Supervisor de Continuidade e Qualidade / Shot Finaling | #02 Diretor / #17 CGI | Supervisão QA Transversal | **Regime 1:** Guardião do *Canon State Ledger* (Fases 1–6). **Regime 2:** *Shot Finaling* e *Visual QC Pass* (Fase 7). |
| **35** | Colorista (Colorist / DI Colorist) | #02 Diretor / #11 Art Dir. | Especialista Transversal | Define `OCIO/ACES` + `Show LUT` na pré-produção e executa *Color Grading* HDR/DV/P3/SDR. |
| **36** | Motion Designer (Motion Graphics Designer) | #11 Art Dir. / #10 Editor | **Leaf Node (Sob Demanda)** | Executa títulos, créditos, FUI e *templates* de localização sob especificação fechada. |

### Núcleo 8: Produção de Áudio, Voz, Trilha e Som (7 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **37** | Diretor Musical / Produtor Executivo de Áudio (Music Director / Audio EP) | #02 Diretor / #03 EP | Liderança Sonora | Lidera *Sonic Bible*, direção musical, cronograma sonoro, orçamento e direitos de áudio. |
| **38** | Compositor de Trilha Sonora (Music Composer) | #37 Music Director | Especialista Core | Compõe, orquestra e entrega *stems* de trilha original sincronizados ao corte. |
| **39** | Diretor de Voz e Elenco (Voice Director & Casting Producer) | #37 Audio EP / #02 Dir. | Supervisão Vocal | Seleciona elenco (*casting*), dirige sessões/captação vocal e entrega *Locked Voice Tracks*. |
| **40** | Locutor e Ator de Voz (Voice Over Artist & Voice Actor) | #39 Voice Director | **Leaf Node (Elenco)** | Executa performance vocal dos personagens, narração e *efforts* orgânicos em estúdio. |
| **41** | Sound Designer (Designer de Som) | #37 Music Director | Especialista Core | Cria ambientes, *hard FX*, texturas sonoras originais e opera captação/integração de Foley. |
| **42** | Artista de Foley (Foley Artist) | #41 Sound Des. / #37 Dir. | **Leaf Node (Sob Demanda)** | Performa passos, tecidos e manipulação de objetos sincronizados ao frame (cobertura M&E). |
| **43** | Engenheiro de Mixagem e Masterização (Re-recording Mixer) | #37 Music Director | Especialista Finalização | Equilibra diálogos, FX e música, espacializa (Atmos/5.1/Stereo), valida *loudness* e gera M&E. |

### Núcleo 9: Infraestrutura, Renderização e Governança Operacional (2 cargos)

| ID | Cargo / Função | Reporte Direto | Classe | Missão Principal |
| :--- | :--- | :--- | :--- | :--- |
| **44** | Engenheiro de Infraestrutura, TI e Render Farm (IT / Rendering TD) | #04 Head Prod. / #03 EP | Engenharia Infra | Sustenta *storage*, redes, GPUs/nuvem, *render farm*, segurança TPN e *cold archive*. |
| **45** | Analista Financeiro, Fiscal e de Direitos (Finance, Tax & Rights) | #03 Executive Producer | Governança Legal/FinOps | Portão de *IP Clearance* na Fase 0, FinOps (nuvem/APIs), DRE *Actual vs. Budget* e fiscal. |

---

## 4. Visão Hierárquica Resumida (Cadeia de Comando)

```text
Conselho / Solicitante (Input: Obra Original + Parâmetros)
 ├── #01 CCO / Showrunner [Preside Braintrust]
 │    └── #02 Film Director
 │         ├── #07 Roteirista
 │         ├── #08 Head of Story ──> #09 Story Artist
 │         ├── #10 Editor Contínuo (Offline & Online)
 │         ├── #11 Production Designer ──> #12 Concept | #13 Character | #14 Color Script | #36 Motion [Leaf]
 │         ├── #15 DP – Camera ──> #16 Layout 3D & Previs
 │         ├── #30 DP – Lighting ──> #31 Lighting Artist
 │         ├── #35 Colorista [Comitê Unificado de Cor e Luz com #11, #14 e #30]
 │         └── #34 Supervisor de Continuidade (Cânone + Shot Finaling)
 ├── #03 Executive Producer
 │    ├── #45 Financeiro, Fiscal & Direitos [Portão Fase 0 + FinOps + DRE]
 │    ├── #37 Music Director / Audio EP
 │    │    ├── #38 Compositor
 │    │    ├── #39 Voice Director ──> #40 Ator de Voz [Leaf]
 │    │    ├── #41 Sound Designer ──> #42 Foley Artist [Leaf]
 │    │    └── #43 Re-recording Mixer & Mastering
 │    └── #04 Head of Production
 │         ├── #05 Line Producer [Fusão Agêntica c/ #06]
 │         ├── #06 Agenda Coordinator [Fusão Agêntica c/ #05]
 │         ├── #44 Engenheiro de TI & Render Farm
 │         └── #17 CGI Director / Supervising TD
 │              ├── #18 CGI TD (R&D) & #19 Pipeline TD (Software/Sanity Checkers)
 │              ├── #20 Modeling Sup. ──> #21 Modeler | #22 Lookdev | #23 Rigging
 │              ├── #24 Animation Sup. ──> #25 Animator | #26 Crowds [Leaf]
 │              ├── #27 CFX Supervisor & #28 VFX Artist
 │              ├── #29 Scene Assembler
 │              └── #32 Comp Supervisor ──> #33 Compositor
```
