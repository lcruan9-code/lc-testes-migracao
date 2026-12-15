# Evolução para testador autônomo — 01: diagnóstico, arquitetura e plano

Data: 2026-12-15. Ambiente: VM Hyper-V `LC-Teste` (Windows 10 LTSC, 1920x1080), LC V4.0.0 build 3011/2026, MySQL 5.5.

## 1. Diagnóstico da arquitetura atual

### Mapa dos componentes (código real)
| Camada | Módulos | Responsabilidade |
|---|---|---|
| Dump e banco | `dump_tabelas.py`, `dumpparse.py`, `conexao.py`, `migracao_db.py`, `limpar_banco.py`, `schema_check.py` | Ler tabelas/contagens do `.sql`, conexão via `rede.txt` (senha só em `.cnf` temporário), backup, aplicar dump, voltar ao marco zero |
| Regras estáticas | `regras_produto.py` (R..), `regras_cadastros.py` (C/F/T/K..), `checa_estoque.py`, `conferir_titulos.py`, `run_suite.py`, `run_cadastros.py` | Achados com severidade BLOQUEIA/CONFIRMA/MEDIA/BAIXA antes de abrir a tela |
| Casos de tela | `roteiro_tela.py` + `roteiro_tela.json` | 1 caso por tabela + casos por assinatura de regra; ações = **coordenadas fixas** no quadro 1456x819 |
| Juiz | `banco_juiz.py`, `veredito_snaps.py`, `.sdd/snap.py` | Snapshot da linha antes/depois do Salvar → gravou / indeterminado / erro; restaura efeitos da tela |
| Orquestração | `rodar_migracao.py` (preparar/finalizar), `registro_migracao.py` | `info.json`, `casos.json`, registro `registros/AAAA-MM-DD_<dump>.md` |
| Execução de tela | `agente_tela.py` (VM), `vm_job.sh`, `vm_ciclo.py`, `enviar_tela.py` | Fila de jobs JSON na VM; ações de uma lista fixa (clique, digitar, tecla, espera, zoom, screenshot); `op_lc` abrir/fechar/foco |
| Infra VM | `criar_vm_teste.ps1`, `preparar_maquina_teste.ps1`, `vm_config_agente.ps1`, `vm_reinicia_agente.ps1`, `lc_janela.ps1` | Criar a VM, tarefa agendada do agente na sessão interativa, foco do LC |

### Como funciona hoje
- **VM e LC**: o agente roda como tarefa agendada no logon do usuário `mig` (sessão 1, a única que vê a tela). `op_lc abrir` lança `java\bin\javaw.exe -jar PI.jar` do LC e guarda o pid; `foco` traz a janela à frente (`lc_janela.ps1`).
- **Interação**: coordenadas fixas do roteiro escaladas para a tela real; login por coordenadas com `{senha}` vindo da variável `LC_SENHA_TESTE` da VM.
- **Capturas**: zoom do diálogo após Salvar (escala 0.4) e screenshot final; o Claude lia as imagens para decidir o resultado.
- **SQL**: `vm_ciclo.py` limpa o banco da VM (marco zero), aplica o dump, gera casos, tira snapshots "antes", roda o job, compara "depois" e restaura.
- **Evidências**: `vm_resultados/<job>/` (PNG + `resultado.json`), `saida_<dump>/`, `registros/` (fora do git: dados de clientes).

### O que funciona / o que falta
- Funciona: pipeline estático, aplicação/restauração do banco, fila de jobs na VM, juiz pelo banco, registro.
- Limitações encontradas na prática: (1) coordenadas quebram com layout diferente (botão Novo vs Duplicar na versão nova do LC; tela "Registro Mensal" que não existe mais); (2) a sequência não verifica estados intermediários — um diálogo inesperado (confirmação R27, registro mensal) fez os cliques seguintes caírem em outra tela; (3) o resultado do Salvar dependia do Claude ler o zoom; (4) nenhum conhecimento persistente sobre as telas.

## 2. Diagnóstico de identificação de elementos Swing (reproduzido na VM)

| Alternativa | Resultado na VM | Evidência |
|---|---|---|
| UI Automation (Windows) | Vê só a janela `SunAwtFrame`; **0 descendentes** | Script UIA executado na sessão 1 com o LC aberto (2026-12-15) |
| Java Access Bridge | JVM do LC é **Java 8u311 32 bits (i586)**; DLLs `*AccessBridge-32.dll` presentes, ponte **desabilitada** (sem `.accessibility.properties`); cliente exigiria Python 32 bits | `java -version`, `java\release`, listagem de `java\bin` |
| **Agente Java (`-javaagent`) dentro da JVM** | **Funciona**: árvore completa com classe, classe Swing base, texto, papel acessível, estado (visível/habilitado/editável/foco), limites em pixels reais, abas, colunas de tabela e a **árvore inteira dos menus** | `inspetor/` + jobs `insp1`, `apr-navegar_produto-*` |
| OCR / referência visual | Não necessário até agora; reservado para componentes desenhados à mão (canvas) se aparecerem | — |
| Coordenadas relativas | Mantidas só como último recurso (`rel` na base) | — |

