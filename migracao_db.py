# migracao_db.py
"""Backup, aplicacao e conferencia de um dump no MySQL do LC."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Callable

from conexao import args_dump, args_mysql

USUARIO_TABELAS = {"usuario", "funcao"}
Executor = Callable[..., str]


class DumpPerigoso(Exception):
    """O dump recriaria tabelas de usuarios/permissoes."""


def checar_dump(tabelas: list[str], permitir_usuario: bool = False) -> None:
    achadas = sorted(USUARIO_TABELAS.intersection(t.lower() for t in tabelas))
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
        if saida:
            Path(saida).unlink(missing_ok=True)
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:500])
    return "" if saida else p.stdout.decode("utf-8", "replace")


def backup(cnf: Path, db: str, tabelas: list[str], destino: Path, exec: Executor = executar) -> Path | None:
    """Backup so das tabelas que ja existem no banco; None se nenhuma existir."""
    saida = exec(args_mysql(cnf, db) + ["-N", "-e", "SHOW TABLES"], None, None)
    existentes = {l.strip().lower() for l in saida.splitlines() if l.strip()}
    presentes = [t for t in tabelas if t.lower() in existentes]
    if not presentes:
        return None
    destino.parent.mkdir(parents=True, exist_ok=True)
    exec(args_dump(cnf, db, presentes), None, destino)
    return destino


def aplicar(cnf: Path, db: str, dump: Path, exec: Executor = executar) -> None:
    exec(args_mysql(cnf, db), dump, None)


def contar(cnf: Path, db: str, tabelas: list[str], exec: Executor = executar) -> dict[str, int]:
    invalidas = [t for t in tabelas if not re.fullmatch(r"\w+", t)]
    if invalidas:
        raise ValueError(f"nome(s) de tabela invalido(s): {invalidas}")
    sql = " UNION ALL ".join(f"SELECT '{t}', COUNT(*) FROM `{t}`" for t in tabelas)
    saida = exec(args_mysql(cnf, db) + ["-N", "-e", sql], None, None)
    r: dict[str, int] = {}
    for linha in saida.splitlines():
        nome, _, n = linha.partition("\t")
        if nome:
            r[nome] = int(n)
    return r
