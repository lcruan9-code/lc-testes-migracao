# test_checa_estoque.py
from checa_estoque import checar_estoque


def tabelas(saldo=2.0, id_mov=100, dif=2.0):
    return {
        "produto": [{"id": 100}],
        "estoque": [{"id_produto": id_mov, "quantidade": 2.0, "operacao": "E"}],
        "estoquesaldo": [{"id_produto": 100, "quantidade": saldo}],
        "ajusteestoque": [{"id_produto": 100, "estoque_desejado": 2.0, "estoque_antigo": 0.0, "diferenca": dif}],
    }


def test_ok():
    assert checar_estoque(tabelas()) == []


def test_saldo_diferente_da_soma():
    assert any("saldo" in p for p in checar_estoque(tabelas(saldo=5.0)))


def test_orfao():
    assert any("orfao" in p for p in checar_estoque(tabelas(id_mov=999)))


def test_diferenca_errada():
    assert any("diferenca" in p for p in checar_estoque(tabelas(dif=9.0)))


def test_sem_tabelas_de_estoque():
    assert checar_estoque({"produto": [{"id": 1}]}) == []


def test_none_nao_quebra():
    t = tabelas()
    t["estoque"][0]["quantidade"] = None
    t["estoquesaldo"][0]["quantidade"] = None
    t["ajusteestoque"][0].update(estoque_antigo=None, diferenca=None, estoque_desejado=None)
    assert checar_estoque(t) == []


def test_saldos_do_mesmo_produto_sao_somados():
    t = tabelas()
    t["estoquesaldo"] = [{"id_produto": 100, "quantidade": 1.0}, {"id_produto": 100, "quantidade": 1.0}]
    assert checar_estoque(t) == []


def test_saldo_negativo_mensagem_propria():
    t = tabelas()
    t["estoque"] = [{"id_produto": 100, "quantidade": 1.0, "operacao": "S"}]
    t["estoquesaldo"] = [{"id_produto": 100, "quantidade": -1.0}]
    t["ajusteestoque"] = []
    r = checar_estoque(t)
    assert len(r) == 1 and "negativo" in r[0]


def test_produto_estoque_divergente_do_saldo():
    t = {"produto": [{"id": 1, "estoque": 5.0}, {"id": 2, "estoque": 0.0}],
         "estoque": [{"id_produto": 1, "quantidade": 3.0, "operacao": "E"}],
         "estoquesaldo": [{"id_produto": 1, "quantidade": 3.0}], "ajusteestoque": []}
    r = checar_estoque(t)
    assert any("produto.estoque diferente do saldo" in m and "produto 1" in m for m in r)


def test_produto_estoque_igual_ao_saldo_nao_acusa():
    t = {"produto": [{"id": 1, "estoque": 3.0}, {"id": 2, "estoque": 0.0}],
         "estoque": [{"id_produto": 1, "quantidade": 3.0, "operacao": "E"}],
         "estoquesaldo": [{"id_produto": 1, "quantidade": 3.0}], "ajusteestoque": []}
    assert checar_estoque(t) == []
