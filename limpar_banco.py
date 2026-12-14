"""Ponto de limpeza: aplica o dump de marco zero (banco limpo com o padrao do LC) antes de uma nova migracao.

Uso: python -I limpar_banco.py "<marco_zero.sql>"   |   python -I limpar_banco.py --verificar
Faz backup COMPLETO do banco, aplica o dump e confere as contagens de linhas contra o dump.
"""
from __future__ import annotations

import datetime
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import conexao  # noqa: E402
import migracao_db  # noqa: E402
from dump_tabelas import contagens_do_dump, tabelas_do_dump  # noqa: E402


def tabelas_extras(existentes: list[str], do_dump: list[str]) -> list[str]:
    dump = {t.lower() for t in do_dump}
    return sorted(t.lower() for t in existentes if t.lower() not in dump)


def diferencas_contagem(dump: dict[str, int], banco: dict[str, int]) -> dict[str, tuple[int, int]]:
    """Compara so tabelas em que o parser leu linhas no dump (o parser le 0 em INSERT com lista de colunas)."""
    return {t: (n, banco.get(t, -1)) for t, n in dump.items() if n and banco.get(t, -1) != n}


def fora_do_marco_zero(atual: dict[str, int], base: dict[str, int]) -> dict[str, tuple[int, int]]:
    """(esperado, atual) das tabelas cujo numero de linhas difere da linha de base do marco zero."""
    return {t: (base.get(t, 0), atual.get(t, 0)) for t in sorted(set(base) | set(atual)) if base.get(t, 0) != atual.get(t, 0)}


def verificar() -> dict[str, tuple[int, int]]:
    rede = conexao.ler_rede()
    base = json.loads((HERE / "marco_zero_contagens.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        cnf = conexao.escrever_cnf(rede, Path(tmp) / "my.cnf")
        tabs = migracao_db.executar(conexao.args_mysql(cnf, rede["DB"]) + ["-N", "-e", "SHOW TABLES"]).split()
        atual = migracao_db.contar(cnf, rede["DB"], tabs)
    return fora_do_marco_zero(atual, base)


def validar_marco_zero(dump: Path, db: str) -> None:
    texto = Path(dump).read_text(encoding="utf-8", errors="replace")
    alvos = {m.lower() for m in re.findall(r"^\s*(?:CREATE DATABASE(?: IF NOT EXISTS)?|USE)\s+`?(\w+)`?", texto, re.I | re.M)}
    if alvos and alvos != {db.lower()}:
        raise ValueError(f"O dump aponta para o banco {sorted(alvos)}, mas o LC usa '{db}'.")


def limpar(dump: Path) -> dict:
    rede = conexao.ler_rede()
    validar_marco_zero(dump, rede["DB"])
    tabelas = tabelas_do_dump(dump)
    with tempfile.TemporaryDirectory() as tmp:
        cnf = conexao.escrever_cnf(rede, Path(tmp) / "my.cnf")
        destino = HERE / "backups" / f"{datetime.datetime.now():%Y-%m-%d_%H%M%S}_completo_antes_da_limpeza.sql"
        destino.parent.mkdir(parents=True, exist_ok=True)
        migracao_db.executar(conexao.args_dump(cnf, rede["DB"], []), None, destino)
        migracao_db.aplicar(cnf, rede["DB"], dump)
        existentes = [l for l in migracao_db.executar(conexao.args_mysql(cnf, rede["DB"]) + ["-N", "-e", "SHOW TABLES"]).split()]
        contagens = migracao_db.contar(cnf, rede["DB"], [t for t in tabelas if t in {e.lower() for e in existentes}])
    return {"backup": str(destino), "tabelas": len(tabelas), "extras": tabelas_extras(existentes, tabelas),
            "diferencas": diferencas_contagem(contagens_do_dump(dump), contagens)}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    if argv[1] == "--verificar":
        try:
            sujas = verificar()
        except (RuntimeError, FileNotFoundError, KeyError) as e:
            print(f"ABORTADO: {e}")
            return 4
        print("Banco no marco zero." if not sujas else f"Banco FORA do marco zero (esperado, atual): {sujas}")
        return 1 if sujas else 0
    try:
        r = limpar(Path(argv[1]))
    except (ValueError, RuntimeError, FileNotFoundError, KeyError) as e:
        print(f"ABORTADO: {e}")
        return 4
    print(f"Backup completo: {r['backup']}\nTabelas recriadas: {r['tabelas']}")
    print(f"Tabelas no banco fora do dump (nao tocadas): {r['extras'] or 'nenhuma'}")
    print(f"Diferencas de contagem (dump, banco): {r['diferencas'] or 'nenhuma'}")
    return 1 if r["diferencas"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
