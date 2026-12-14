"""Compara dois dumps: produtos novos, removidos e campos alterados. Uso: python -I diff_dumps.py antigo.sql novo.sql"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dumpparse import load_dump

_, a = load_dump(sys.argv[1]); _, b = load_dump(sys.argv[2])
A = {p['id']: p for p in a['produto']}; B = {p['id']: p for p in b['produto']}
print('produtos: antigo', len(A), 'novo', len(B))
print('novos:', sorted(set(B) - set(A))); print('removidos:', sorted(set(A) - set(B)))
for pid in sorted(set(A) & set(B)):
    ch = {k: (A[pid][k], B[pid][k]) for k in A[pid] if A[pid][k] != B[pid].get(k) and k != 'datahora_alteracao'}
    if ch: print(pid, B[pid]['nome'][:28], {k: v for k, v in list(ch.items())[:6]})
for t in ('estoquesaldo', 'estoque', 'ajusteestoque', 'cliente', 'categoria', 'subcategoria', 'fabricante', 'fornecedor', 'unidade', 'grupotributacao', 'ncm', 'cest', 'cst'):
    if len(a.get(t, [])) != len(b.get(t, [])): print('tabela', t, len(a.get(t, [])), '->', len(b.get(t, [])))
