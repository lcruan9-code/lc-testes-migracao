"""Roda a suite estatica contra um dump .sql de migracao.

Uso:  python -I run_suite.py <dump.sql> [saida_dir]
Gera: resultado.csv (1 linha por produto x regra), resumo.md e plano_ui.json
(1 produto representativo por 'assinatura' de falhas, para confirmar na tela com custo minimo).
"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from dumpparse import load_dump  # noqa: E402
from regras_produto import REGRAS  # noqa: E402

ORDEM = ['BLOQUEIA', 'CONFIRMA', 'ALTA', 'MEDIA', 'BAIXA']
TELA = ('BLOQUEIA', 'CONFIRMA')


def montar_ctx(t: dict, cfg: dict) -> dict:
    prods = t.get('produto', [])
    saldo: dict = collections.defaultdict(float)
    for r in t.get('estoquesaldo', []):
        saldo[r['id_produto']] += r['quantidade'] or 0
    nulos = {k: sum(p[k] is None for p in prods) / len(prods) for k in prods[0]} if prods else {}
    return {
        'nulos': nulos,
        'cfg': cfg,
        'ids': {n: {r['id'] for r in t.get(n, [])} for n in
                ('fabricante', 'fornecedor', 'categoria', 'subcategoria', 'ncm', 'unidade', 'grupotributacao', 'cst')},
        'ncm': {r['id']: r for r in t.get('ncm', [])},
        'grupos': {r['id']: r for r in t.get('grupotributacao', [])},
        'saldo': saldo,
        'nomes': collections.Counter((p['nome'] or '').strip().upper() for p in prods),
        'barras': collections.Counter(p['codigo_barras'].zfill(15) for p in prods if p['codigo_barras']),
        'codigos': collections.Counter(p['codigo'] for p in prods if p['codigo']),
    }


def avaliar(t: dict, cfg: dict) -> list[tuple]:
    ctx = montar_ctx(t, cfg)
    achados = []
    for p in t.get('produto', []):
        for r in REGRAS:
            try:
                det = r.check(p, ctx)
            except Exception as e:  # regra quebrada nao pode esconder as demais
                det = f"ERRO NA REGRA: {e!r}"
            if det:
                achados.append((r.sev, r.id, p['id'], p['nome'], r.msg_tela, det))
    return achados


def plano_ui(achados: list[tuple], inativos: frozenset = frozenset()) -> list[dict]:
    """Um representante por assinatura (conjunto de regras que a TELA aplica); prefere produto ativo (inativo some da pesquisa)."""
    sig: dict = collections.defaultdict(list)
    por_prod: dict = collections.defaultdict(set)
    for sev, rid, pid, *_ in achados:
        if sev in TELA:
            por_prod[pid].add(rid)
    for pid, rids in por_prod.items():
        sig[tuple(sorted(rids))].append(pid)
    return [{'regras_esperadas': list(k), 'produto_representante': next((x for x in v if x not in inativos), v[0]), 'qtd_produtos': len(v)}
            for k, v in sorted(sig.items(), key=lambda x: -len(x[1]))]


def escrever(achados: list[tuple], total: int, plano: list[dict], out: Path, origem: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'resultado.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['severidade', 'regra', 'id_produto', 'nome', 'mensagem_tela', 'detalhe'])
        w.writerows(sorted(achados, key=lambda a: (ORDEM.index(a[0]), a[1], a[2])))
    (out / 'plano_ui.json').write_text(json.dumps(plano, indent=2, ensure_ascii=False), encoding='utf-8')

    cont = collections.Counter((a[0], a[1], a[4]) for a in achados)
    afet = collections.defaultdict(set)
    for a in achados:
        afet[a[0]].add(a[2])
    linhas = [f"# Resultado da suite — {Path(origem).name}", '', f"Produtos no dump: **{total}**", '',
              '| Gravidade | Produtos afetados | % |', '|---|---|---|']
    for s in ORDEM:
        n = len(afet.get(s, ()))
        linhas.append(f"| {s} | {n} | {n / total * 100:.0f}% |" if total else f"| {s} | 0 | 0% |")
    linhas += ['', '| Gravidade | Regra | Qtd | O que a tela/usuario ve |', '|---|---|---|---|']
    for (s, rid, msg), n in sorted(cont.items(), key=lambda x: (ORDEM.index(x[0][0]), x[0][1])):
        linhas.append(f"| {s} | {rid} | {n} | {msg} |")
    bloq = len(afet.get('BLOQUEIA', ()))
    linhas += ['', f"**Veredito:** {'REPROVADO — ' + str(bloq) + ' produto(s) nao salvam na tela' if bloq else 'sem bloqueios de tela'}.",
               '', f"Plano de confirmacao na tela: {len(plano)} assinatura(s) distinta(s) (ver `plano_ui.json`)."]
    (out / 'resumo.md').write_text('\n'.join(linhas) + '\n', encoding='utf-8')
    print('\n'.join(linhas))


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cfg = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
    _, t = load_dump(argv[1])
    achados = avaliar(t, cfg)
    escrever(achados, len(t.get('produto', [])), plano_ui(achados),
             Path(argv[2]) if len(argv) > 2 else HERE / 'saida', argv[1])
    return 1 if any(a[0] == 'BLOQUEIA' for a in achados) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
