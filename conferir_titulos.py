"""Totais esperados (pelo banco) das telas Contas a Receber / Contas a Pagar apos 'Pesquisar' sem filtros.

Uso: python -I conferir_titulos.py            -> imprime os totais esperados para comparar com os cards da tela.
A tela usa valor_original como "Valor/Corrigido"; vencido = vencimento < hoje; vencendo = vencimento == hoje.
"""
from __future__ import annotations

import datetime
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import conexao  # noqa: E402
import migracao_db  # noqa: E402

TABELAS = ("receber", "pagar")


def resumir(linhas: list[tuple[str, float]], hoje: str) -> dict:
    """linhas = [(vencimento 'YYYY-MM-DD', valor_original)]."""
    def soma(f):
        return round(sum(v for d, v in linhas if f(d)), 2)
    return {"registros": len(linhas), "total": soma(lambda d: True),
            "vencido": soma(lambda d: d < hoje), "vencendo": soma(lambda d: d == hoje)}


def esperado(hoje: str | None = None) -> dict[str, dict]:
    hoje = hoje or datetime.date.today().isoformat()
    rede = conexao.ler_rede()
    saida = {}
    with tempfile.TemporaryDirectory() as tmp:
        cnf = conexao.escrever_cnf(rede, Path(tmp) / "my.cnf")
        for t in TABELAS:
            txt = migracao_db.executar(conexao.args_mysql(cnf, rede["DB"]) + ["-N", "-B", "-e", f"select vencimento, valor_original from {t}"])
            linhas = [(a, float(b)) for a, b in (l.split("\t") for l in txt.splitlines() if l.strip())]
            saida[t] = resumir(linhas, hoje)
    return saida


if __name__ == "__main__":
    for t, r in esperado().items():
        print(t, r)
