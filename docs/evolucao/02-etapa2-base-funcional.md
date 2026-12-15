# Evolução — 02: base funcional e aprendizado de telas (etapa 2, em andamento)

Data: 2026-12-15. Ambiente: VM `LC-Teste` (disco ampliado para 40 GB), LC V4.0.0 build 3011/2026.

## 1. Base funcional de referência
Dump do servidor com registros que funcionam (MySQL 5.5.38, banco `lc_relatorio`, 259 tabelas, 551 MB) carregado no `lc_sistemas` da VM por `carregar_base.py`:
- **Só dados**, mantendo a estrutura da VM (LC mais novo): `TRUNCATE` + INSERTs do dump (que trazem a lista de colunas); colunas que só o dump tem são adicionadas (`entradadet.conferido`).
- **Tabelas de sistema preservadas** (`usuario`, `funcao`, `empresa`, `config`, `configpdv`, `pc`, `atualiza`): login de teste e empresa/licença da VM continuam; a licença do cliente de origem nunca é usada.
- 80 tabelas carregadas, 19 ignoradas (não existem na VM), 153 sem dados no dump mantidas. Importação: 1 min.
- Volume: 16.352 produtos, 328 clientes, 215 fornecedores, 28 categorias, 420.410 títulos a receber, 1,3 mi movimentos de estoque, 1,4 mi itens de venda.
- Snapshot restaurável na VM: `C:\Users\mig\base_funcional.sql` (fora do git; dados de clientes).
- A VM tinha 2 GB livres: disco ampliado de 24 para 40 GB (partição de recuperação removida e WinRE movido para o C:; 16 GB livres após a carga).

## 2. Novas capacidades
- Inspetor v2: altura de linha das tabelas.
- Ações semânticas: `clicar_aba` (aba pelo nome), `clicar_linha` (linha N da tabela), `digitar_em` (campo achado pelo **rótulo** ao lado/acima: `rotulo` ou `rotulo_contem`).
- Planos com `clicar`, `clicar_aba`, `clicar_linha`, `digitar`, `tecla` e parâmetros informados na hora (`{produto_id}`), para que nenhum dado vá para o plano versionado.
- **Estado da tela**: janela com título estrutural é sempre a mesma tela; aba selecionada e menu aberto são estados dela.
- **Ações dependentes de dados** (`depende_de_dados`): guardam variantes de resultado em vez de acusar divergência.
- **Validações** (`conhecimento/validacoes/`): regra do LC + conferências previsão × tela; previsão errada vira divergência.
- `aprender.py reconstruir`: a base é função das evidências + decisões humanas (`decisoes.jsonl`, reaplicadas).

## 3. O que foi aprendido (sessões reais na VM)
| Plano | Sessões | Resultado |
|---|---|---|
| `navegar_produto` | 3 | principal ⇄ Produto pelo botão lateral |
| `menu_cadastros` | 1 | menu Cadastros (estado "menu aberto" da principal) → Categoria/Subcategoria, Cliente, Produto, e Sair de cada um; Cadastros → Produto leva à mesma tela do botão lateral |
| `produto_abas` | 1 | 10 abas do Produto = 10 estados da mesma tela |
| `produto_pesquisar_salvar` | 13 | pesquisar por código interno, carregar, Salvar sem alterar: **3 variantes** — SUCESSO (8), VALIDACAO_BLOQUEADA "Código de barras (Gtin) inválido" (4), CONFIRMACAO_ADICIONAL "Valor do custo maior que preço de venda, deseja prosseguir?" (1, com botões Sim/Não: o plano esperava OK e o agente **parou com segurança**, registrando exceção) |

Base: 4 telas, 25 ações, 3 diálogos, 1 exceção, 1 validação (nada VALIDADO: aguarda aprovação).

## 4. Descoberta: a regra R06 (GTIN) não batia com o LC
O produto 24 da base funcional (dígito verificador correto) foi recusado na tela. Experimentos controlados (12 produtos) + leitura de `Util.ValidacaoGTIN` no `PI.jar` mostraram que o LC aceita GTIN vazio e, preenchido, exige: só dígitos, tamanho 8/12/13/14, dígito GS1 **e os 3 primeiros dígitos numa lista fixa de prefixos** (617, 680–693, 140–199, entre outros, ficam de fora).
- `gtin_lc.py` reproduz a validação; R06 passou a usá-la.
- Previsão × tela: **12/12**.
- Na base funcional: R06 antiga apontava 9 produtos; a nova aponta **109** — 100 produtos que o LC recusaria ao salvar e que o teste de migração não detectava.

## 5. Próximos passos
- Repetir `menu_cadastros` e `produto_abas` em mais sessões (reinício entre elas) para levar a EM_VALIDACAO/aprovação.
- Login semântico (combo + `JPasswordField` + Entrar) e tela de registro mensal como estado conhecido.
- Cliente, Fornecedor, Categoria: pesquisa/edição/Salvar com variantes; diálogos de confirmação (responder Sim/Não conforme o caso).
- Etapa 3: executor só com conhecimento VALIDADO, pré/pós-condições, juiz do banco e relatório.
