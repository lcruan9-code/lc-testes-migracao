# Pipeline de migração com testes de tela de baixo custo — Design

Data: 2026-12-09

## Objetivo
A cada dump `.sql` de migração enviado, executar por comando: backup, aplicação, suíte estática, roteiro mínimo de tela e registro da migração, gastando o mínimo de tokens (sem screenshots nos casos de sucesso).

## Decisões já tomadas
- Tela: sempre 1 caso por tabela presente no dump (abrir/salvar), mais 1 caso por assinatura de regra nova nunca confirmada em tela.
- Leitura da tela: tentar Java Access Bridge primeiro; se falhar, o banco como juiz (linha antes/depois no MySQL) e zoom 0.3 só do diálogo em caso de falha.
- Tabelas ausentes do dump não geram teste (ex.: sem `receber`, não testar receber).
- Nomes de produto repetidos (grade) são só atenção (regra R23 já ajustada).

## Componentes
1. `rodar_migracao.py <dump.sql>` (orquestrador)
   - Lê `rede.txt` (IP, DB, USER, KEY, PORT) e gera um `.cnf` temporário fora do projeto (nunca imprime a senha).
   - Detecta as tabelas do dump (`DROP/CREATE TABLE`), faz `mysqldump` dessas tabelas em `backups/AAAA-MM-DD_<dump>.sql`, aplica o dump com `mysql < dump`, confere contagens (linhas do dump x linhas no banco).
   - Roda `run_suite.py`, `run_cadastros.py`, `schema_check.py` e a checagem de estoque (hoje inline) como módulo `checa_estoque.py`.
   - Aborta com mensagem clara se: conexão falhar, o dump recriar `usuario`/`funcao` (aviso, não aplica sem flag `--permitir-usuario`), ou o esquema do dump faltar colunas conhecidas.
2. `roteiro_tela.py` + `roteiro_tela.json`
   - JSON por tela (Produto, Fornecedor, Cliente, Contas a Receber, Contas a Pagar): menu/atalho, coordenadas (campo de pesquisa, linha do grid, Salvar, Sair, OK, Sim/Não) e sequência de ações. Coordenadas no frame 1456x819.
   - Dado o conjunto de tabelas do dump e o `plano_ui.json`, gera a lista de casos: 1 por tabela com tela + representantes de assinaturas novas. Saída: um lote de ações (`computer_batch`) por caso.
   - Mapa tabela→tela: produto→Produto, fornecedor→Fornecedor, cliente→Cliente, receber→Contas a Receber, pagar→Contas a Pagar; tabelas de apoio (ncm, unidade, estoque…) são cobertas pela tela de Produto (aba Estoque para saldo).
3. `lc_janela.ps1` (preparação)
   - Minimiza Opera, Spotify, Discord e Notas; traz a janela `Migra*` do javaw para frente; falha com código claro se o LC não estiver aberto.
4. `lc_ler_dialogo.ps1` (camada de leitura)
   - Preferida: UI Automation/Java Access Bridge lendo o texto do diálogo frontal da janela `V4.0.0`. Saída: texto da mensagem (ex.: "Digite o preço de custo do produto").
   - Requer ativar o bridge (`jabswitch -enable`, cria `~\.accessibility.properties`) e reiniciar o LC. Isso só é feito com autorização expressa do usuário; se o teste de viabilidade falhar, o bridge é desativado e vale o plano B.
   - Plano B (`banco_juiz.py`): consulta o MySQL antes e depois do Salvar. Mudança em colunas que o primeiro Salvar reescreve (`valor_frete`, `ipi`, `id_unidadeembalagem`, `ref_anvisa_med` no produto; equivalentes nas demais telas, a mapear) = gravou. Sem mudança = falhou → zoom 0.3 só da região do diálogo.
5. `registro_migracao.py`
   - Gera `registros/AAAA-MM-DD_<dump>.md`: dump, tabelas, contagens, regras disparadas por gravidade, tabelas sem teste (e por quê), resultados de tela por caso (regra, mensagem lida, gravou sim/não), o que foi gravado no banco, backup usado.
   - O README passa a ser só manual de uso; o histórico fica em `registros/`.

## Fluxo de dados
dump.sql → rodar_migracao (backup, aplica, estática) → roteiro_tela (casos) → lc_janela → lote de ações por caso → lc_ler_dialogo (ou banco_juiz) → registro_migracao.

## Tratamento de erros
- LC fechado, janela errada ou diálogo inesperado: o lote para no primeiro erro; um único print pequeno (escala ≤ 0.35), sem repetir o roteiro inteiro.
- Cada gravação feita na tela entra no registro. O backup permite desfazer.
- Nada de credenciais em chat, logs ou registros.

## Testes
- Mantêm-se os 12 testes atuais.
- Novos: `roteiro_tela` (dump sem `receber` não gera passo de receber; um caso por tabela com tela), `registro_migracao` (campos obrigatórios), parser de tabelas do dump, aviso de `usuario`/`funcao`.
- Verificação final: rodar o pipeline com o dump 18 num banco já aplicado e conferir que o registro sai igual ao resultado manual (R10-12 em 100610, saldo 2,000 em 100006).

## Fora de escopo
- Cobrir salvar/alterar títulos em Contas a Receber/Pagar além de abrir (sem dados no banco atual).
- Criar produto novo com nome/barras repetido (continua pendente).
- Mudar o LC ou o banco fora das tabelas do dump.

## Riscos
- O Access Bridge pode não expor os diálogos do LC (plano B cobre).
- Coordenadas dependem de resolução/janela maximizada; o roteiro valida o título da janela antes de clicar.
