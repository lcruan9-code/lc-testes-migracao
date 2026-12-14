# Pipeline de migração com testes de tela de baixo custo — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A cada dump `.sql`, rodar por um comando: backup, aplicação, suíte estática, geração do roteiro mínimo de tela, leitura barata do resultado e registro da migração.

**Architecture:** Módulos Python pequenos e testáveis em `testes-migracao/` (parser de tabelas, conexão, aplicação, estoque, roteiro, juiz de banco, registro) orquestrados por `rodar_migracao.py`. A execução da tela continua feita pelo agente via `computer_batch`; o roteiro gera os lotes de ações e a leitura do diálogo é feita por PowerShell (UI Automation/Access Bridge) ou, no plano B, pelo banco.

**Tech Stack:** Python 3 + pytest (já em uso), `mysql.exe`/`mysqldump.exe` do MySQL 5.5, PowerShell 5.1.

## Global Constraints

- Pasta de trabalho: `C:\LC sistemas - Softhouse\testes-migracao`. Comandos Python rodam dentro dela (`python -m pytest -q`).
- A pasta NÃO é repositório git: não há passos de commit; o ponto de controle de cada tarefa é `python -m pytest -q` verde.
- Binários MySQL: `C:\Program Files\MySQL\MySQL Server 5.5\bin\mysql.exe` e `mysqldump.exe`.
- Conexão vem de `C:\LC sistemas - Softhouse\rede.txt` (linhas `IP:`, `DB:`, `USER:`, `KEY:`, `PORT:`). A senha nunca é impressa, logada nem escrita em registro; o `.cnf` temporário fica no diretório temporário do sistema, fora do projeto.
- Dumps recriam tabelas com `DROP TABLE IF EXISTS`; `usuario` e `funcao` no dump bloqueiam a aplicação sem `--permitir-usuario`.
- Tabela ausente do dump não gera teste (ex.: sem `receber`, não testar receber).
- Tela: 1 caso por tabela com tela presente no dump, mais 1 caso por assinatura de regra de tela do `plano_ui`; coordenadas no frame 1456x819.
- Screenshots só em falha, com escala ≤ 0.35 e zoom só do diálogo.
- Access Bridge só é ativado com autorização expressa do usuário; se falhar, desativa e usa o banco como juiz.
- Regra R23 (nome repetido de grade) é só atenção; já ajustada.
- Os 12 testes atuais (`test_regras.py`, `test_cadastros.py`) devem continuar verdes.

## Mapa de arquivos

| Arquivo | Responsabilidade |
|---|---|
| `dump_tabelas.py` (novo) | Tabelas e contagens de linhas do dump |
| `conexao.py` (novo) | Ler `rede.txt`, gerar `.cnf` temporário, montar comandos mysql |
| `migracao_db.py` (novo) | Checar dump, backup, aplicar, contar linhas no banco |
| `checa_estoque.py` (novo) | Integridade estoque/saldo/ajuste (hoje feita inline) |
| `roteiro_tela.json` (novo) | Coordenadas e sequências por tela |
| `roteiro_tela.py` (novo) | Gera os casos/lotes de ações a partir do dump e do plano |
| `lc_janela.ps1` (novo) | Minimizar apps que cobrem o LC e trazê-lo à frente |
| `lc_ler_dialogo.ps1` (novo) | Ler texto do diálogo `V4.0.0` por UI Automation |
| `banco_juiz.py` (novo) | Plano B: snapshot da linha antes/depois do Salvar |
| `registro_migracao.py` (novo) | Markdown do registro por migração |
| `rodar_migracao.py` (novo) | Orquestrador (`--finalizar` incorpora resultados de tela) |
| `test_*.py` (novos) | Um arquivo de teste por módulo |
| `README.md` (modificar) | Vira manual de uso; histórico vai para `registros/` |

---

### Task 1: Parser de tabelas e contagens do dump

**Files:**
- Create: `dump_tabelas.py`
- Test: `test_dump_tabelas.py`

**Interfaces:**
- Consumes: `dumpparse.load_dump(path) -> (cols_by_table, tables)` onde `tables` é `dict[str, list[dict]]`.
- Produces: `tabelas_do_dump(path) -> list[str]` (ordem de aparição, sem repetição) e `contagens_do_dump(path) -> dict[str, int]`.

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_dump_tabelas.py
from dump_tabelas import tabelas_do_dump, contagens_do_dump

DUMP = (
    "DROP TABLE IF EXISTS `produto`;\n"
    "CREATE TABLE `produto` (`id` int(11) NOT NULL, `nome` varchar(10)) ENGINE=InnoDB;\n"
    "INSERT INTO `produto` VALUES (1,'A'),(2,'B');\n"
    "DROP TABLE IF EXISTS `fornecedor`;\n"
    "CREATE TABLE `fornecedor` (`id` int(11) NOT NULL) ENGINE=InnoDB;\n"
    "INSERT INTO `fornecedor` VALUES (7);\n"
)


def test_tabelas_e_contagens(tmp_path):
    f = tmp_path / "d.sql"
    f.write_text(DUMP, encoding="utf-8")
    assert tabelas_do_dump(f) == ["produto", "fornecedor"]
    assert contagens_do_dump(f) == {"produto": 2, "fornecedor": 1}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_dump_tabelas.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'dump_tabelas'`

- [ ] **Step 3: Implementar**

```python
# dump_tabelas.py
"""Tabelas e contagens de linhas de um dump .sql de migracao."""
from __future__ import annotations

import re
from pathlib import Path

from dumpparse import load_dump

_DROP = re.compile(r"DROP TABLE IF EXISTS `([^`]+)`", re.I)


def tabelas_do_dump(path) -> list[str]:
    texto = Path(path).read_text(encoding="utf-8", errors="replace")
    vistas: list[str] = []
    for m in _DROP.finditer(texto):
        if m.group(1) not in vistas:
            vistas.append(m.group(1))
    return vistas


