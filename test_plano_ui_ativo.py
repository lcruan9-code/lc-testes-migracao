from run_suite import plano_ui


def test_plano_prefere_produto_ativo():
    achados = [("BLOQUEIA", "R10", 1, "a", "m", ""), ("BLOQUEIA", "R10", 2, "b", "m", "")]
    assert plano_ui(achados, frozenset({1}))[0]["produto_representante"] == 2
    assert plano_ui(achados)[0]["produto_representante"] == 1
