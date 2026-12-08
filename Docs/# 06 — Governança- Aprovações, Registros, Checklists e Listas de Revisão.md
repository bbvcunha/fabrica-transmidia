
Este documento formaliza a **Camada Transversal de Controle (`G-01` a `G-05`)** da Fábrica de Animação e Vídeo 3D. Em uma arquitetura orientada a agentes, nenhum avanço de fase acontece por "entendimento informal": toda decisão, crítica, verificação técnica, exceção de escopo e autorização jurídica precisa gerar um registro estruturado, versionado e auditável.

---

## 1. Taxonomia Oficial das 5 Classes de Governança (`G-01` a `G-05`)

|Classe|Nome Oficial|Formato Padrão|Schema Mínimo Obrigatório (Campos-Chave)|Papel na Futura Fábrica Agêntica|
|---|---|---|---|---|
|**G-01**|**Registro Oficial de Portão / Aprovação** (`Gate_Decision_Record`)|`.json` (assinado)|`gate_id`, `task_id`, `artifact_versions[]`, `decision` (`APROVADO` / `APROVADO_COM_CORTES` / `REJEITADO`), `approvers[]`, `timestamp`, `conditions`|**Chave de Desbloqueio do DAG:** o orquestrador só dispara tarefas sucessoras quando `G-01 == APROVADO`.|
|**G-02**|**Atas de Revisão, _Dailies_ e Listas de Alteração** (`Review_Revision_List`)|`.json` / `.md`|`review_id`, `task_id`, `shot_or_asset_id`, `timecode_or_frame`, `severity` (`CRITICA`/`MEDIA`/`POLISH`), `note`, `drawover_ref`, `status` (`ABERTA`/`RESOLVIDA`)|**Memória de Feedback Acionável:** alimenta o loop de correção dos agentes criativos sem perder contexto entre rodadas.|
|**G-03**|**Logs de _Sanity Check_, Calibração, Benchmark e QC** (`Technical_Control_Log`)|`.log` / `.json` / `.pdf`|`check_id`, `validator_tool`, `target_artifact`, `pass_fail`, `metrics{}` (ex.: FPS, VRAM, LUFS, NaNs, SHA-256), `errors[]`|**Gate Determinístico Zero-LLM:** valida integridade técnica via código antes de gastar atenção humana ou tokens de revisão.|
|**G-04**|**Tíquetes de Exceção, _Change Requests_ e _Re-Baseline_** (`Exception_Ticket`)|`.json`|`ticket_id`, `priority` (`P0`/`P1`/`P2`), `origin_task`, `impacted_tasks[]`, `cost_schedule_impact`, `mitigation_plan`, `approval_ref`|**Gestão Formal de Desvios:** impede mudanças silenciosas após um _Lock_ (recalculando impacto em cadeia).|
|**G-05**|**Registros Contratuais, Licenças e Controle de Acesso** (`Legal_Access_Record`)|`.pdf` / `.json`|`record_id`, `entity_or_asset`, `rights_scope` (território/prazo/mídia), `expiration_date`, `access_status` (`ATIVO`/`REVOGADO`)|**Blindagem Jurídica e Segurança TPN:** garante conformidade legal de IP/voz/música e rastreabilidade de acessos.|

---

## 2. Matriz Completa dos 32 Portões de Aprovação (`G-01`)

Todos os 32 portões oficiais do processo, indicando nível de criticidade, valores de decisão permitidos, critério objetivo de aprovação e quem detém poder de assinatura.