def contagens_do_dump(path) -> dict[str, int]:
    _, tabelas = load_dump(str(path))
    return {nome: len(linhas) for nome, linhas in tabelas.items()}
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_dump_tabelas.py`
Expected: `1 passed`

---

### Task 2: Conexão segura (`rede.txt` → `.cnf` temporário)

**Files:**
- Create: `conexao.py`
- Test: `test_conexao.py`

**Interfaces:**
- Consumes: arquivo `rede.txt`.
- Produces: `ler_rede(path) -> dict[str, str]` (chaves em maiúsculas: `IP`, `DB`, `USER`, `KEY`, `PORT`); `escrever_cnf(rede, destino: Path) -> Path` (arquivo `[client]`); constantes `MYSQL`, `MYSQLDUMP` (caminhos); `args_mysql(cnf: Path, db: str) -> list[str]`; `args_dump(cnf: Path, db: str, tabelas: list[str]) -> list[str]`.

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_conexao.py
from conexao import ler_rede, escrever_cnf, args_mysql, args_dump

REDE = "IP:127.0.0.1\nDB:lc_sistemas\nUSER:root\nKEY:segredo\nPORT:3306\nTERMINAL_TIPO:SRV\n"


def test_ler_rede(tmp_path):
    f = tmp_path / "rede.txt"
    f.write_text(REDE, encoding="utf-8")
    r = ler_rede(f)
    assert r["DB"] == "lc_sistemas" and r["PORT"] == "3306" and r["KEY"] == "segredo"


def test_cnf_tem_credenciais_e_args_nao(tmp_path):
    f = tmp_path / "rede.txt"
    f.write_text(REDE, encoding="utf-8")
    cnf = escrever_cnf(ler_rede(f), tmp_path / "x.cnf")
    txt = cnf.read_text(encoding="utf-8")
    assert "password=segredo" in txt and "port=3306" in txt and "user=root" in txt
    args = args_mysql(cnf, "lc_sistemas") + args_dump(cnf, "lc_sistemas", ["produto"])
    assert "segredo" not in " ".join(args)
    assert any(a.startswith("--defaults-extra-file=") for a in args)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_conexao.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'conexao'`

- [ ] **Step 3: Implementar**

```python
# conexao.py
"""Conexao com o MySQL do LC a partir do rede.txt, sem expor a senha."""
from __future__ import annotations

from pathlib import Path

BIN = Path(r"C:\Program Files\MySQL\MySQL Server 5.5\bin")
MYSQL = str(BIN / "mysql.exe")
MYSQLDUMP = str(BIN / "mysqldump.exe")
REDE_PADRAO = Path(r"C:\LC sistemas - Softhouse\rede.txt")


def ler_rede(path=REDE_PADRAO) -> dict[str, str]:
    cfg: dict[str, str] = {}
    for linha in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" in linha:
            k, v = linha.split(":", 1)
            cfg[k.strip().upper()] = v.strip()
    return cfg


def escrever_cnf(rede: dict[str, str], destino: Path) -> Path:
    destino = Path(destino)
    destino.write_text(
        "[client]\nhost={IP}\nport={PORT}\nuser={USER}\npassword={KEY}\n"
        "default-character-set=utf8\n".format(**rede),
        encoding="utf-8",
    )
    return destino


def args_mysql(cnf: Path, db: str) -> list[str]:
    return [MYSQL, f"--defaults-extra-file={cnf}", db]


def args_dump(cnf: Path, db: str, tabelas: list[str]) -> list[str]:
    return [MYSQLDUMP, f"--defaults-extra-file={cnf}", db, *tabelas]
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_conexao.py`
Expected: `2 passed`

---

### Task 3: Aplicação do dump (guarda, backup, aplicar, contar)

**Files:**
- Create: `migracao_db.py`
- Test: `test_migracao_db.py`

**Interfaces:**
- Consumes: `conexao.args_mysql`, `conexao.args_dump`.
- Produces:
  - `class DumpPerigoso(Exception)`.
  - `checar_dump(tabelas: list[str], permitir_usuario: bool = False) -> None` (levanta `DumpPerigoso` se `usuario`/`funcao` presentes sem permissão).
  - `executar(args: list[str], entrada: Path | None = None, saida: Path | None = None) -> str` (stdout; levanta `RuntimeError` em código ≠ 0 com o stderr truncado).
  - `backup(cnf, db, tabelas, destino: Path, exec=executar) -> Path`.
  - `aplicar(cnf, db, dump: Path, exec=executar) -> None`.
  - `contar(cnf, db, tabelas, exec=executar) -> dict[str, int]`.

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_migracao_db.py
from pathlib import Path

import pytest

from migracao_db import DumpPerigoso, aplicar, backup, checar_dump, contar


def test_usuario_bloqueia_sem_flag():
    with pytest.raises(DumpPerigoso):
        checar_dump(["produto", "usuario"])
    checar_dump(["produto", "usuario"], permitir_usuario=True)
    checar_dump(["produto", "fornecedor"])


def test_contar_parseia_saida():
    chamadas = []

    def falso(args, entrada=None, saida=None):
        chamadas.append(args)
        return "produto\t5777\nfornecedor\t39\n"

    r = contar(Path("x.cnf"), "db", ["produto", "fornecedor"], exec=falso)
    assert r == {"produto": 5777, "fornecedor": 39}
    assert "-N" in chamadas[0]


