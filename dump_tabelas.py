# dump_tabelas.py
"""Tabelas e contagens de linhas de um dump .sql de migracao."""
from __future__ import annotations

import re
from pathlib import Path

from dumpparse import load_dump

_TABELA = re.compile(
    r"(?:DROP\s+TABLE(?:\s+IF\s+EXISTS)?|CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?"
    r"|INSERT(?:\s+IGNORE)?\s+INTO|TRUNCATE(?:\s+TABLE)?|DELETE\s+FROM)\s+`?(\w+)`?",
    re.I,
)


def tabelas_do_dump(path) -> list[str]:
    texto = Path(path).read_text(encoding="utf-8", errors="replace")
    vistas: list[str] = []
    for m in _TABELA.finditer(texto):
        nome = m.group(1).lower()
        if nome not in vistas:
            vistas.append(nome)
    return vistas


def contagens_do_dump(path) -> dict[str, int]:
    _, tabelas = load_dump(str(path))
    por_nome: dict[str, int] = {}
    for nome, linhas in tabelas.items():
        por_nome[nome.lower()] = por_nome.get(nome.lower(), 0) + len(linhas)
    return {nome: por_nome.get(nome, 0) for nome in tabelas_do_dump(path)}
