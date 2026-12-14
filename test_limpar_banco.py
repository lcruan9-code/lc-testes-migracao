from pathlib import Path

import pytest

from limpar_banco import diferencas_contagem, fora_do_marco_zero, tabelas_extras, validar_marco_zero


def test_tabelas_extras_ignora_caixa():
    assert tabelas_extras(["produto", "Nova", "x"], ["PRODUTO", "x"]) == ["nova"]


def test_diferencas_contagem():
    assert diferencas_contagem({"a": 2, "b": 0}, {"a": 2, "b": 3}) == {}
    assert diferencas_contagem({"a": 2, "b": 5}, {"a": 2, "b": 3}) == {"b": (5, 3)}
    assert diferencas_contagem({"a": 2}, {"a": 2}) == {}


def test_marco_zero_deve_ter_create_database_do_banco_certo(tmp_path):
    f = tmp_path / "d.sql"
    f.write_text("CREATE DATABASE IF NOT EXISTS outro;\nUSE outro;\nDROP TABLE IF EXISTS `a`;\n", encoding="utf-8")
    with pytest.raises(ValueError):
        validar_marco_zero(f, "lc_sistemas")
    f.write_text("CREATE DATABASE IF NOT EXISTS lc_sistemas;\nUSE lc_sistemas;\nDROP TABLE IF EXISTS `a`;\n", encoding="utf-8")
    validar_marco_zero(f, "lc_sistemas")


def test_fora_do_marco_zero():
    base = {"cliente": 2}
    assert fora_do_marco_zero({"cliente": 2, "produto": 0}, base) == {}
    assert fora_do_marco_zero({"cliente": 2, "produto": 5}, base) == {"produto": (0, 5)}
    assert fora_do_marco_zero({"cliente": 1}, base) == {"cliente": (2, 1)}
