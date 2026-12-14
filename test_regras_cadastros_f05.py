from regras_cadastros import REGRAS_FORNECEDOR


def _f05():
    return next(r for r in REGRAS_FORNECEDOR if r.id == "F05")


def test_f05_barra_sel_e_vazio():
    f = _f05()
    assert f.check({"id": 9, "tipo_fornecedor": "SEL"}, {})
    assert f.check({"id": 9, "tipo_fornecedor": None}, {})
    assert f.check({"id": 9, "tipo_fornecedor": " "}, {})


def test_f05_aceita_outros():
    assert _f05().check({"id": 9, "tipo_fornecedor": "Outros"}, {}) is None


def test_f05_ignora_fornecedores_padrao():
    assert _f05().check({"id": 1, "tipo_fornecedor": "SEL"}, {}) is None
    assert _f05().check({"id": 2, "tipo_fornecedor": "SEL"}, {}) is None
