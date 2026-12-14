# banco_juiz.py
"""Plano B de leitura: compara a linha no MySQL antes e depois do Salvar."""
from __future__ import annotations

from pathlib import Path

from conexao import args_mysql
from migracao_db import executar


def snapshot(cnf: Path, db: str, tabela: str, ident: int, exec=executar) -> dict[str, str]:
    sql = f"SELECT * FROM `{tabela}` WHERE id = {int(ident)}"
    saida = exec(args_mysql(cnf, db) + ["-B", "-e", sql], None, None)
    linhas = [l.rstrip("\r") for l in saida.split("\n")]
    if len(linhas) < 2 or not linhas[1]:
        return {}
    return dict(zip(linhas[0].split("\t"), linhas[1].split("\t")))


def veredito(antes: dict[str, str], depois: dict[str, str]) -> str:
    """"erro" se algum snapshot veio vazio (linha inexistente/consulta falhou): nunca conta como gravado."""
    if not antes or not depois:
        return "erro"
    return "gravou" if antes != depois else "indeterminado"
