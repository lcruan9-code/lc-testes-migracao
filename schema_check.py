"""Compara o esquema das tabelas do dump com as colunas que o proprio sistema adiciona por ALTER TABLE
(Inicializacao.java decompilado). Coluna faltando = tela/consulta quebra (ex.: usuario.acrescimo_permitido).
Uso: python -I schema_check.py <dump.sql> [Inicializacao.java]"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dumpparse import load_dump

INIC = Path(r'C:\LC sistemas - Softhouse\decompilado\Inicializacao\Inicializacao.java')


def esperadas(java: Path) -> dict[str, list[str]]:
    txt = java.read_text(encoding='utf-8', errors='replace')
    exp: dict[str, list[str]] = {}
    for tb, col in re.findall(r"ALTER TABLE `(\w+)` ADD COLUMN `(\w+)`", txt):
        exp.setdefault(tb, [])
        if col not in exp[tb]:
            exp[tb].append(col)
    return exp


def main(argv):
    cols, _ = load_dump(argv[1])
    exp = esperadas(Path(argv[2]) if len(argv) > 2 else INIC)
    falta = {t: [c for c in exp[t] if c not in cols[t]] for t in cols if t in exp}
    falta = {t: v for t, v in falta.items() if v}
    for t, v in sorted(falta.items()):
        print(f"{t}: faltam {len(v)} coluna(s) que o sistema espera: {', '.join(v[:12])}{' ...' if len(v) > 12 else ''}")
    print(f"tabelas recriadas pelo dump: {len(cols)}; com colunas faltando: {len(falta)}")
    return 1 if falta else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
