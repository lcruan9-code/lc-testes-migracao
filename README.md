# Testes de migração (LC ERP)

Ferramentas para validar dumps `.sql` de migração no LC ERP (Java Swing + MySQL 5.5): regras estáticas sobre os dados, aplicação controlada no banco de teste, casos mínimos de tela automatizados e um registro por migração. O banco é o juiz: cada caso de tela é conferido comparando a linha antes/depois do Salvar.

> Este repositório tem só código, roteiros de tela e documentação. Dumps, backups, registros de rodadas, snapshots e capturas de tela (dados de clientes) não são versionados. A conexão vem de um `rede.txt` local fora do repositório e a senha de teste do LC de uma variável de ambiente.

A cada dump `.sql` de migração: backup, aplicação, análise estática, casos mínimos de tela e registro.

## Uso
```powershell
python -I rodar_migracao.py "<dump.sql>"                 # backup + aplica + estatica + gera casos de tela
python -I rodar_migracao.py "<dump.sql>" --sem-aplicar   # so analise (dump ja aplicado)
python -I rodar_migracao.py --finalizar <saida_dir> resultados.json "<gravacao>" ...   # gera registros/AAAA-MM-DD_<dump>.md
python -m pytest -q                                      # testes
```
Exit: 0 ok, 1 há BLOQUEIA, 3 dump recria usuario/funcao (use `--permitir-usuario` só se for intencional), 4 erro de banco/conexão.

## Tela (baixo custo)
1. `lc_janela.ps1` minimiza Opera/Spotify/Discord e traz o LC à frente (eles viram retângulos pretos nos prints).
2. Cada caso de `saida_<dump>/casos.json` (ações vêm de `roteiro_tela.json`) roda em UM `computer_batch`, sem print.
3. Leitura do resultado (`config_leitor.json` = `banco`): `.sdd`-style snapshot da linha antes/depois (`banco_juiz.py`). "gravou" = linha mudou. "indeterminado" = linha igual (já salva antes ou barrada) -> um zoom pequeno (escala ~0.4) só do diálogo.
4. Access Bridge/UI Automation NÃO funciona com o Swing do LC (0 elementos; cliente JAB exigiria Python 32 bits).

## Arquivos
`dump_tabelas`, `conexao` (lê `rede.txt`, senha só em `.cnf` temporário), `migracao_db`, `checa_estoque`, `roteiro_tela(.json)`, `banco_juiz`, `registro_migracao`, `rodar_migracao`; regras em `regras_produto.py` / `regras_cadastros.py` (`run_suite.py`, `run_cadastros.py`, `schema_check.py`).

## Ordem obrigatória de uma rodada
1. Feche o LC. 2. `python -I limpar_banco.py "<marco_zero.sql>"` (backup completo + marco zero) e `--verificar`. 3. `python -I rodar_migracao.py "<migracao.sql>"`. 4. SÓ ENTÃO abra o LC (`javaw -jar -Xms512m PI.jar` em `C:\LC sistemas - Softhouse`) e o Claude faz o login sozinho (`_login` em `roteiro_tela.json`): dropdown Login -> ADMIN, senha de teste, Entrar, e na tela "Registro Mensal" clica em Sair (ESC). Memória: `lc-login-teste.md`. 5. Casos de tela + `--finalizar`.
O LC carrega categorias, fornecedores, grupos, NCM etc. na abertura: trocar o banco com o LC aberto deixa os combos velhos e o Salvar REESCREVE categoria/fornecedor/grupo/NCM/CEST do produto com o primeiro item da lista (corrompe a linha). `banco_juiz` agora devolve "erro" se um snapshot vier vazio.

## Aprendizados
- Nomes repetidos de grade são normais (R23 = atenção). R10-12 (preços zerados) bloqueiam; R25/R23 só ao criar/alterar.
- Produto inativo some da pesquisa. Dump não deve recriar `usuario`/`funcao`.
- Login de teste do LC: ADMIN (senha de teste informada pelo usuário na sessão).
- Histórico das rodadas anteriores: `registros/historico-ate-2026-12-09.md`.


## Contas a Receber / Pagar (teste padrao)
Sequencia no `roteiro_tela.json` (receber/pagar): duplo clique no 1o titulo (abre o Detalhamento; titulo com problema no banco da erro aqui) -> Sair -> botao Pesquisar -> Pesquisar no dialogo SEM filtros (traz todos). Depois comparar: `python -I conferir_titulos.py` (registros, total, vencido, vencendo) com o contador "N Registros" e os cards da tela (Total a Receber/Pagar, Vencido, Vencendo; a tela usa `valor_original`, vencendo = vence hoje) e algumas linhas da grade.

