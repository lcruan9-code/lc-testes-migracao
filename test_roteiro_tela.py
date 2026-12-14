# test_roteiro_tela.py
from roteiro_tela import carregar_roteiro, gerar_casos, representantes

ROT = carregar_roteiro()


def test_sem_receber_no_dump_nao_gera_receber():
    casos = gerar_casos(["produto", "fornecedor", "ncm"], [], {"produto": 100000, "fornecedor": 1}, ROT)
    assert {c["tela"] for c in casos} == {"produto", "fornecedor"}


def test_um_caso_base_por_tabela_com_tela():
    casos = gerar_casos(["produto", "fornecedor", "receber"], [], {"produto": 100000, "fornecedor": 1, "receber": 1}, ROT)
    assert [c["caso"] for c in casos].count("base") == 3


def test_assinaturas_do_plano_viram_casos_de_produto():
    plano = [
        {"regras_esperadas": ["R10", "R11", "R12"], "produto_representante": 100610, "qtd_produtos": 1},
        {"regras_esperadas": ["R23"], "produto_representante": 100000, "qtd_produtos": 9},
    ]
    casos = gerar_casos(["produto"], plano, {"produto": 100000}, ROT)
    nomes = [c["caso"] for c in casos]
    assert "base" in nomes and "assinatura:R10+R11+R12" in nomes
    # o representante igual ao caso base nao duplica
    assert "assinatura:R23" not in nomes


def test_id_substituido_nas_acoes():
    casos = gerar_casos(["produto"], [], {"produto": 100015}, ROT)
    textos = [a.get("text") for a in casos[0]["acoes"]]
    assert "100015" in textos and not any("{id}" in str(t) for t in textos)


def test_representantes():
    t = {"produto": [{"id": 5}, {"id": 3}], "ncm": [{"id": 1}]}
    assert representantes(t) == {"produto": 3}


def test_tabela_vazia_com_tela_que_salva_nao_gera_caso():
    casos = gerar_casos(["produto", "receber"], [], {"receber": 1}, ROT)
    assert {c["tela"] for c in casos} == {"receber"}


def test_tabela_vazia_vai_para_sem_teste():
    from rodar_migracao import montar_info_estatica
    info = montar_info_estatica("d.sql", ["produto", "receber"], {"produto": 0, "receber": 1}, {}, "bk", [], [])
    assert ("produto", "tabela vazia") in info["sem_teste"]
    assert "receber" not in dict(info["sem_teste"])