def test_backup_e_aplicar_passam_arquivos(tmp_path):
    vistos = []

    def falso(args, entrada=None, saida=None):
        vistos.append((entrada, saida))
        return ""

    d = tmp_path / "dump.sql"
    d.write_text("x", encoding="utf-8")
    b = backup(Path("x.cnf"), "db", ["produto"], tmp_path / "bk.sql", exec=falso)
    aplicar(Path("x.cnf"), "db", d, exec=falso)
    assert b == tmp_path / "bk.sql"
    assert vistos[0] == (None, tmp_path / "bk.sql")
    assert vistos[1] == (d, None)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_migracao_db.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'migracao_db'`

- [ ] **Step 3: Implementar**

```python
# migracao_db.py
"""Backup, aplicacao e conferencia de um dump no MySQL do LC."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from conexao import args_dump, args_mysql

USUARIO_TABELAS = {"usuario", "funcao"}
Executor = Callable[..., str]


class DumpPerigoso(Exception):
    """O dump recriaria tabelas de usuarios/permissoes."""


def checar_dump(tabelas: list[str], permitir_usuario: bool = False) -> None:
    achadas = sorted(USUARIO_TABELAS.intersection(tabelas))
    if achadas and not permitir_usuario:
        raise DumpPerigoso(
            f"O dump recria {', '.join(achadas)} (apaga usuarios/permissoes reais). "
            "Remova-as do dump ou use --permitir-usuario."
        )


def executar(args: list[str], entrada: Path | None = None, saida: Path | None = None) -> str:
    fin = open(entrada, "rb") if entrada else None
    fout = open(saida, "wb") if saida else subprocess.PIPE
    try:
        p = subprocess.run(args, stdin=fin, stdout=fout, stderr=subprocess.PIPE)
    finally:
        if fin:
            fin.close()
        if saida:
            fout.close()
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:500])
    return "" if saida else p.stdout.decode("utf-8", "replace")


def backup(cnf: Path, db: str, tabelas: list[str], destino: Path, exec: Executor = executar) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    exec(args_dump(cnf, db, tabelas), None, destino)
    return destino


def aplicar(cnf: Path, db: str, dump: Path, exec: Executor = executar) -> None:
    exec(args_mysql(cnf, db), dump, None)


def contar(cnf: Path, db: str, tabelas: list[str], exec: Executor = executar) -> dict[str, int]:
    sql = " UNION ALL ".join(f"SELECT '{t}', COUNT(*) FROM `{t}`" for t in tabelas)
    saida = exec(args_mysql(cnf, db) + ["-N", "-e", sql], None, None)
    r: dict[str, int] = {}
    for linha in saida.splitlines():
        nome, _, n = linha.partition("\t")
        if nome:
            r[nome] = int(n)
    return r
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_migracao_db.py`
Expected: `3 passed`

---

### Task 4: Checagem de estoque como módulo

**Files:**
- Create: `checa_estoque.py`
- Test: `test_checa_estoque.py`

**Interfaces:**
- Consumes: `tables` de `dumpparse.load_dump` (chaves `estoque`, `estoquesaldo`, `ajusteestoque`, `produto`; ausentes são ignoradas).
- Produces: `checar_estoque(t: dict) -> list[str]` — lista de problemas em texto (vazia = ok). Verifica: saldo ≠ soma dos movimentos (`operacao` `E` soma, outras subtraem), saldo negativo, órfãos (`id_produto` fora de `produto`), `diferenca` ≠ `estoque_desejado - estoque_antigo`.

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_checa_estoque.py
from checa_estoque import checar_estoque


def tabelas(saldo=2.0, id_mov=100, dif=2.0):
    return {
        "produto": [{"id": 100}],
        "estoque": [{"id_produto": id_mov, "quantidade": 2.0, "operacao": "E"}],
        "estoquesaldo": [{"id_produto": 100, "quantidade": saldo}],
        "ajusteestoque": [{"id_produto": 100, "estoque_desejado": 2.0, "estoque_antigo": 0.0, "diferenca": dif}],
    }


def test_ok():
    assert checar_estoque(tabelas()) == []


def test_saldo_diferente_da_soma():
    assert any("saldo" in p for p in checar_estoque(tabelas(saldo=5.0)))


def test_orfao():
    assert any("orfao" in p for p in checar_estoque(tabelas(id_mov=999)))


def test_diferenca_errada():
    assert any("diferenca" in p for p in checar_estoque(tabelas(dif=9.0)))


def test_sem_tabelas_de_estoque():
    assert checar_estoque({"produto": [{"id": 1}]}) == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_checa_estoque.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'checa_estoque'`

- [ ] **Step 3: Implementar**

```python
# checa_estoque.py
"""Integridade estoque x estoquesaldo x ajusteestoque de um dump."""
from __future__ import annotations

from collections import defaultdict

EPS = 1e-6


def checar_estoque(t: dict) -> list[str]:
    problemas: list[str] = []
    ids = {p["id"] for p in t.get("produto", [])}
    mov, saldos, ajustes = t.get("estoque", []), t.get("estoquesaldo", []), t.get("ajusteestoque", [])
    for nome, linhas in (("estoque", mov), ("estoquesaldo", saldos), ("ajusteestoque", ajustes)):
        n = sum(1 for r in linhas if r["id_produto"] not in ids)
        if n:
            problemas.append(f"{n} orfao(s) em {nome} (id_produto inexistente)")
    soma: dict = defaultdict(float)
    for e in mov:
        soma[e["id_produto"]] += e["quantidade"] if e["operacao"] == "E" else -e["quantidade"]
    ruins = [s for s in saldos if abs(soma[s["id_produto"]] - s["quantidade"]) > EPS]
    if ruins:
        problemas.append(f"{len(ruins)} saldo(s) diferente(s) da soma dos movimentos (ex.: produto {ruins[0]['id_produto']})")
    neg = sum(1 for s in saldos if s["quantidade"] < 0)
    if neg:
        problemas.append(f"{neg} saldo(s) negativo(s)")
    dif = sum(1 for a in ajustes if abs(a["estoque_desejado"] - a["estoque_antigo"] - a["diferenca"]) > EPS)
    if dif:
        problemas.append(f"{dif} ajuste(s) com diferenca inconsistente")
    return problemas
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_checa_estoque.py`
Expected: `5 passed`

---

### Task 5: Roteiro de tela (JSON + gerador de casos)

**Files:**
- Create: `roteiro_tela.json`, `roteiro_tela.py`
- Test: `test_roteiro_tela.py`

**Interfaces:**
- Consumes: lista de tabelas do dump; `plano_ui` (lista de `{"regras_esperadas": [...], "produto_representante": int, "qtd_produtos": int}`, como gerado por `run_suite.plano_ui`); `tables` (para o menor `id` por tabela).
- Produces:
  - `carregar_roteiro(path=ROTEIRO) -> dict`.
  - `TELA_DA_TABELA: dict[str, str]` = `{"produto": "produto", "fornecedor": "fornecedor", "cliente": "cliente", "receber": "receber", "pagar": "pagar"}`.
  - `gerar_casos(tabelas: list[str], plano: list[dict], representantes: dict[str, int], roteiro: dict) -> list[dict]`; cada caso: `{"tela": str, "caso": str, "id": int | None, "acoes": list[dict]}` com `{id}` já substituído, aceitável por `computer_batch` (campos `action`, `coordinate`, `text`, `duration`, `action_summary`).
  - `representantes(t: dict) -> dict[str, int]` (menor `id` por tabela com tela).

`roteiro_tela.json` guarda para cada tela uma lista `sequencia` (e `fechar`) com placeholder `{id}`. As coordenadas vêm dos testes manuais desta sessão (frame 1456x819). Telas somente de abertura (`receber`, `pagar`) têm `"salva": false`.

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_roteiro_tela.py
from roteiro_tela import carregar_roteiro, gerar_casos, representantes

ROT = carregar_roteiro()


def test_sem_receber_no_dump_nao_gera_receber():
    casos = gerar_casos(["produto", "fornecedor", "ncm"], [], {"produto": 100000, "fornecedor": 1}, ROT)
    assert {c["tela"] for c in casos} == {"produto", "fornecedor"}


def test_um_caso_base_por_tabela_com_tela():
    casos = gerar_casos(["produto", "fornecedor", "receber"], [], {"produto": 100000, "fornecedor": 1, "receber": 1}, ROT)
    assert [c["caso"] for c in casos].count("base") == 3


def test_assinaturas_do_plano_viram_casos_de_produto():
    plano = [
        {"regras_esperadas": ["R10", "R11", "R12"], "produto_representante": 100610, "qtd_produtos": 1},
        {"regras_esperadas": ["R23"], "produto_representante": 100000, "qtd_produtos": 9},
    ]
    casos = gerar_casos(["produto"], plano, {"produto": 100000}, ROT)
    nomes = [c["caso"] for c in casos]
    assert "base" in nomes and "assinatura:R10+R11+R12" in nomes
    # o representante igual ao caso base nao duplica
    assert "assinatura:R23" not in nomes


def test_id_substituido_nas_acoes():
    casos = gerar_casos(["produto"], [], {"produto": 100015}, ROT)
    textos = [a.get("text") for a in casos[0]["acoes"]]
    assert "100015" in textos and not any("{id}" in str(t) for t in textos)


def test_representantes():
    t = {"produto": [{"id": 5}, {"id": 3}], "ncm": [{"id": 1}]}
    assert representantes(t) == {"produto": 3}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_roteiro_tela.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'roteiro_tela'`

- [ ] **Step 3: Criar `roteiro_tela.json`**

```json
{
  "produto": {
    "salva": true,
    "sequencia": [
      {"action": "left_click", "coordinate": [64, 192], "action_summary": "Abre Produto"},
      {"action": "wait", "duration": 3},
      {"action": "left_click", "coordinate": [400, 326], "action_summary": "Aba Pesquisar"},
      {"action": "triple_click", "coordinate": [710, 596], "action_summary": "Campo de pesquisa"},
      {"action": "type", "text": "{id}"},
      {"action": "key", "text": "Return"},
      {"action": "wait", "duration": 3},
      {"action": "left_click", "coordinate": [800, 369], "action_summary": "Carrega o produto"},
      {"action": "wait", "duration": 2},
      {"action": "left_click", "coordinate": [1040, 629], "action_summary": "Salvar sem alterar"},
      {"action": "wait", "duration": 2}
    ],
    "fechar": [
      {"action": "left_click", "coordinate": [926, 484], "action_summary": "OK do dialogo"},
      {"action": "left_click", "coordinate": [944, 629], "action_summary": "Sair de Produto"}
    ]
  },
  "fornecedor": {
    "salva": true,
    "sequencia": [
      {"action": "left_click", "coordinate": [265, 11], "action_summary": "Menu Cadastros"},
      {"action": "wait", "duration": 1},
      {"action": "left_click", "coordinate": [300, 412], "action_summary": "Abre Fornecedor"},
      {"action": "wait", "duration": 3},
      {"action": "left_click", "coordinate": [730, 574], "action_summary": "Campo de pesquisa"},
      {"action": "type", "text": "{id}"},
      {"action": "key", "text": "Return"},
      {"action": "wait", "duration": 2},
      {"action": "double_click", "coordinate": [560, 376], "action_summary": "Carrega o fornecedor"},
      {"action": "wait", "duration": 2},
      {"action": "left_click", "coordinate": [1040, 618], "action_summary": "Salvar sem alterar"},
      {"action": "wait", "duration": 2}
    ],
    "fechar": [
      {"action": "left_click", "coordinate": [926, 484], "action_summary": "OK do dialogo"},
      {"action": "left_click", "coordinate": [945, 618], "action_summary": "Sair de Fornecedor"}
    ]
  },
  "cliente": {
    "salva": true,
    "sequencia": [
      {"action": "left_click", "coordinate": [62, 155], "action_summary": "Abre Cliente"},
      {"action": "wait", "duration": 3},
      {"action": "left_click", "coordinate": [714, 589], "action_summary": "Campo de pesquisa"},
      {"action": "type", "text": "{id}"},
      {"action": "key", "text": "Return"},
      {"action": "wait", "duration": 3},
      {"action": "double_click", "coordinate": [640, 389], "action_summary": "Carrega o cliente"},
      {"action": "wait", "duration": 2},
      {"action": "left_click", "coordinate": [1047, 632], "action_summary": "Salvar sem alterar"},
      {"action": "wait", "duration": 2}
    ],
    "fechar": [
      {"action": "left_click", "coordinate": [924, 484], "action_summary": "OK do dialogo"},
      {"action": "left_click", "coordinate": [945, 632], "action_summary": "Sair de Cliente"}
    ]
  },
  "receber": {
    "salva": false,
    "sequencia": [
      {"action": "left_click", "coordinate": [83, 301], "action_summary": "Abre Contas a Receber"},
      {"action": "wait", "duration": 4}
    ],
    "fechar": [
      {"action": "left_click", "coordinate": [1398, 758], "action_summary": "Sair de Contas a Receber"},
      {"action": "left_click", "coordinate": [932, 484], "action_summary": "Confirma sair"}
    ]
  },
  "pagar": {
    "salva": false,
    "sequencia": [
      {"action": "left_click", "coordinate": [83, 338], "action_summary": "Abre Contas a Pagar"},
      {"action": "wait", "duration": 4}
    ],
    "fechar": [
      {"action": "left_click", "coordinate": [1398, 758], "action_summary": "Sair de Contas a Pagar"},
      {"action": "left_click", "coordinate": [932, 484], "action_summary": "Confirma sair"}
    ]
  }
}
```

- [ ] **Step 4: Implementar `roteiro_tela.py`**

```python
# roteiro_tela.py
"""Gera os casos de tela (lotes de acoes) a partir do dump e do plano_ui."""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROTEIRO = Path(__file__).resolve().parent / "roteiro_tela.json"
TELA_DA_TABELA = {"produto": "produto", "fornecedor": "fornecedor", "cliente": "cliente",
                  "receber": "receber", "pagar": "pagar"}


def carregar_roteiro(path: Path = ROTEIRO) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def representantes(t: dict) -> dict[str, int]:
    return {tab: min(r["id"] for r in t[tab]) for tab in TELA_DA_TABELA if t.get(tab)}


def _acoes(tela_cfg: dict, ident) -> list[dict]:
    acoes = copy.deepcopy(tela_cfg["sequencia"])
    for a in acoes:
        if "text" in a:
            a["text"] = a["text"].replace("{id}", str(ident))
    return acoes


def gerar_casos(tabelas: list[str], plano: list[dict], representantes: dict[str, int], roteiro: dict) -> list[dict]:
    casos: list[dict] = []
    for tabela in tabelas:
        tela = TELA_DA_TABELA.get(tabela)
        if tela is None or tela not in roteiro:
            continue
        ident = representantes.get(tabela)
        casos.append({"tela": tela, "caso": "base", "id": ident, "acoes": _acoes(roteiro[tela], ident)})
        if tela != "produto":
            continue
        for item in plano:
            alvo = item["produto_representante"]
            if alvo == ident:
                continue
            nome = "assinatura:" + "+".join(item["regras_esperadas"])
            casos.append({"tela": tela, "caso": nome, "id": alvo, "acoes": _acoes(roteiro[tela], alvo)})
    return casos
```

- [ ] **Step 5: Rodar e ver passar**

Run: `python -m pytest -q test_roteiro_tela.py`
Expected: `5 passed`

---

### Task 6: Scripts PowerShell de janela e leitura de diálogo

**Files:**
- Create: `lc_janela.ps1`, `lc_ler_dialogo.ps1`
- Test: `test_ps_scripts.py` (códigos de saída com o LC fechado / sem diálogo)

**Interfaces:**
- Produces: `lc_janela.ps1` (exit 0 = LC trazido à frente; exit 2 = LC não está aberto). `lc_ler_dialogo.ps1` (stdout = texto do diálogo `V4.0.0`, uma linha por texto; exit 0 com texto; exit 3 se nenhum diálogo ou nenhum texto legível).

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_ps_scripts.py
import subprocess
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent


def ps(script: str):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / script)],
        capture_output=True, text=True,
    )


def lc_aberto() -> bool:
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "(Get-Process javaw -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowTitle -like 'Migra*'}).Count"],
                       capture_output=True, text=True)
    return r.stdout.strip() not in ("", "0")


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell/Windows")
def test_janela_sem_lc_sai_com_2():
    if lc_aberto():
        pytest.skip("LC aberto: teste cobre apenas o caso fechado")
    assert ps("lc_janela.ps1").returncode == 2


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell/Windows")
def test_ler_dialogo_sem_dialogo_sai_com_3():
    assert ps("lc_ler_dialogo.ps1").returncode == 3
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_ps_scripts.py`
Expected: FAIL (scripts inexistentes; `returncode` ≠ esperado)

- [ ] **Step 3: Criar `lc_janela.ps1`**

```powershell
# lc_janela.ps1 - minimiza apps que cobrem o LC e traz o LC para frente.
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int c); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
$lc = Get-Process javaw -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like 'Migra*' } | Select-Object -First 1
if (-not $lc) { Write-Error 'LC nao esta aberto'; exit 2 }
Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.ProcessName -match 'opera|StickyNotes|Spotify|Discord' } |
    ForEach-Object { [W.U]::ShowWindow($_.MainWindowHandle, 6) | Out-Null }
[W.U]::ShowWindow($lc.MainWindowHandle, 9) | Out-Null
[W.U]::SetForegroundWindow($lc.MainWindowHandle) | Out-Null
exit 0
```

- [ ] **Step 4: Criar `lc_ler_dialogo.ps1`**

```powershell
# lc_ler_dialogo.ps1 - le o texto do dialogo "V4.0.0" do LC por UI Automation (Java Access Bridge).
# exit 0 = texto em stdout; exit 3 = nenhum dialogo/texto legivel.
Add-Type -AssemblyName UIAutomationClient
$ids = @(Get-Process javaw -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$raiz = [System.Windows.Automation.AutomationElement]::RootElement
$todos = $raiz.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
$linhas = @()
foreach ($w in $todos) {
    if ($ids -notcontains $w.Current.ProcessId) { continue }
    if ($w.Current.Name -notlike 'V4.0.0*') { continue }
    $desc = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($d in $desc) {
        $n = $d.Current.Name
        if ($n -and $n.Trim().Length -gt 0 -and $n -notin @('OK', 'Sim (Enter)', 'Não (Esc)', 'V4.0.0')) { $linhas += $n.Trim() }
    }
}
if ($linhas.Count -eq 0) { exit 3 }
$linhas | Select-Object -Unique
exit 0
```

- [ ] **Step 5: Rodar e ver passar**

Run: `python -m pytest -q test_ps_scripts.py`
Expected: `2 passed` (ou 1 passed + 1 skipped se o LC estiver aberto)

---

### Task 7: Viabilidade do Access Bridge (com autorização do usuário)

**Files:**
- Create: `config_leitor.json`
- (sem teste automatizado: decisão experimental com portão humano)

**Interfaces:**
- Produces: `config_leitor.json` com `{"leitor": "uia" | "banco"}`, consultado pelo agente na Task 11 para escolher entre `lc_ler_dialogo.ps1` e `banco_juiz.py`.

- [ ] **Step 1: Pedir autorização ao usuário**

Perguntar: "Posso ativar o Java Access Bridge (`jabswitch -enable`, cria `%USERPROFILE%\.accessibility.properties`) e reabrir o LC para testar a leitura de diálogos?" Só continue com "sim" explícito. Se "não", pule direto para o Step 6 gravando `banco`.

- [ ] **Step 2: Localizar e ativar o jabswitch**

Run (PowerShell):
```powershell
$j = (Get-Process javaw | Where-Object {$_.MainWindowTitle -like 'Migra*'} | Select-Object -First 1).Path
$jab = Join-Path (Split-Path $j) 'jabswitch.exe'; Test-Path $jab; & $jab -enable
Test-Path "$env:USERPROFILE\.accessibility.properties"
```
Expected: `True`, saída do jabswitch e `True`. Se `jabswitch.exe` não existir, anote "sem jabswitch" e vá ao Step 6 com `banco`.

- [ ] **Step 3: Reabrir o LC**

Pedir ao usuário para fechar e reabrir o LC (ou usar o atalho `LC ERP.lnk` da pasta do sistema, com autorização), para o processo carregar o bridge.

- [ ] **Step 4: Gerar um diálogo conhecido**

No LC: Cadastros → Fornecedor, clicar em Salvar com o formulário vazio. O diálogo esperado é "Digite o nome do fornecedor".

- [ ] **Step 5: Ler com o script**

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File lc_ler_dialogo.ps1`
Expected (sucesso): exit 0 e uma linha contendo `Digite o nome do fornecedor`. Falha: exit 3 ou texto vazio.

- [ ] **Step 6: Registrar a decisão**

Sucesso → `config_leitor.json` = `{"leitor": "uia"}`. Falha → desativar de volta (`& $jab -disable`; apagar `.accessibility.properties` se foi criado por este passo) e gravar:

```json
{"leitor": "banco"}
```

---

### Task 8: Plano B — banco como juiz

**Files:**
- Create: `banco_juiz.py`
- Test: `test_banco_juiz.py`

**Interfaces:**
- Consumes: `conexao.args_mysql`, `migracao_db.executar`.
- Produces:
  - `TABELA_DA_TELA = {"produto": "produto", "fornecedor": "fornecedor", "cliente": "cliente"}`.
  - `snapshot(cnf, db, tabela, ident, exec=executar) -> dict[str, str]` (colunas→valor via `mysql -B`; a primeira linha da saída é o cabeçalho).
  - `veredito(antes: dict, depois: dict) -> str`: `"gravou"` se algum campo mudou; `"indeterminado"` se idêntico (já salvo antes, ou falhou — exige zoom 0.3 do diálogo).

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_banco_juiz.py
from pathlib import Path

from banco_juiz import snapshot, veredito


def test_veredito():
    assert veredito({"a": "1"}, {"a": "2"}) == "gravou"
    assert veredito({"a": "1"}, {"a": "1"}) == "indeterminado"


def test_snapshot_parseia_saida_tabular():
    def falso(args, entrada=None, saida=None):
        assert any("WHERE id = 7" in a for a in args)
        return "id\tnome\tvalor_frete\n7\tTESTE\tNULL\n"

    s = snapshot(Path("x.cnf"), "db", "produto", 7, exec=falso)
    assert s == {"id": "7", "nome": "TESTE", "valor_frete": "NULL"}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_banco_juiz.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'banco_juiz'`

- [ ] **Step 3: Implementar**

```python
# banco_juiz.py
"""Plano B de leitura: compara a linha no MySQL antes e depois do Salvar."""
from __future__ import annotations

from pathlib import Path

from conexao import args_mysql
from migracao_db import executar

TABELA_DA_TELA = {"produto": "produto", "fornecedor": "fornecedor", "cliente": "cliente"}


def snapshot(cnf: Path, db: str, tabela: str, ident: int, exec=executar) -> dict[str, str]:
    sql = f"SELECT * FROM `{tabela}` WHERE id = {int(ident)}"
    saida = exec(args_mysql(cnf, db) + ["-B", "-e", sql], None, None)
    linhas = saida.splitlines()
    if len(linhas) < 2:
        return {}
    return dict(zip(linhas[0].split("\t"), linhas[1].split("\t")))


def veredito(antes: dict[str, str], depois: dict[str, str]) -> str:
    return "gravou" if antes != depois else "indeterminado"
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_banco_juiz.py`
Expected: `2 passed`

---

### Task 9: Registro da migração (Markdown)

**Files:**
- Create: `registro_migracao.py`
- Test: `test_registro_migracao.py`

**Interfaces:**
- Produces: `gerar_registro(info: dict) -> str` e `salvar_registro(info: dict, pasta: Path) -> Path` (arquivo `AAAA-MM-DD_<nome-do-dump-sem-extensao>.md`).
- `info` (chaves obrigatórias): `dump` (str), `data` (str ISO), `tabelas` (list[str]), `contagens_dump` (dict), `contagens_banco` (dict), `backup` (str), `achados` (list de `(gravidade, regra, qtd, msg)`), `estoque` (list[str]), `sem_teste` (list de `(tabela, motivo)`), `resultados_tela` (list de `{"tela","caso","id","mensagem","gravou"}`), `gravacoes` (list[str]).

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_registro_migracao.py
from registro_migracao import gerar_registro, salvar_registro

INFO = {
    "dump": "TabelasParaImportacao (18).sql", "data": "2026-12-09", "tabelas": ["produto", "fornecedor"],
    "contagens_dump": {"produto": 5777, "fornecedor": 39}, "contagens_banco": {"produto": 5777, "fornecedor": 39},
    "backup": "backups/2026-12-09_dump18.sql",
    "achados": [("BLOQUEIA", "R10", 1, "Digite o preco de compra")],
    "estoque": [], "sem_teste": [("receber", "tabela ausente do dump")],
    "resultados_tela": [{"tela": "produto", "caso": "base", "id": 100000,
                         "mensagem": "Produto alterado com sucesso", "gravou": "gravou"}],
    "gravacoes": ["produto 100000 (sem alterar dados)"],
}


def test_registro_tem_secoes_e_dados():
    md = gerar_registro(INFO)
    for trecho in ["# Registro de migracao", "TabelasParaImportacao (18).sql", "5777", "R10",
                   "receber", "tabela ausente do dump", "Produto alterado com sucesso", "produto 100000"]:
        assert trecho in md
    assert "KEY" not in md and "senha" not in md.lower()


def test_salvar_nome_do_arquivo(tmp_path):
    p = salvar_registro(INFO, tmp_path)
    assert p.name == "2026-12-09_TabelasParaImportacao (18).md" and p.read_text(encoding="utf-8").startswith("# Registro")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_registro_migracao.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'registro_migracao'`

- [ ] **Step 3: Implementar**

```python
# registro_migracao.py
"""Gera o registro em Markdown de uma migracao (um arquivo por dump)."""
from __future__ import annotations

from pathlib import Path


def _tabela(cab: list[str], linhas: list[list]) -> str:
    out = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    out += ["| " + " | ".join(str(c) for c in l) + " |" for l in linhas]
    return "\n".join(out)


def gerar_registro(info: dict) -> str:
    p = [f"# Registro de migracao - {info['dump']}", "",
         f"- Data: {info['data']}", f"- Backup previo: {info['backup']}", "",
         "## Tabelas e contagens", "",
         _tabela(["Tabela", "No dump", "No banco"],
                 [[t, info["contagens_dump"].get(t, "-"), info["contagens_banco"].get(t, "-")] for t in info["tabelas"]]),
         "", "## Regras disparadas (analise por comando)", ""]
    p.append(_tabela(["Gravidade", "Regra", "Qtd", "O que a tela/usuario ve"], [list(a) for a in info["achados"]])
             if info["achados"] else "Nenhuma regra disparada.")
    p += ["", "## Estoque", ""]
    p.append("\n".join(f"- {x}" for x in info["estoque"]) if info["estoque"] else "Integro (saldo = soma dos movimentos, sem orfaos).")
    p += ["", "## Tabelas sem teste de tela", ""]
    p.append("\n".join(f"- {t}: {m}" for t, m in info["sem_teste"]) if info["sem_teste"] else "Todas as tabelas com tela foram testadas.")
    p += ["", "## Resultados de tela", ""]
    p.append(_tabela(["Tela", "Caso", "Id", "Mensagem lida", "Gravou"],
                     [[r["tela"], r["caso"], r["id"], r["mensagem"], r["gravou"]] for r in info["resultados_tela"]])
             if info["resultados_tela"] else "Nenhum teste de tela executado.")
    p += ["", "## Gravacoes feitas no banco pelos testes", ""]
    p.append("\n".join(f"- {g}" for g in info["gravacoes"]) if info["gravacoes"] else "Nenhuma.")
    return "\n".join(p) + "\n"


def salvar_registro(info: dict, pasta: Path) -> Path:
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{info['data']}_{Path(info['dump']).stem}.md"
    destino = pasta / nome
    destino.write_text(gerar_registro(info), encoding="utf-8")
    return destino
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_registro_migracao.py`
Expected: `2 passed`

---

### Task 10: Orquestrador `rodar_migracao.py`

**Files:**
- Create: `rodar_migracao.py`
- Test: `test_rodar_migracao.py`

**Interfaces:**
- Consumes: todas as tarefas anteriores; `run_suite.avaliar(t, cfg) -> list[tuple]`, `run_suite.plano_ui(achados) -> list[dict]`, `run_suite.ORDEM`, `run_cadastros.avaliar(t, cfg)`, `config.json`.
- Produces: `agregar_achados(achados) -> list[tuple]`, `montar_info_estatica(dump, tabelas, c_dump, c_banco, backup, achados, estoque) -> dict`, `preparar(dump: Path, saida: Path, aplicar=True, permitir_usuario=False) -> dict` (executa tudo menos a tela e grava `info.json` e `casos.json`), `finalizar(saida: Path, resultados: list[dict], gravacoes: list[str], pasta_registros: Path | None = None) -> Path`. CLI: `python -I rodar_migracao.py <dump.sql> [--sem-aplicar] [--permitir-usuario]` e `python -I rodar_migracao.py --finalizar <saida_dir> <resultados.json> [gravacao ...]`.
- Os achados de `run_suite.avaliar` têm a forma `(gravidade, regra, id, nome, msg, detalhe)`; o orquestrador agrega por `(gravidade, regra, msg)` com contagem.

- [ ] **Step 1: Escrever o teste que falha**

```python
# test_rodar_migracao.py
import json

from rodar_migracao import agregar_achados, finalizar, montar_info_estatica

ACHADOS = [("BLOQUEIA", "R10", 1, "A", "Digite o preco de compra", "x"),
           ("BLOQUEIA", "R10", 2, "B", "Digite o preco de compra", "x"),
           ("BAIXA", "Q15", 3, "C", "Espacos sobrando no nome", "x")]


def test_agregar_conta_por_regra():
    r = agregar_achados(ACHADOS)
    assert ("BLOQUEIA", "R10", 2, "Digite o preco de compra") in r
    assert ("BAIXA", "Q15", 1, "Espacos sobrando no nome") in r


def test_sem_teste_lista_tabelas_com_tela_ausentes():
    info = montar_info_estatica("d.sql", ["produto", "ncm"], {"produto": 2}, {"produto": 2}, "bk.sql", ACHADOS, [])
    motivos = dict(info["sem_teste"])
    assert "receber" in motivos and "fornecedor" in motivos and "produto" not in motivos


def test_finalizar_gera_registro(tmp_path):
    info = montar_info_estatica("d.sql", ["produto"], {"produto": 2}, {"produto": 2}, "bk.sql", ACHADOS, [])
    (tmp_path / "info.json").write_text(json.dumps(info), encoding="utf-8")
    res = [{"tela": "produto", "caso": "base", "id": 1, "mensagem": "ok", "gravou": "gravou"}]
    destino = finalizar(tmp_path, res, ["produto 1 (sem alterar dados)"], pasta_registros=tmp_path / "registros")
    texto = destino.read_text(encoding="utf-8")
    assert "produto 1 (sem alterar dados)" in texto and "R10" in texto
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `python -m pytest -q test_rodar_migracao.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'rodar_migracao'`

- [ ] **Step 3: Implementar**

```python
# rodar_migracao.py
"""Orquestrador: backup, aplica o dump, analise estatica, gera casos de tela e o registro.

