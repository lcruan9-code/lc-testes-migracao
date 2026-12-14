# roteiro_tela.py
"""Gera os casos de tela (lotes de acoes) a partir do dump e do plano_ui."""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROTEIRO = Path(__file__).resolve().parent / "roteiro_tela.json"
TELA_DA_TABELA = {"produto": "produto", "fornecedor": "fornecedor", "cliente": "cliente",
                  "receber": "receber", "pagar": "pagar",
                  "categoria": "categoria", "subcategoria": "subcategoria", "grupotributacao": "grupotributacao",
                  "fabricante": "fabricante", "cst": "cst", "cest": "cest", "ncm": "ncm"}


def carregar_roteiro(path: Path = ROTEIRO) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


PADRAO_ATE = {"cliente": 2, "fornecedor": 2, "grupotributacao": 1, "cest": 1, "ncm": 1}  # ids reservados do sistema (CLIENTE FINAL/SAIDAS, fornecedores padrao): nao testar


def representantes(t: dict) -> dict[str, int]:
    """Menor id de cada tabela, pulando os cadastros padrao do sistema (nao aparecem/nao podem ser alterados)."""
    reps = {}
    for tab in TELA_DA_TABELA:
        linhas = [r for r in t.get(tab) or [] if r["id"] > PADRAO_ATE.get(tab, 0)]
        ativos = [r for r in linhas if str(r.get("ativo", "1")) != "0"]  # inativo some da pesquisa da tela (Q17)
        ids = [r["id"] for r in (ativos or linhas)]
        if ids:
            reps[tab] = min(ids)
    return reps


CAMPO_DE_BUSCA = {"cest": "cest", "ncm": "codigo"}  # telas que pesquisam por codigo e nao por id


def chaves_de_busca(t: dict, reps: dict[str, int]) -> dict[str, str]:
    saida = {}
    for tab, campo in CAMPO_DE_BUSCA.items():
        if tab in reps:
            linha = next(r for r in t[tab] if r["id"] == reps[tab])
            saida[tab] = str(linha[campo])
    return saida


def _acoes(tela_cfg: dict, ident) -> list[dict]:  # ident = o que se digita na pesquisa (id, ou codigo se a tela pesquisa por codigo)
    acoes = copy.deepcopy(tela_cfg["sequencia"])
    for a in acoes:
        if "text" in a:
            a["text"] = a["text"].replace("{id}", str(ident))
    return acoes


def gerar_casos(tabelas: list[str], plano: list[dict], reps: dict[str, int], roteiro: dict, chaves: dict[str, str] | None = None) -> list[dict]:
    casos: list[dict] = []
    for tabela in tabelas:
        tela = TELA_DA_TABELA.get(tabela)
        if tela is None or tela not in roteiro:
            continue
        ident = reps.get(tabela)
        if ident is None and roteiro[tela].get("salva"):
            continue  # tabela sem linhas: nao ha o que carregar e salvar
        casos.append({"tela": tela, "caso": "base", "id": ident, "acoes": _acoes(roteiro[tela], (chaves or {}).get(tabela, ident))})
        if tela != "produto":
            continue
        for item in plano:
            alvo = item["produto_representante"]
            if alvo == ident:
                continue
            nome = "assinatura:" + "+".join(item["regras_esperadas"])
            casos.append({"tela": tela, "caso": nome, "id": alvo, "acoes": _acoes(roteiro[tela], alvo)})
    return casos
