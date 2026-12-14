# rodar_migracao.py
"""Orquestrador: backup, aplica o dump, analise estatica, gera casos de tela e o registro.

Uso:
  python -I rodar_migracao.py <dump.sql> [--sem-aplicar] [--permitir-usuario]
  python -I rodar_migracao.py --finalizar <saida_dir> <resultados.json> [gravacoes ...]
"""
from __future__ import annotations

import collections
import datetime
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import conexao  # noqa: E402
import migracao_db  # noqa: E402
import roteiro_tela  # noqa: E402
import run_cadastros  # noqa: E402
import run_suite  # noqa: E402
from checa_estoque import checar_estoque  # noqa: E402
from dump_tabelas import contagens_do_dump, tabelas_do_dump  # noqa: E402
from dumpparse import load_dump  # noqa: E402
from registro_migracao import salvar_registro  # noqa: E402


def normalizar_cadastros(achados: list[tuple]) -> list[tuple]:
    """(tabela, sev, regra, id, nome, msg, det) -> formato de 6 campos do run_suite."""
    return [(sev, f"{tabela}:{regra}", i, nome, msg, det) for tabela, sev, regra, i, nome, msg, det in achados]


def agregar_achados(achados: list[tuple]) -> list[tuple]:
    cont = collections.Counter((a[0], a[1], a[4]) for a in achados)
    ordem = {g: i for i, g in enumerate(run_suite.ORDEM)}
    return sorted(((g, r, n, m) for (g, r, m), n in cont.items()), key=lambda x: (ordem.get(x[0], 9), x[1]))


def montar_info_estatica(dump, tabelas, c_dump, c_banco, backup, achados, estoque) -> dict:
    roteiro = roteiro_tela.carregar_roteiro()
    sem = [(t, "tabela ausente do dump") for t in roteiro_tela.TELA_DA_TABELA if t not in tabelas]
    sem += [(t, "tabela vazia") for t in tabelas
            if t in roteiro_tela.TELA_DA_TABELA and roteiro.get(t, {}).get("salva") and not c_dump.get(t)]
    return {"dump": str(dump), "data": datetime.date.today().isoformat(), "tabelas": list(tabelas),
            "contagens_dump": c_dump, "contagens_banco": c_banco, "backup": str(backup),
            "achados": agregar_achados(achados), "estoque": list(estoque), "sem_teste": sem,
            "resultados_tela": [], "gravacoes": []}


def preparar(dump: Path, saida: Path, aplicar: bool = True, permitir_usuario: bool = False) -> dict:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    tabelas = tabelas_do_dump(dump)
    migracao_db.checar_dump(tabelas, permitir_usuario)
    c_dump = contagens_do_dump(dump)
    backup, c_banco = "(nao aplicado)", {}
    if aplicar:
        rede = conexao.ler_rede()
        with tempfile.TemporaryDirectory() as tmp:
            cnf = conexao.escrever_cnf(rede, Path(tmp) / "my.cnf")
            agora = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
            destino = HERE / "backups" / f"{agora}_{dump.stem}.sql"
            backup = migracao_db.backup(cnf, rede["DB"], tabelas, destino)
            backup = backup if backup is not None else "(nenhum: tabelas ainda nao existem no banco)"
            migracao_db.aplicar(cnf, rede["DB"], dump)
            saida.mkdir(parents=True, exist_ok=True)
            parcial = montar_info_estatica(dump, tabelas, c_dump, {}, backup, [], [])
            (saida / "info.json").write_text(json.dumps(parcial, ensure_ascii=False, indent=1), encoding="utf-8")
            c_banco = migracao_db.contar(cnf, rede["DB"], tabelas)
    _, t = load_dump(str(dump))
    produtos = run_suite.avaliar(t, cfg)
    achados = produtos + normalizar_cadastros(run_cadastros.avaliar(t, cfg))
    inativos = frozenset(p['id'] for p in t.get('produto', []) if str(p.get('ativo', '1')) == '0')
    plano = run_suite.plano_ui(produtos, inativos)
    reps = roteiro_tela.representantes(t)
    chaves = roteiro_tela.chaves_de_busca(t, reps)
    casos = roteiro_tela.gerar_casos(tabelas, plano, reps, roteiro_tela.carregar_roteiro(), chaves)
    saida.mkdir(parents=True, exist_ok=True)
    info = montar_info_estatica(dump, tabelas, c_dump, c_banco, backup, achados, checar_estoque(t))
    (saida / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    (saida / "casos.json").write_text(json.dumps(casos, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def finalizar(saida: Path, resultados: list[dict], gravacoes: list[str], pasta_registros: Path | None = None) -> Path:
    info = json.loads((saida / "info.json").read_text(encoding="utf-8"))
    info["achados"] = [tuple(a) for a in info["achados"]]
    info["sem_teste"] = [tuple(s) for s in info["sem_teste"]]
    info["resultados_tela"], info["gravacoes"] = resultados, gravacoes
    return salvar_registro(info, pasta_registros or HERE / "registros")


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[1] == "--finalizar":
        res = json.loads(Path(argv[3]).read_text(encoding="utf-8"))
        print(finalizar(Path(argv[2]), res, argv[4:]))
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    dump = Path(argv[1])
    saida = HERE / f"saida_{dump.stem.replace(' ', '_')}"
    try:
        info = preparar(dump, saida, "--sem-aplicar" not in argv, "--permitir-usuario" in argv)
    except migracao_db.DumpPerigoso as e:
        print(f"ABORTADO: {e}")
        return 3
    except (RuntimeError, FileNotFoundError, KeyError) as e:
        print(f"ERRO ({type(e).__name__}): {str(e)[:300]}. Se o dump ja foi aplicado, veja {saida / 'info.json'} (backup).")
        return 4
    bloqueia = sum(n for g, _, n, _ in info["achados"] if g == "BLOQUEIA")
    print(f"Tabelas: {len(info['tabelas'])} | achados BLOQUEIA: {bloqueia} | casos de tela em {saida / 'casos.json'}")
    return 1 if bloqueia else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