Uso:
  python -I rodar_migracao.py <dump.sql> [--sem-aplicar] [--permitir-usuario]
  python -I rodar_migracao.py --finalizar <saida_dir> <resultados.json> [gravacoes ...]
"""
from __future__ import annotations

import collections
import datetime
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import conexao  # noqa: E402
import migracao_db  # noqa: E402
import roteiro_tela  # noqa: E402
import run_cadastros  # noqa: E402
import run_suite  # noqa: E402
from checa_estoque import checar_estoque  # noqa: E402
from dump_tabelas import contagens_do_dump, tabelas_do_dump  # noqa: E402
from dumpparse import load_dump  # noqa: E402
from registro_migracao import salvar_registro  # noqa: E402


def agregar_achados(achados: list[tuple]) -> list[tuple]:
    cont = collections.Counter((a[0], a[1], a[4]) for a in achados)
    ordem = {g: i for i, g in enumerate(run_suite.ORDEM)}
    return sorted(((g, r, n, m) for (g, r, m), n in cont.items()), key=lambda x: (ordem.get(x[0], 9), x[1]))


def montar_info_estatica(dump, tabelas, c_dump, c_banco, backup, achados, estoque) -> dict:
    sem = [(t, "tabela ausente do dump") for t in roteiro_tela.TELA_DA_TABELA if t not in tabelas]
    return {"dump": str(dump), "data": datetime.date.today().isoformat(), "tabelas": list(tabelas),
            "contagens_dump": c_dump, "contagens_banco": c_banco, "backup": str(backup),
            "achados": agregar_achados(achados), "estoque": list(estoque), "sem_teste": sem,
            "resultados_tela": [], "gravacoes": []}


def preparar(dump: Path, saida: Path, aplicar: bool = True, permitir_usuario: bool = False) -> dict:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    tabelas = tabelas_do_dump(dump)
    migracao_db.checar_dump(tabelas, permitir_usuario)
    c_dump = contagens_do_dump(dump)
    backup, c_banco = "(nao aplicado)", {}
    if aplicar:
        rede = conexao.ler_rede()
        with tempfile.TemporaryDirectory() as tmp:
            cnf = conexao.escrever_cnf(rede, Path(tmp) / "my.cnf")
            destino = HERE / "backups" / f"{datetime.date.today()}_{dump.stem}.sql"
            backup = migracao_db.backup(cnf, rede["DB"], tabelas, destino)
            migracao_db.aplicar(cnf, rede["DB"], dump)
            c_banco = migracao_db.contar(cnf, rede["DB"], tabelas)
    _, t = load_dump(str(dump))
    produtos = run_suite.avaliar(t, cfg)
    achados = produtos + run_cadastros.avaliar(t, cfg)
    plano = run_suite.plano_ui(produtos)
    casos = roteiro_tela.gerar_casos(tabelas, plano, roteiro_tela.representantes(t), roteiro_tela.carregar_roteiro())
    saida.mkdir(parents=True, exist_ok=True)
    info = montar_info_estatica(dump, tabelas, c_dump, c_banco, backup, achados, checar_estoque(t))
    (saida / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    (saida / "casos.json").write_text(json.dumps(casos, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def finalizar(saida: Path, resultados: list[dict], gravacoes: list[str], pasta_registros: Path | None = None) -> Path:
    info = json.loads((saida / "info.json").read_text(encoding="utf-8"))
    info["achados"] = [tuple(a) for a in info["achados"]]
    info["sem_teste"] = [tuple(s) for s in info["sem_teste"]]
    info["resultados_tela"], info["gravacoes"] = resultados, gravacoes
    return salvar_registro(info, pasta_registros or HERE / "registros")


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[1] == "--finalizar":
        res = json.loads(Path(argv[3]).read_text(encoding="utf-8"))
        print(finalizar(Path(argv[2]), res, argv[4:]))
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    dump = Path(argv[1])
    saida = HERE / f"saida_{dump.stem.replace(' ', '_')}"
    try:
        info = preparar(dump, saida, "--sem-aplicar" not in argv, "--permitir-usuario" in argv)
    except migracao_db.DumpPerigoso as e:
        print(f"ABORTADO: {e}")
        return 3
    bloqueia = sum(n for g, _, n, _ in info["achados"] if g == "BLOQUEIA")
    print(f"Tabelas: {len(info['tabelas'])} | achados BLOQUEIA: {bloqueia} | casos de tela em {saida / 'casos.json'}")
    return 1 if bloqueia else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] **Step 4: Rodar e ver passar**

Run: `python -m pytest -q test_rodar_migracao.py`
Expected: `3 passed`

- [ ] **Step 5: Rodar a suíte completa**

Run: `python -m pytest -q`
Expected: todos passam (12 antigos + novos), sem falhas.

---

### Task 11: Verificação ponta a ponta com o dump 18 e documentação

**Files:**
- Modify: `README.md` (substituir o diário por manual de uso; mover o conteúdo atual para `registros/historico-ate-2026-12-09.md`)
- Create: `registros/2026-12-09_TabelasParaImportacao (18).md` (gerado)

**Interfaces:**
- Consumes: `rodar_migracao.py`, banco `lc_sistemas` com o dump 18 já aplicado.

- [ ] **Step 1: Rodar o pipeline sem reaplicar**

Run: `python -I rodar_migracao.py "C:\Users\<usuario>\Downloads\1796675558415-TabelasParaImportacao (18)\TabelasParaImportacao (18).sql" --sem-aplicar`
Expected: linha `Tabelas: 13 | achados BLOQUEIA: N | casos de tela em ...casos.json` e exit 1, com BLOQUEIA = R10 (1) + R11 (1) + R12 (1) + R25 (2) = 5. Se N for outro, investigue antes de seguir (R23 já é BAIXA e não conta).

- [ ] **Step 2: Conferir os casos gerados**

Run: `python -c "import json,glob;c=json.load(open(glob.glob('saida_Tabelas*18*/casos.json')[0],encoding='utf-8'));print([(x['tela'],x['caso'],x['id']) for x in c])"`
Expected: casos `produto/base/100000`, `fornecedor/base/<id>`, mais assinaturas de produto incluindo `100610` (R10+R11+R12) e `104361` (R25); nenhum caso de `cliente`, `receber` ou `pagar`.

- [ ] **Step 3: Executar os casos na tela e coletar resultados**

Para cada caso: `powershell -File lc_janela.ps1`; enviar `acoes` + `fechar` do `roteiro_tela.json` num único `computer_batch` (sem screenshot); ler o diálogo com `lc_ler_dialogo.ps1` (ou `banco_juiz` conforme `config_leitor.json`). Sucesso = sem imagem. Em falha/indeterminado: um zoom 0.3 só do diálogo. Esperado: 100610 → "Digite o preço de compra/custo/venda do produto"; 100000 e 104361 → "Produto alterado com sucesso"; fornecedor → "Fornecedor alterado com sucesso". Salvar em `resultados.json` uma lista de `{"tela","caso","id","mensagem","gravou"}`.

- [ ] **Step 4: Finalizar o registro**

Run: `python -I rodar_migracao.py --finalizar "saida_TabelasParaImportacao_(18)" resultados.json "produto 100000 e 104361 (sem alterar dados)" "fornecedor (sem alterar dados)"`
Expected: imprime o caminho de `registros/2026-12-09_TabelasParaImportacao (18).md`; abrir e conferir as seções (tabelas, regras, estoque íntegro, sem teste: cliente/receber/pagar, resultados de tela, gravações).

- [ ] **Step 5: Atualizar o README**

Mover o conteúdo atual do `README.md` para `registros/historico-ate-2026-12-09.md` e reescrever o `README.md` com: como rodar (`rodar_migracao.py` e `--finalizar`), como a tela é lida (UIA ou banco, conforme `config_leitor.json`), os arquivos e para que servem, e lembretes (minimizar Opera/Spotify/Discord via `lc_janela.ps1`; `usuario`/`funcao` no dump bloqueia; a senha fica só em `rede.txt`).

- [ ] **Step 6: Suíte final**

Run: `python -m pytest -q`
Expected: todos passam.

---

## Auto-revisão

**Cobertura da spec:** `rodar_migracao.py` (Tasks 3, 10); aviso `usuario`/`funcao` (Task 3, `checar_dump`); leitura de `rede.txt` sem expor a senha (Task 2); contagens dump×banco (Tasks 1, 3, 10); `checa_estoque.py` (Task 4); `roteiro_tela.json`/gerador, 1 caso por tabela e assinaturas, tabela ausente não gera teste (Task 5); `lc_janela.ps1` e `lc_ler_dialogo.ps1` (Task 6); teste de viabilidade do Access Bridge com autorização e plano B (Task 7); `banco_juiz.py` (Task 8); `registro_migracao.py` com as seções da spec (Task 9); README como manual e verificação com o dump 18 (Task 11). Tratamento de erros (lote para no primeiro erro, um print pequeno) está em Task 11 Step 3 e nas Global Constraints.

**Lacunas conscientes:** Contas a Receber e a Pagar só abrem (a spec deixou salvar/alterar fora de escopo). O `banco_juiz` devolve "indeterminado" quando a linha não muda (produto já salvo antes), o que aciona o zoom 0.3: é o comportamento honesto, e não uma lacuna.

**Consistência de tipos:** `agregar_achados` devolve tuplas `(gravidade, regra, qtd, msg)`, o formato que `gerar_registro` consome; `gerar_casos(tabelas, plano, representantes, roteiro)` e `representantes(t)` mantêm as mesmas assinaturas nas Tasks 5 e 10; `executar(args, entrada, saida)` é o mesmo contrato injetado nos testes das Tasks 3 e 8.
