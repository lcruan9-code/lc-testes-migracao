# registro_migracao.py
"""Gera o registro em Markdown de uma migracao (um arquivo por dump)."""
from __future__ import annotations

from pathlib import Path


def _cel(c) -> str:
    return " ".join(str(c).replace("\r", "").split("\n")).replace("|", "\\|")


def _tabela(cab: list[str], linhas: list[list]) -> str:
    out = ["| " + " | ".join(cab) + " |", "|" + "---|" * len(cab)]
    out += ["| " + " | ".join(_cel(c) for c in l) + " |" for l in linhas]
    return "\n".join(out)


def gerar_registro(info: dict) -> str:
    p = [f"# Registro de migracao - {Path(info['dump']).name}", "",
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
