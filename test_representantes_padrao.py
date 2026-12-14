from roteiro_tela import representantes


def test_representantes_pulam_cadastros_padrao():
    t = {"cliente": [{"id": 1}, {"id": 2}, {"id": 7}], "fornecedor": [{"id": 1}, {"id": 2}, {"id": 3}], "produto": [{"id": 100000}]}
    assert representantes(t) == {"cliente": 7, "fornecedor": 3, "produto": 100000}


def test_so_cadastros_padrao_nao_gera_representante():
    assert "cliente" not in representantes({"cliente": [{"id": 1}, {"id": 2}]})


def test_representante_prefere_ativo():
    t = {"produto": [{"id": 5, "ativo": "0"}, {"id": 9, "ativo": "1"}]}
    assert representantes(t) == {"produto": 9}
    assert representantes({"produto": [{"id": 5, "ativo": "0"}]}) == {"produto": 5}


def test_grupo_tributacao_pula_o_padrao_1():
    assert representantes({"grupotributacao": [{"id": 1}, {"id": 2}]}) == {"grupotributacao": 2}


def test_gera_casos_para_categoria_subcategoria_e_grupo():
    from roteiro_tela import carregar_roteiro, gerar_casos
    reps = {"categoria": 1, "subcategoria": 1, "grupotributacao": 2}
    casos = gerar_casos(["categoria", "subcategoria", "grupotributacao"], [], reps, carregar_roteiro())
    assert [(c["tela"], c["id"]) for c in casos] == [("categoria", 1), ("subcategoria", 1), ("grupotributacao", 2)]
    assert any(a.get("text") == "2" for a in casos[2]["acoes"])


def test_chaves_de_busca_usam_codigo_para_cest_e_ncm():
    from roteiro_tela import chaves_de_busca
    t = {"cest": [{"id": 1, "cest": "0000000"}, {"id": 5, "cest": "1709100"}], "ncm": [{"id": 1, "codigo": "00000000"}, {"id": 9, "codigo": "76020000"}]}
    reps = {"cest": 5, "ncm": 9}
    assert chaves_de_busca(t, reps) == {"cest": "1709100", "ncm": "76020000"}


def test_regra_cest_sem_descricao_bloqueia_exceto_padrao():
    from regras_cadastros import REGRAS_CEST
    k = REGRAS_CEST[0]
    assert k.check({"id": 5, "descricao": ""}, {}) and k.check({"id": 5, "descricao": None}, {})
    assert k.check({"id": 1, "descricao": ""}, {}) is None
    assert k.check({"id": 5, "descricao": "X"}, {}) is None