## Fora do escopo (decisao do usuario)
- Cadastros padrao do sistema: **cliente 1** (nem fica disponivel na tela), **fornecedores 1 e 2**. Nao entram em regras nem em casos de tela (`PADRAO_ATE` em `roteiro_tela.py`; regras usam `id > 2`).
- Dashboard: nao sera testado.
- Criacao de registros novos (produto novo, nome/barras repetido ao criar etc.): nao testar. O sistema ja e testado por outra pessoa; o foco e a MIGRACAO: registros migrados que dao erro ao abrir/salvar e informacoes faltantes ou inconsistentes para o sistema (regras estaticas + 1 caso de tela por tabela + conferencia de totais com o banco).

## Categoria, Subcategoria e Grupo de Tributacao - Saida
Sequencias no `roteiro_tela.json` (categoria/subcategoria/grupotributacao): pesquisa pelo codigo (`{id}`), duplo clique, Salvar sem alterar, zoom na mensagem. Menus: Cadastros > Categoria/Subcategoria (aba Subcategoria); Cadastros > Fiscal > Grupo de Tributacao - Saida. Cadastro padrao fora do teste: grupo 1. Efeitos conhecidos do Salvar (nao sao erro da migracao): zera `subcategoria.id_categoria`; NCM/CEST duplicados com codigo 00000000 viram o padrao (id 1). Restaurar com UPDATE se precisar manter o banco fiel ao dump.

## Fabricante, CST, CEST e NCM
Sequencias no `roteiro_tela.json` (fabricante/cst/cest/ncm). CST abre a 1a linha (a tela ja lista tudo); CEST e NCM pesquisam pelo CODIGO (o gerador usa `chaves_de_busca`). Achados: CEST sem descricao e barrado ("Preencha a descricao", regra K01, 186/187); NCM sem descricao/vigencia salva normalmente (K02, BAIXA). Menus: Cadastros > Fabricante; Cadastros > Fiscal > CST/CEST/NCM.


## Modo VM (testes de tela sem ocupar o PC)
Uma VM Hyper-V (`criar_vm_teste.ps1`, `preparar_maquina_teste.ps1`) roda o LC, o MySQL e um agente PyAutoGUI:
- `agente_tela.py --servir C:\fila_tela` roda na sessão interativa da VM (tarefa agendada no logon, `vm_config_agente.ps1`). Lê jobs JSON de `pendente\`, executa só ações permitidas (clique, digitar, tecla, espera, zoom, screenshot, rolagem) e operações do LC (`abrir`, `fechar`, `foco`), e grava `feito\<id>\resultado.json` + PNGs. Coordenadas do job no quadro 1456x819 (escaladas para a tela real); `{senha}` vem de `LC_SENHA_TESTE` da VM; `fator_espera` encurta as esperas.
- Do host, por SSH com chave: `vm_job.sh <job.json> <id>` envia um job e baixa o resultado.
- `python -u vm_ciclo.py "<dump.sql>"` faz a rodada inteira na VM: limpa o banco (marco zero), aplica a migração, snapshots "antes", job com login + casos de tela (adaptados ao layout do LC da VM), vereditos do banco e restauração dos efeitos da tela (`veredito_snaps.py --restaurar`). Depois: ler os zooms em `vm_resultados/<id>` e `rodar_migracao.py --finalizar`.
- Cuidados: não chamar `bash` via `subprocess` no Windows (resolve para o WSL); se o LC pedir registro mensal, registrar antes de rodar as telas.

## Tipos de regra
- `R..` produto (`regras_produto.py`): R10-R12 preços zerados BLOQUEIA; R27 custo > venda CONFIRMA (diálogo "deseja prosseguir?").
- `Q..` qualidade (NCM genérico, barras, espaços, inativos); `C..`/`F..`/`T..` cliente, fornecedor e títulos (`regras_cadastros.py`); `K01` CEST sem descrição BLOQUEIA, `K02` NCM sem descrição BAIXA.
- Severidades: BLOQUEIA (a tela não salva), CONFIRMA (pede confirmação), MEDIA, BAIXA.

## Evolução: testador autônomo (em andamento)
Diagnóstico, arquitetura e plano: [`docs/evolucao/01-diagnostico-arquitetura-plano.md`](docs/evolucao/01-diagnostico-arquitetura-plano.md).
- `inspetor/` — agente Java (`-javaagent`, somente leitura, 127.0.0.1) que expõe a árvore Swing do LC; gere o jar com `bash inspetor/build.sh` (JDK 9+) e copie para `testes-migracao/inspetor/` na VM.
- Ações semânticas no agente: `inspecionar`, `esperar_elemento`, `clicar_elemento` (seletor por tipo/texto/janela; ambíguo ou ausente = erro).
- Modo aprendizado: `python aprender.py rodar planos/<plano>.json`, `identificar <arvore.json>`, `resumo`, `nomear`, `aprovar`. Base em `conhecimento/` (só estrutura, sem dados de clientes); evidências em `vm_resultados/` (fora do git).
- Host da VM: variável `LC_VM_HOST` (ex.: `mig@172.19.209.120`).
