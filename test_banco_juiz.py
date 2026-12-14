# test_banco_juiz.py
from pathlib import Path

from banco_juiz import snapshot, veredito


def test_veredito():
    assert veredito({"a": "1"}, {"a": "2"}) == "gravou"
    assert veredito({"a": "1"}, {"a": "1"}) == "indeterminado"


def test_snapshot_parseia_saida_tabular():
    def falso(args, entrada=None, saida=None):
        assert any("WHERE id = 7" in a for a in args)
        return "id\tnome\tvalor_frete\n7\tTESTE\tNULL\n"

    s = snapshot(Path("x.cnf"), "db", "produto", 7, exec=falso)
    assert s == {"id": "7", "nome": "TESTE", "valor_frete": "NULL"}


def test_snapshot_nao_quebra_em_separadores_unicode():
    def falso(args, entrada=None, saida=None):
        return "id\tnome\n7\tA\x0bB\u2028C\n"

    assert snapshot(Path("x.cnf"), "db", "produto", 7, exec=falso) == {"id": "7", "nome": "A\x0bB\u2028C"}


def test_snapshot_vazio_nao_conta_como_gravou():
    assert veredito({"a": "1"}, {}) == "erro"
    assert veredito({}, {"a": "1"}) == "erro"
