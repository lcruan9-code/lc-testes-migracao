"""Suite estatica de Cliente / Fornecedor / Contas a Receber.  Uso: python -I run_cadastros.py <dump.sql> [saida_dir]"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from dumpparse import load_dump  # noqa: E402
from regras_cadastros import REGRAS_CEST, REGRAS_CLIENTE, REGRAS_FORNECEDOR, REGRAS_NCM, REGRAS_RECEBER, so_digitos  # noqa: E402

ORDEM = ['BLOQUEIA', 'CONFIRMA', 'ALTA', 'MEDIA', 'BAIXA']
CONJUNTOS = [('cliente', REGRAS_CLIENTE), ('fornecedor', REGRAS_FORNECEDOR), ('receber', REGRAS_RECEBER),
              ('cest', REGRAS_CEST), ('ncm', REGRAS_NCM)]


def avaliar(t: dict, cfg: dict) -> list[tuple]:
    ctx = {
        'cfg': cfg,
        'ids': {'pais': {r['id'] for r in t.get('pais', [])}, 'cliente': {r['id'] for r in t.get('cliente', [])}},
        'docs': collections.Counter(so_digitos(r['cpf_cnpj']) for r in t.get('cliente', [])),
        'docs_f': collections.Counter(so_digitos(r['cnpj_cpf']) for r in t.get('fornecedor', [])),
    }
    achados = []
    for tabela, regras in CONJUNTOS:
        for r in t.get(tabela, []):
            for rg in regras:
                try:
                    det = rg.check(r, ctx)
                except Exception as e:
                    det = f"ERRO NA REGRA: {e!r}"
                if det:
                    achados.append((tabela, rg.sev, rg.id, r['id'], (r.get('nome') or r.get('documento') or '')[:40], rg.msg_tela, det))
    return achados


def main(argv: list[str]) -> int:
    cfg = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
    _, t = load_dump(argv[1])
    achados = avaliar(t, cfg)
    out = Path(argv[2]) if len(argv) > 2 else HERE / 'saida_cadastros'
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'resultado.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['tabela', 'severidade', 'regra', 'id', 'nome', 'mensagem_tela', 'detalhe'])
        w.writerows(sorted(achados, key=lambda a: (a[0], ORDEM.index(a[1]), a[2], a[3])))
    cont = collections.Counter((a[0], a[1], a[2], a[5]) for a in achados)
    print('| Tabela | Gravidade | Regra | Qtd | Mensagem |\n|---|---|---|---|---|')
    for (tb, sv, rid, msg), n in sorted(cont.items(), key=lambda x: (x[0][0], ORDEM.index(x[0][1]), x[0][2])):
        print(f"| {tb} | {sv} | {rid} | {n} | {msg} |")
    print({tb: len(t.get(tb, [])) for tb, _ in CONJUNTOS})
    return 1 if any(a[1] == 'BLOQUEIA' for a in achados) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
