# veredito_snaps.py - roda NA VM (ou local): compara snapshots antes/depois, imprime JSON e restaura efeitos colaterais.
import json
import sys
import tempfile
from pathlib import Path

import banco_juiz
import conexao
import migracao_db

IGNORAR = {"datahora_alteracao"}


def _sql(v: str) -> str:
    return "NULL" if v == "NULL" else "'" + v.replace("\\", "\\\\").replace("'", "''") + "'"


def main(itens: list[str], restaurar: bool) -> None:
    r = conexao.ler_rede()
    saida = []
    with tempfile.TemporaryDirectory() as t:
        cnf = conexao.escrever_cnf(r, Path(t) / "my.cnf")
        for item in itens:
            tab, i = item.split(":")
            antes = json.loads(Path(f".sdd/snap_{tab}_{i}.json").read_text(encoding="utf-8"))
            depois = banco_juiz.snapshot(cnf, r["DB"], tab, int(i))
            dif = {k: [antes.get(k), depois[k]] for k in depois if antes.get(k) != depois[k] and k not in IGNORAR}
            saida.append({"item": item, "veredito": banco_juiz.veredito(antes, depois), "dif": dif})
            if restaurar and dif:
                sets = ", ".join(f"`{k}`={_sql(str(v[0]))}" for k, v in dif.items())
                migracao_db.executar(conexao.args_mysql(cnf, r["DB"]) + ["-e", f"update `{tab}` set {sets} where id={int(i)}"])
    print(json.dumps(saida, ensure_ascii=False))


if __name__ == "__main__":
    main([a for a in sys.argv[1:] if not a.startswith("--")], "--restaurar" in sys.argv)