**Decisão**: o inspetor Java é a fonte primária. Ele é **somente leitura** (comandos `ping` e `arvore`), escuta apenas `127.0.0.1:47011`, nunca expõe o conteúdo de `JPasswordField`, e o agente o anexa automaticamente ao abrir o LC quando `inspetor/lc-inspetor.jar` existe. As ações continuam sendo entrada física (PyAutoGUI) no **centro do componente localizado pela árvore** — "localiza semanticamente, age fisicamente" —, o que testa o caminho real do usuário.

O que o inspetor viu (exemplos reais): login = combo, `JPasswordField`, botões "Entrar"/"Sair"; principal = 18 botões laterais (PDV desabilitado), barra com 11 menus e todos os itens (Cadastros → Produto, Serviço, Cliente, …); Produto = `JDialog` "PRODUTO / …" com 17 elementos estruturais (Novo, Duplicar, Sair, Salvar, rótulos de campo, tabela de pesquisa com colunas INTERNO…STATUS). Componentes do LC não têm `getName()`: a identificação usa tipo + texto + janela.

## 3. Arquitetura de aprendizado

```
             MODO A (aprendizado, supervisionado)            MODO B (autônomo, sem IA)
plano JSON ──► aprender.py ──job──► agente_tela (VM) ◄──job── executor (etapa 3)
 (Claude       │  montar_job          │ inspecionar            │ pré-condição → ação → pós-condição
  escreve)     │  processar ◄─árvores─┘ clicar_elemento        │ banco_juiz + diálogos conhecidos
               ▼                        esperar_elemento       ▼
          conhecimento/  ◄───────────── só VALIDADO ───────────┘
```

- `inspetor/` (Java 8): árvore Swing por socket local.
- `inspetor_cliente.py`: consulta, tipos semânticos (botão, campo, senha, combo, tabela, abas, menu…), `localizar_um` (ambíguo ou ausente = erro, nunca adivinha), centro do componente.
- `telas.py`: assinatura da tela (classe da janela, título sem empresa/versão, modal, chaves estruturais `botao:salvar`, `rotulo:nome:`, `tabela:<colunas>`…), semelhança (Jaccard, limiar 0.8), descrição estrutural **sem valores de registro**, leitura de diálogo (categoria, botões, mensagem com dígitos mascarados).
- `conhecimento_base.py`: um JSON por item + `historico/aprendizado.jsonl`.
- `aprender.py`: plano → job (inspeção antes/depois de cada ação) → registra telas, diálogos, transições e exceções.

### Base de conhecimento (`conhecimento/`)
`telas/`, `acoes/` (comportamentos: tela de origem + ação + seletor → resultado), `dialogos/`, `fluxos/`, `excecoes/`, `historico/`. Referências visuais e evidências ficam **fora do git** (`vm_resultados/`), porque contêm dados de clientes; a base guarda só o caminho da evidência.

Cada item: `id` estável (hash do conteúdo identificador), `descoberto_em`, `atualizado_em`, `origem`, `descricao`, `evidencias`, `estado`, `versao`, `dependencias`, `observacoes`, `sessoes`, `divergencias`.

Estados e regras de promoção:
- `DESCOBERTO`: 1ª observação.
- `EM_VALIDACAO`: ≥ 2 observações consistentes (automático).
- `VALIDADO`: **só por aprovação explícita** (`aprender.py aprovar`), e a aprovação é recusada sem ≥ 3 observações, ≥ 2 sessões e nenhuma divergência em aberto.
- `OBSOLETO`: rejeitado na revisão ou não corresponde mais.
- Divergência (mesma ação, resultado diferente) é registrada **sem sobrescrever** o conhecido e bloqueia a validação.

## 4. Plano incremental

| Etapa | Entrega | Estado |
|---|---|---|
| 1 Diagnóstico e instrumentação | Inspetor Java, ações semânticas no agente, base persistente, `aprender.py`, 1º fluxo aprendido | **feito (ver §5)** |
| 2 Aprendizado de telas | Planos para Cadastros (menu e botões), abas do Produto, pesquisa/seleção, diálogos de Salvar (Sucesso/Atenção/Confirmar), login semântico | próximo |
| 3 Primeiro executor | `executor.py` só com conhecimento VALIDADO: identificar tela → checar pré-condição → localizar → agir → esperar → identificar destino → comparar com o esperado; parar em estado desconhecido preservando evidência. Fluxo: abrir Produto e fechar; depois "salvar produto sem alterar" com juiz do banco. Repetições com reinício entre execuções | pendente |
| 4 Expansão | Demais cadastros, pesquisa/edição, cenários de erro e confirmações; converter os casos de `roteiro_tela.json` em fluxos | pendente |
| 5 Executor completo | Motor de estados, recuperação de diálogos conhecidos, relatório independente | pendente |
| 6 API | `POST /api/v1/migracoes`, `GET /api/v1/migracoes/{job_id}`, fila persistente (reusar a fila de pastas), sem comando arbitrário, banco isolado e restaurável | pendente |

