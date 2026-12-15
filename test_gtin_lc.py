# test_gtin_lc.py
import gtin_lc
from regras_produto import REGRAS


def com_digito(base: str) -> str:
    """Completa `base` com o digito verificador GS1 correto."""
    for d in "0123456789":
        if gtin_lc.digito_ok(base + d):
            return base + d
    raise AssertionError


def test_vazio_e_aceito():
    assert gtin_lc.motivo_recusa("") is None and gtin_lc.motivo_recusa(None) is None and gtin_lc.motivo_recusa("  ") is None


def test_prefixos_observados_na_tela():
    # resultados reais da tela (2026-12-15): 601/629/476/784/201/700(UPC)/789(EAN-8) salvam; 617/683/690 nao
    for ok in ("601", "629", "476", "784", "201", "789", "694"):
        assert gtin_lc.motivo_recusa(com_digito(ok + "000000000")) is None, ok
    for ruim in ("617", "683", "690", "693", "001"):
        assert "prefixo" in gtin_lc.motivo_recusa(com_digito(ruim + "000000000")), ruim
    assert gtin_lc.motivo_recusa(com_digito("70008350423")) is None  # UPC 12 digitos
    assert gtin_lc.motivo_recusa(com_digito("7892423")) is None  # EAN-8


def test_formato_tamanho_e_digito():
    assert "numerico" in gtin_lc.motivo_recusa("789 123")
    assert "tamanho" in gtin_lc.motivo_recusa(com_digito("7891234567"))
    bom = com_digito("789123456789")
    errado = bom[:-1] + str((int(bom[-1]) + 1) % 10)
    assert "digito" in gtin_lc.motivo_recusa(errado)


def test_r06_usa_a_regra_do_lc():
    r06 = [r for r in REGRAS if r.id == "R06"][0]
    assert r06.check({"codigo_barras": com_digito("617000000000")}, {}) is not None
    assert r06.check({"codigo_barras": com_digito("789000000000")}, {}) is None
    assert r06.check({"codigo_barras": ""}, {}) is None
