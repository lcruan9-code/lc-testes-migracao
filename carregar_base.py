# carregar_base.py
"""Converte um dump completo do LC (formato MySQL Administrator) numa carga SO DE DADOS para o
banco de teste, preservando a estrutura e as tabelas de sistema do destino.

Para cada tabela do dump:
- tabela que o destino nao tem -> ignorada (nao cria estrutura nova);
- tabela de sistema (usuario, empresa, config, licenca/terminal...) -> ignorada (login de teste e
  empresa/licenca do ambiente de teste continuam os mesmos);
- tabela sem dados no dump -> ignorada (o destino mantem o conteudo padrao);
- demais -> ALTER ADD COLUMN para colunas que so o dump tem, TRUNCATE e os INSERTs do dump
  (os INSERTs trazem a lista de colunas, entao colunas a mais no destino ficam no padrao).

O arquivo e lido em fluxo (dumps de centenas de MB). Bytes sao preservados (surrogateescape).

Uso: python carregar_base.py <dump.sql> <saida.sql> <colunas_destino.txt> [banco]
     colunas_destino.txt = linhas "tabela coluna" (information_schema.columns do destino).
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

TABELAS_SISTEMA = frozenset({"usuario", "funcao", "empresa", "config", "configpdv", "pc", "atualiza"})
_DEF = re.compile(r"^-- Definition of table `([^`]+)`")
_DADOS = re.compile(r"^-- Dumping data for table `([^`]+)`")
_COLUNA = re.compile(r"^  `([^`]+)` (.+?),?$")
_RODAPE = re.compile(r"^/\*!40\d{3} SET .*@OLD_")
_CABECALHO = re.compile(r"^/\*!40\d{3} SET ")
ENC = {"encoding": "utf-8", "errors": "surrogateescape"}


@dataclass
class Relatorio:
    carregadas: list[str] = field(default_factory=list)
    sistema: list[str] = field(default_factory=list)
    fora_do_destino: list[str] = field(default_factory=list)
    sem_dados: list[str] = field(default_factory=list)
    colunas_adicionadas: list[str] = field(default_factory=list)


@dataclass
class Tabela:
    nome: str
    colunas: list[tuple[str, str]] = field(default_factory=list)  # (nome, definicao)
    dados: list[str] = field(default_factory=list)


def ler_colunas_destino(arq: Path) -> dict[str, set[str]]:
    cols: dict[str, set[str]] = {}
    for linha in arq.read_text(encoding="utf-8").splitlines():
        partes = linha.split()
        if len(partes) == 2:
            cols.setdefault(partes[0].lower(), set()).add(partes[1].lower())
    return cols


def secoes(linhas):
    """Gera ('cabecalho', [linhas]), ('tabela', Tabela) ..., ('rodape', [linhas])."""
    cabecalho, rodape, atual, modo = [], [], None, "cabecalho"
    for linha in linhas:
        m = _DEF.match(linha)
        if m:
            if modo == "cabecalho":
                yield "cabecalho", cabecalho
            elif atual is not None:
                yield "tabela", atual
            atual, modo = Tabela(m.group(1)), "definicao"
            continue
        if modo == "cabecalho":
            if _CABECALHO.match(linha):
                cabecalho.append(linha)
        elif _RODAPE.match(linha):
            rodape.append(linha)
        elif _DADOS.match(linha):
            modo = "dados"
        elif modo == "definicao":
            c = _COLUNA.match(linha)
            if c:
                atual.colunas.append((c.group(1), c.group(2)))
        elif modo == "dados" and linha.strip() and not linha.startswith("--"):
            atual.dados.append(linha)
    if atual is not None:
        yield "tabela", atual
    elif modo == "cabecalho":
        yield "cabecalho", cabecalho
    yield "rodape", rodape


def tem_insert(t: Tabela) -> bool:
    return any(d.startswith("INSERT INTO") for d in t.dados)


def gerar(linhas, saida, colunas_destino: dict[str, set[str]], banco: str = "lc_sistemas",
          sistema: frozenset[str] = TABELAS_SISTEMA) -> Relatorio:
    """Escreve a carga em `saida` (arquivo texto aberto) e devolve o que foi feito com cada tabela."""
    rel = Relatorio()
    for tipo, conteudo in secoes(linhas):
        if tipo == "cabecalho":
            saida.writelines(l if l.endswith("\n") else l + "\n" for l in conteudo)
            saida.write(f"USE `{banco}`;\n")
            continue
        if tipo == "rodape":
            saida.writelines(l if l.endswith("\n") else l + "\n" for l in conteudo)
            continue
        t, nome = conteudo, conteudo.nome.lower()
        if nome not in colunas_destino:
            rel.fora_do_destino.append(t.nome)
        elif nome in sistema:
            rel.sistema.append(t.nome)
        elif not tem_insert(t):
            rel.sem_dados.append(t.nome)
        else:
            for col, definicao in t.colunas:
                if col.lower() not in colunas_destino[nome]:
                    saida.write(f"ALTER TABLE `{t.nome}` ADD COLUMN `{col}` {definicao};\n")
                    rel.colunas_adicionadas.append(f"{t.nome}.{col}")
            saida.write(f"TRUNCATE TABLE `{t.nome}`;\n")
            saida.writelines(l if l.endswith("\n") else l + "\n" for l in t.dados)
            rel.carregadas.append(t.nome)
    return rel


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    dump, destino, cols = Path(argv[0]), Path(argv[1]), Path(argv[2])
    banco = argv[3] if len(argv) > 3 else "lc_sistemas"
    with open(dump, **ENC) as ent, open(destino, "w", newline="\n", **ENC) as sai:
        rel = gerar(ent, sai, ler_colunas_destino(cols), banco)
    print(f"carregadas: {len(rel.carregadas)} | sistema preservadas: {sorted(rel.sistema)}")
    print(f"fora do destino (ignoradas): {sorted(rel.fora_do_destino)}")
    print(f"sem dados no dump (destino mantido): {len(rel.sem_dados)}")
    print(f"colunas adicionadas: {rel.colunas_adicionadas}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
