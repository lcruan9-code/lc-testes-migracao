import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from regras_cadastros import cnpj_ok, cpf_ok, data_ok  # noqa: E402


def test_cpf():
    assert cpf_ok('52998224725') and not cpf_ok('52998224726') and not cpf_ok('11111111111') and not cpf_ok('123')


def test_cnpj():
    assert cnpj_ok('11222333000181') and not cnpj_ok('11222333000180') and not cnpj_ok('00000000000000')


def test_data():
    assert data_ok(None) and data_ok('2022-06-03') and data_ok('03/06/2022') and not data_ok('2022-13-40')