|Tarefa|Nome do Portão (`G-01`)|Tipo de Portão|Decisões Permitidas|Critério Objetivo de Liberação|Aprovadores Obrigatórios|
|---|---|---|---|---|---|
|**T-01**|**Greenlight**|**Bloqueante Global**|`Aprovado` / `Aprovado com cortes` / `Rejeitado`|`D-02` (_IP Clearance_ limpo) + `D-01` + `D-03` dentro do teto de orçamento/prazo.|#01 CCO, #03 EP|
|**T-02**|**Schedule Lock**|Estrutural|`Aprovado` / `Rejeitado`|CPM fechado com folgas de revisão + DAG de dependências configurado em `D-05`.|#03 EP|
|**T-03**|**Infra Ready**|**Bloqueante Técnico**|`Aprovado` / `Rejeitado`|_Smoke Test_ (`publish→load→render`) 100% verde + FinOps (70%/90%) e TPN ativos.|#17 CGI Dir., #03 EP|
|**T-04**|**Script Lock**|**Bloqueante (Braintrust)**|`Aprovado` / `Revisão Direcionada` / `Rejeitado`|Roteiro _show don't tell_ + Bíblia Canônica (`D-09`) sem furos lógicos auditada por #34.|#02 Film Dir., #01 CCO|
|**T-05**|**Boards Approved**|Sequencial|`Aprovado` / `Re-board Parcial`|Legibilidade narrativa no mudo, regra 180° intacta e camadas `FG/MG/BG` prontas.|#02 Film Dir. _(val. #08, #15)_|
|**T-06**|**Animatic Lock**|**Bloqueante (Braintrust)**|`Aprovado` / `Aprovado com cortes` / `Rejeitado`|Ritmo, emoção e duração-alvo aprovados no _Braintrust_ + `Turnover 2D` (`D-13`) conferido.|#02 Film Dir., #01 CCO|
|**T-07**|**Env Art Lock**|Estrutural|`Aprovado` / `Revisão`|_Art Bible_ fechada + vistas ortográficas/plantas métricas completas + `D-59` entregue.|#02 Film Dir., #11 Prod. Des.|
|**T-08**|**Char Art Lock**|Estrutural|`Aprovado` / `Revisão`|_Line-up_ métrico + `Model/Expression Sheets` + `D-17` validados por Rig (#23) e CFX (#27).|#11 Prod. Des., #02 Film Dir.|
|**T-09**|**Color Pipeline Lock**|**Bloqueante Cromático**|`Aprovado` / `Recalibrar`|`Master Color Script` + `Show LUT/OCIO` calibrados em _Macbeth_ e distribuídos por #19.|#11 Prod. Des., #02 Film Dir.|
|**T-10**|**Casting Lock**|Legal / Criativo|`Aprovado` / `Nova Audição`|Elenco titular + reserva aprovados em teste de química + contratos `G-05` assinados.|#02 Film Dir. _(val. #03, #45)_|
|**T-11**|**Voice Lock**|**Bloqueante p/ Animação**|`Aprovado` / `Pickup Necessário`|Faixas limpas 48k/24b montadas no corte + transcrição de fonemas (`D-23`) validada.|#02 Film Dir., #37 Audio EP|
|**T-12**|**Previs Approved**|Sequencial|`Aprovado` / `Ajustar Câmera`|`Camera Bible` fechada + cenas complexas validadas em ritmo 3D pelo Editor (#10).|#02 Film Dir. _(val. #15)_|
|**T-13**|**Layout Lock**|**Bloqueante (Braintrust)**|`Aprovado` / `Revisão`|100% câmeras travadas (`D-26`) + `Frustum Report` (`D-28`) + continuidade validada (#34).|#02 Film Dir., #05 Line Prod.|
|**T-14**|**Tech Ready**|**Bloqueante Técnico**|`Aprovado` / `Re-otimizar R&D`|Benchmarks R&D dentro do teto VRAM/tempo + `D-60` (AOVs/Nuke) + `D-30` ativos.|#17 CGI Dir.|
|**T-15**|**Model Lock**|Estrutural|`Aprovado` / `Retorno Modelagem`|_Model Sanity Check_ 100% verde + UVs/topologia aprovadas (#22/#23) + `D-61` pronto.|#20 Model Sup., #11 Prod. Des.|
|**T-16**|**Lookdev Lock**|Estrutural|`Aprovado` / `Ajustar Shader`|_Turntables_ calibrados em ACES, faixas PBR válidas e tempo de render aprovado (#30).|#11 Prod. Des., #02 Film Dir.|
|**T-17**|**Rig Lock**|**Bloqueante p/ Animação**|`Aprovado` / `Otimizar Rig`|_ROM Test_ limpo, FACS completo e performance _viewport_ >= 24 FPS validada (#24).|#17 CGI Dir., #24 Anim. Sup.|
|**T-18**|**Animation / Picture Lock**|**Bloqueante Global**|`Aprovado` / `Polish Pendente`|Atuação e _lip-sync_ aprovados + _preroll_ (20–50f) intacto + `Picture Lock` (`D-63`) emitido.|#02 Film Dir., #24 Anim. Sup.|
|**T-19**|**Crowd Lock** _(Opcional)_|Condicional|`Aprovado` / `Ajustar` / `N/A`|Zero clones/colisões grosseiras + uso de RAM dentro do limite (`D-35`).|#02 Film Dir., #17 CGI Dir.|
|**T-20**|**CFX Lock**|Técnico / Artístico|`Aprovado` / `Re-simular`|Tecido/cabelo sem _jitter_ nem penetração em câmera + vetores de velocidade intactos.|#02 Film Dir., #17 CGI Dir.|
|**T-21**|**VFX Lock**|Técnico / Artístico|`Aprovado` / `Re-otimizar`|_Slap comps_ aprovados + _caches_ VDB/USD dentro da cota de disco + AOVs FX fechados.|#02 Film Dir., #11, #17|
|**T-22**|**Assembly Pass**|Barreira Sanitária|`Aprovado` / `Devolver Origem`|100% camadas USD com selo `Lock` + zero links quebrados + conferência canônica (#34).|#17 CGI Dir., #30 DP-Light|
|**T-23**|**Lighting Lock**|Técnico / Fotográfico|`Aprovado` / `Re-render Parcial`|Fidelidade ao _Color Script_, zero _black frames_, 100% AOVs completos e custo sob teto.|#02 Film Dir., #11, #30|
|**T-24**|**Comp Lock**|Técnico / Óptico|`Aprovado` / `Ajustar Script`|Integração óptica fiel à _Camera Bible_, `NaN/Inf = 0` e latitude linear ACES intacta.|#02 Film Dir., #11, #32|
|**T-25**|**Visual QC Pass**|**Bloqueante Global**|`Aprovado` / `Finaling` / `Reabrir P0`|Zero desvios de continuidade (`D-09`) e zero microdefeitos físicos/ópticos quadro a quadro.|#02 Film Dir., #34 Cont./Fin.|
|**T-26**|**Color Lock**|Técnico / Estético|`Aprovado` / `Ajustar Trim`|_Hero Grade_ aprovado + _trim passes_ HDR/DV, P3 e SDR 100% dentro do gamut legal.|#02 Film Dir., #11 Prod. Des.|
|**T-27**|**Graphics Lock** _(Opcional)_|Condicional|`Aprovado` / `Corrigir Texto` / `N/A`|Zero erros ortográficos/contratuais nos créditos, _title safe_ e _alpha_ limpo (_Textless_ intacto).|#11 Prod. Des., #02, #10|
|**T-28**|**Music Lock**|Artístico / Legal|`Aprovado` / `Ajustar Cue`|Sincronia exata a `D-63`, _headroom_ (-6 dBFS) limpo nos _stems_ e _Cue Sheet_ validada (#45).|#37 Audio EP, #02 Film Dir.|
|**T-29**|**Sound Lock**|Técnico / M&E|`Aprovado` / `Completar M&E`|Sincronia ao frame, originalidade sonora e cobertura 100% de ações visíveis para M&E.|#37 Audio EP, #02 Film Dir.|
|**T-30**|**Audio QC Pass**|**Bloqueante Global**|`Aprovado` / `Re-mixar`|_Loudness/True Peak_ certificados + auditoria M&E com diálogo mutado 100% limpa.|#02 Film Dir., #37 Audio EP|
|**T-31**|**Master Release**|**Bloqueante Entrega**|`Aprovado` / `Bloquear Expedição`|QC Global assistido sobre arquivos finais (zero erros de sincronia/codec/canal) + `SHA-256`.|#02 Film Dir., #01 CCO, #03 EP|
|**T-32**|**Project Close**|Encerramento|`Aprovado` / `Pendência Arquivo`|_Cold Archive_ verificado (`SHA-256`), DRE fechado, _Post-Mortem_ emitido e acessos revogados.|#03 EP, #01 CCO|

---

## 3. Catálogo de Atas, Revisões (`G-02`), Logs Técnicos (`G-03`), Exceções (`G-04`) e Legais (`G-05`)

### 3.1 Atas de Revisão, _Dailies_ e Listas de Alteração (`G-02`)

- **Atas de _Braintrust_ (`T-04`, `T-06`, `T-13`):** lista vinculante de cortes, reescritas ou rearranjos estruturais emitida por `#01 CCO` e registrada por `#05 Line Producer`.
- **Notas de _Pitch_ de Sequência (`T-05`):** apontamentos de _staging_, eixo e legibilidade visual sobre _thumbnails_ e _storyboards_.
- **Atas de _Spotting Session_ (`T-10`, `T-28`):** definição minuto a minuto de entradas musicais, silêncios dramáticos e eventos acústicos.
- **Listas de _Draw-overs_ e _Paint-overs_ (`T-07`, `T-08`, `T-15`, `T-16`, `T-18`, `T-23`, `T-24`):** anotações gráficas diretamente sobre _turntables_, _playblasts_ e _slap comps_ (SyncSketch/ShotGrid) com ID de _shot/asset_ e frame exato.
- **Comparativos _A/B Wipe_ de _Shot Finaling_ (`T-25`):** comprovação visual antes/depois de cada microdefeito reparado antes da emissão do selo `Visual_QC_Pass`.

### 3.2 Logs de _Sanity Check_, Calibração, Benchmark e QC (`G-03`)

- **Fase 0 (`T-01` a `T-03`):** Checklist de _IP Clearance_, Relatório de Caminho Crítico (CPM), Log de _Smoke Test_ de pipeline e Checklist de Segurança/Backup TPN.
- **Fases 1–3 (`T-04` a `T-11`):** Checklist Dramatúrgico & Auditoria Canônica, Checklist de Legibilidade Visual, Checklist de _Turnover_ (`frame count` = 100%), Checklist de _Call-outs_/Anatomia/CFX, Relatório de Calibração `OCIO/Macbeth` + _hash_ da `Show LUT`, e Relatório Técnico de Captação Vocal (piso de ruído/clipping).
- **Fases 4–6 (`T-12` a `T-21`):** Checklist de Adesão à _Camera Bible_, _Layout Sanity Check_ + Economia de _Frustum_, Benchmark de R&D (tempo/frame e VRAM) + Suite de Testes de _Sanity Checkers_, _Model Sanity Check_, Checklist PBR/ACES/_mipmaps_, Benchmark FPS de _Rig_ + Checklist FACS, _Anim Sanity Check_ (_preroll/frame range_), _Crowd QC_, _CFX Sanity Check_ e Relatório de Consumo de Disco/Farm + Atributos VDB.
- **Fases 7–9 (`T-22` a `T-32`):** Manifesto de Versões USD + _Assembly Sanity Check_, _Render QC_ (frames íntegros, AOVs, custo/frame), _Comp Sanity Check_ (`NaN/Inf = 0`, ACES), Relatório de Auditoria por Frame + _First-Pass Yield_, Relatório de Escópio/Gamut/Dolby Vision, Checklist Ortográfico/_Title Safe_ de Créditos, Checklist Técnico de _Stems_ Musicais, Checklist de Completude M&E, Relatório Certificado de _Loudness/True Peak_, Certificado de _Global QC_ + Checksums `SHA-256` e Manifesto `SHA-256` de _Cold Archive_.

### 3.3 Tíquetes de Exceção, _Change Requests_ e _Re-Baseline_ (`G-04`)

- **Re-baseline de Cronograma/Escopo (`T-02`):** acionado obrigatoriamente após mudanças de inventário em `T-04` (`D-10`) ou `T-06` (`D-13`).
- **Alerta de Custo/Loop Anômalo (`T-03`, `T-21`, `T-23`):** bloqueio preventivo de _jobs_ em nuvem/farm acima da curva planejada (70%/90%).
- **Solicitação de _Pickup / ADR_ (`T-11`, `T-18`):** autorização formal de regravação vocal cirúrgica após o _Voice Lock_.
- **Exceção de Mudança de Câmera Pós-_Layout Lock_ (`T-13`):** exige assinatura de `#02` e `#05` + recálculo automático do _Frustum Report_.
- **Devolução Sanitária de _Assembly_ (`T-22`):** trava o _shot_ e abre tíquete urgente para o departamento de origem corrigir _cache_/textura quebrada.
- **Tíquete de Emergência `P0` de Continuidade (`T-25`):** reabertura cirúrgica de departamento 3D para falha grave (figurino errado, objeto ausente) não resolvível em menos de 4 horas em Finaling.
- **_Change List_ Editorial Pós-_Picture Lock_ (`T-28`, `T-29`, `T-30`):** delta exato de frames emitido por `#10` para reconformação de música, som e mixagem.

### 3.4 Registros Contratuais, Licenças e Controle de Acesso (`G-05`)

- **Liberações de Propriedade Intelectual (`T-01`):** comprovantes de domínio público, cessão de adaptação literária e limites territoriais.
- **Contratos de Voz e Licenciamento Musical (`T-10`, `T-28`):** cessões de direitos conexos de elenco vocal, _sync/master rights_ e _Music Cue Sheet_ validada para registro autoral.
- **Licenças de Fontes e Bibliotecas (`T-27`, `T-29`):** comprovação de licenciamento comercial de tipografias e bancos sonoros.
- **Provisionamento e Revogação de Acessos (`T-03`, `T-32`):** log de abertura de credenciais/VPN no início e revogação formal no _Project Close_ (conformidade TPN).

---

## 4. Protocolo Padrão de Reprovação e _Loop_ de Correção

1. **Falha Técnica (`G-03 = FAIL`):** não chega ao aprovador humano/criativo. O _Sanity Checker_ devolve automaticamente ao executor com o JSON de erros para autocorreção imediata.
2. **Reprovação Criativa (`G-01 = REJEITADO` ou `REVISÃO`):** o aprovador obrigatoriamente anexa um `G-02` estruturado (apontando _shot/asset_, _timecode_, severidade e critério objetivo de aceite). O executor corrige apenas os itens abertos e incrementa versão (`v002`).
3. **Limite de Retrabalho (Trava Anti-Loop Infinito):** atingidas **3 rodadas de reprovação** na mesma tarefa, o sistema dispara automaticamente um tíquete `G-04` escalando para `#04 Head of Production` + `#02 Film Director` (ou `#17 CGI Director`) para intervenção estrutural ou simplificação de escopo.
4. **Regra de Imutabilidade Pós-_Lock_:** qualquer alteração em um artefato já selado por `G-01` exige obrigatoriamente a abertura prévia de `G-04` mapeando todos os nós dependentes no DAG (Arquivo 05) que precisarão ser reprocessados.