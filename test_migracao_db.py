# test_migracao_db.py
from pathlib import Path

import pytest

from migracao_db import DumpPerigoso, aplicar, backup, checar_dump, contar


def test_usuario_bloqueia_sem_flag():
    with pytest.raises(DumpPerigoso):
        checar_dump(["produto", "usuario"])
    checar_dump(["produto", "usuario"], permitir_usuario=True)
    checar_dump(["produto", "fornecedor"])


def test_contar_parseia_saida():
    chamadas = []

    def falso(args, entrada=None, saida=None):
        chamadas.append(args)
        return "produto\t5777\nfornecedor\t39\n"

    r = contar(Path("x.cnf"), "db", ["produto", "fornecedor"], exec=falso)
    assert r == {"produto": 5777, "fornecedor": 39}
    assert "-N" in chamadas[0]


def test_backup_e_aplicar_passam_arquivos(tmp_path):
    vistos = []

    def falso(args, entrada=None, saida=None):
        if "SHOW TABLES" in args:
            return "produto\n"
        vistos.append((entrada, saida))
        return ""

    d = tmp_path / "dump.sql"
    d.write_text("x", encoding="utf-8")
    b = backup(Path("x.cnf"), "db", ["produto"], tmp_path / "bk.sql", exec=falso)
    aplicar(Path("x.cnf"), "db", d, exec=falso)
    assert b == tmp_path / "bk.sql"
    assert vistos[0] == (None, tmp_path / "bk.sql")
    assert vistos[1] == (d, None)


def test_executar_real_ok_e_erro():
    import sys
    from migracao_db import executar
    assert executar([sys.executable, "-c", "print('oi')"]).strip() == "oi"
    with pytest.raises(RuntimeError, match="falhou"):
        executar([sys.executable, "-c", "import sys; sys.stderr.write('falhou'); sys.exit(3)"])


def test_executar_apaga_saida_parcial(tmp_path):
    import sys
    from migracao_db import executar
    destino = tmp_path / "parcial.sql"
    with pytest.raises(RuntimeError):
        executar([sys.executable, "-c", "import sys; print('x'); sys.exit(1)"], saida=destino)
    assert not destino.exists()


def test_checar_dump_ignora_caixa():
    with pytest.raises(DumpPerigoso):
        checar_dump(["Produto", "Usuario"])
    with pytest.raises(DumpPerigoso):
        checar_dump(["FUNCAO"])


def test_backup_so_tabelas_existentes(tmp_path):
    chamadas = []

    def falso(args, entrada=None, saida=None):
        chamadas.append(args)
        return "produto\n" if "SHOW TABLES" in args else ""

    b = backup(Path("x.cnf"), "db", ["produto", "nova"], tmp_path / "bk.sql", exec=falso)
    assert b == tmp_path / "bk.sql"
    dump = [a for a in chamadas if "SHOW TABLES" not in a][0]
    assert "produto" in dump and "nova" not in dump


def test_backup_sem_tabelas_existentes_retorna_none(tmp_path):
    chamadas = []

    def falso(args, entrada=None, saida=None):
        chamadas.append(args)
        return ""

    assert backup(Path("x.cnf"), "db", ["nova"], tmp_path / "bk.sql", exec=falso) is None
    assert len(chamadas) == 1


def test_contar_valida_nome():
    with pytest.raises(ValueError):
        contar(Path("x.cnf"), "db", ["a`; DROP TABLE x; --"], exec=lambda *a, **k: "")
