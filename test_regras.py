"""Testes das regras (pytest). Garantem que a regra que o usuario encontrou na tela (R09) nunca fique de fora."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from regras_produto import REGRAS, gtin_ok  # noqa: E402
from run_suite import avaliar  # noqa: E402

CFG = {'cadastros_produto_duplicado_nome': 'NAO', 'estoque_precificacao_tipo': 'Mark-up'}


def produto(**kw):
    base = dict(id=1, nome='X', codigo='1', codigo_barras='7894900027013', id_fabricante=1, id_fornecedor=1,
                id_categoria=1, id_subcategoria=1, origem_produto='0', id_ncm=1, id_unidade=1, id_grupotributacao=1,
                id_cst=1, id_cest=1, tipo_produto='PRODUTO', trib_unidadetributavel='UN', trib_fatorunidade=1.0,
                preco_compra=1.0, preco_custo=1.0, preco_venda=2.0, margem_lucro=100.0, margem_ideal=0, qtd_embalagem=1.0,
                qtd_diasvalidade='0', estoque=0.0, rms_med='', data_promocaoinicial=None, data_promocaofinal=None,
                preco_promocao=0, margem_lucro2=0, margem_lucro3=0, margem_lucro4=0)
    return {**base, **kw}


def tabelas(*prods):
    ids = lambda: [{'id': 1}]  # noqa: E731
    return {'produto': list(prods), 'fabricante': ids(), 'fornecedor': ids(), 'categoria': ids(), 'subcategoria': ids(),
            'unidade': ids(), 'cst': ids(), 'ncm': [{'id': 1, 'codigo': '22021000'}],
            'grupotributacao': [{'id': 1, 'id_ncm': 1}], 'estoquesaldo': []}


def regras_de(p):
    return {a[1] for a in avaliar(tabelas(p), CFG)}


def test_produto_valido_nao_dispara_bloqueio():
    assert not {r for r in regras_de(produto()) if r.startswith('R')}


def test_r09_fator_zero_bloqueia():
    assert 'R09' in regras_de(produto(trib_fatorunidade=0.0))


def test_r09_sem_unidade_tributavel_nao_bloqueia():
    assert 'R09' not in regras_de(produto(trib_unidadetributavel='', trib_fatorunidade=0.0))


def test_r27_custo_maior_que_venda_pede_confirmacao():
    assert 'R27' in regras_de(produto(preco_custo=5.0))


def test_gtin():
    assert gtin_ok('7894900027013') and not gtin_ok('7894900027014') and not gtin_ok('123')


def test_toda_regra_da_tela_tem_id_unico():
    ids = [r.id for r in REGRAS]
    assert len(ids) == len(set(ids))


def test_n01_nulo_conhecido_quebra_carga():
    normais = [produto(id=i, pode_saneamento_fiscal='S') for i in range(2, 40)]
    ruim = produto(id=1, pode_saneamento_fiscal=None)
    achados = avaliar(tabelas(ruim, *normais), CFG)
    assert any(a[1] == 'N01' and a[2] == 1 for a in achados)
    assert not any(a[1] == 'N01' and a[2] != 1 for a in achados)


def test_n01_dispara_mesmo_quando_toda_a_tabela_e_nula():
    prods = [produto(id=i, pode_producao_propria=None) for i in range(1, 30)]
    assert {a[2] for a in avaliar(tabelas(*prods), CFG) if a[1] == 'N01'} == set(range(1, 30))


def test_r09_unidade_tributavel_null_dispara_mas_vazio_nao():
    assert 'R09' in regras_de(produto(trib_unidadetributavel=None, trib_fatorunidade=None))
    assert 'R09' not in regras_de(produto(trib_unidadetributavel='', trib_fatorunidade=0.0))