## 5. Resultado real da etapa 1 (2026-12-15)

Plano `planos/navegar_produto.json`: principal → botão lateral "Produto" → cadastro de Produto → botão "Sair" → principal. Seletores semânticos, nenhuma coordenada.

| Sessão (job) | LC reiniciado | Passos ok | Exceções | Ação "abrir Produto" | Ação "Sair" |
|---|---|---|---|---|---|
| `apr-navegar_produto-20261215-081325` | sim | 2/2 | 0 | DESCOBERTO (1) | DESCOBERTO (1) |
| `apr-navegar_produto-20261215-081457` | sim | 2/2 | 0 | EM_VALIDACAO (2) | EM_VALIDACAO (2) |
| `apr-navegar_produto-20261215-081539` | sim | 2/2 | 0 | EM_VALIDACAO (3) | EM_VALIDACAO (3) |

A 1ª sessão foi reprocessada a partir das evidências depois de corrigir uma contagem dupla (o estado "depois" de um passo era contado de novo como "antes" do seguinte).

Recarga em processo novo (`aprender.py identificar`): árvore da principal → `principal` (semelhança 1,0); árvore do Produto → `produto` (1,0); árvore da principal de uma sessão **anterior** ao aprendizado → `principal` (1,0); árvore do login (nunca aprendido) → `ESTADO_DESCONHECIDO` (0,034).

Itens prontos para aprovação (3 observações, 3 sessões, sem divergência), **ainda não aprovados** — a aprovação é da revisão humana.

### Critérios de aceite — situação honesta
| # | Critério | Situação |
|---|---|---|
| 1 | Identificar tela real | ✔ (principal, produto) |
| 2 | Elementos sem depender de coordenadas | ✔ (cliques por seletor; posição lida da árvore viva) |
| 3 | Registrar comportamento de ação | ✔ (2 transições) |
| 4 | Reconhecer resultado da ação | ✔ para navegação; diálogos implementados e testados em unidade, **ainda não observados ao vivo** |
| 5 | Persistir | ✔ |
| 6 | Carregar após reinício | ✔ |
| 7 | Executar fluxo aprendido sem Claude | ✗ etapa 3 |
| 8 | Identificar falha de ação | parcial: elemento ausente/ambíguo para a ação (teste de unidade); não provocado ao vivo |
| 9 | Parar em estado desconhecido | parcial: identificação devolve ESTADO_DESCONHECIDO; parada do executor é etapa 3 |
| 10 | Provar por interface e banco | ✗ (fluxo de navegação não grava) |
| 11 | Relatório independente | ✗ |
| 12 | Sem chamadas a IA | ✔ no código (Python + Java); o Claude só escreveu o plano e disparou |

## 6. Riscos e dependências da VM
- **IP da Default Switch muda a cada boot** (já mudou de 172.23.x para 172.19.x): `LC_VM_HOST` no host; descobrir com `Get-VMNetworkAdapter` (precisa de admin).
- **Registro mensal do LC**: a tela "Parâmetros do sistema / Registrar Online" aparece por período e bloqueia tudo; precisa ser conhecida pelo executor (etapa 2) e hoje exige intervenção.
- **Sessão interativa**: o agente só funciona com o `mig` logado no console; RDP na VM derruba a sessão.
- **Concorrência de mouse**: alguém mexendo na VM durante um job desvia os cliques (FAILSAFE do PyAutoGUI aborta no canto).
- **EDT ocupada**: o inspetor responde em até 10 s; tela carregando = sem resposta → tratar como "carregando", não como erro (etapa 3).
- **Inspetor e versões do LC**: depende de `-javaagent` aceito pela JVM do LC (Java 8 32 bits hoje); compilado com `--release 8`.
- **Dados de clientes**: árvores e prints têm dados reais; ficam só em `vm_resultados/` (fora do git). A base pública guarda só estrutura.
- **Combos/tabelas customizados**: textos de célula vêm de `toString()`; renderers customizados podem divergir do que é desenhado (validar na etapa 2).

## 7. Arquivos desta etapa
Novos: `inspetor/src/lcinspetor/Agente.java`, `inspetor/build.sh`, `inspetor_cliente.py`, `telas.py`, `conhecimento_base.py`, `aprender.py`, `planos/navegar_produto.json`, `conhecimento/` (2 telas, 2 ações, histórico), `test_aprendizado.py`, este documento.
Alterados: `agente_tela.py` (ações `inspecionar`/`esperar_elemento`/`clicar_elemento`, `-javaagent` ao abrir), `test_agente_tela.py` (+3 testes), `vm_ciclo.py` (`LC_VM_HOST`), `.gitignore`, `README.md`.
