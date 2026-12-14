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
        q = e["quantidade"] or 0
        soma[e["id_produto"]] += q if e["operacao"] == "E" else -q
    saldo_por_produto: dict = defaultdict(float)
    for s in saldos:
        saldo_por_produto[s["id_produto"]] += s["quantidade"] or 0
    ruins = [p for p, q in saldo_por_produto.items() if abs(soma[p] - q) > EPS]
    if ruins:
        problemas.append(f"{len(ruins)} saldo(s) diferente(s) da soma dos movimentos (ex.: produto {ruins[0]})")
    negs = [p for p, q in saldo_por_produto.items() if q < 0]
    if negs:
        problemas.append(f"{len(negs)} saldo(s) negativo(s) (ex.: produto {negs[0]})")
    if "estoque" in (t.get("produto") or [{}])[0]:  # coluna produto.estoque x saldo
        div = [pr["id"] for pr in t["produto"] if abs((pr["estoque"] or 0) - saldo_por_produto.get(pr["id"], 0)) > EPS]
        if div:
            problemas.append(f"{len(div)} produto(s) com produto.estoque diferente do saldo (ex.: produto {div[0]})")
    dif = sum(1 for a in ajustes
              if abs((a["estoque_desejado"] or 0) - (a["estoque_antigo"] or 0) - (a["diferenca"] or 0)) > EPS)
    if dif:
        problemas.append(f"{dif} ajuste(s) com diferenca inconsistente")
    return problemas
