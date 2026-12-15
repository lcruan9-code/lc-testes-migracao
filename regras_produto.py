"""Regras de validacao de produto: R01-R26 espelham a tela (mapa-produto.md);
Q01+ sao qualidade de dados que a tela nao barra mas causam problema ao usuario.

Cada regra e uma funcao (produto, ctx) -> detalhe | None. 'sev': BLOQUEIA = a tela nao deixa salvar;
CONFIRMA = a tela pede confirmacao; ALTA/MEDIA/BAIXA = qualidade.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

Produto = dict
Check = Callable[[Produto, dict], Optional[str]]


@dataclass(frozen=True)
class Regra:
    id: str
    sev: str
    msg_tela: str
    check: Check


from gtin_lc import motivo_recusa as motivo_gtin_lc  # noqa: E402  (regra identica a do LC)


def gtin_ok(s: str) -> bool:
    if not s.isdigit() or len(s) not in (8, 12, 13, 14):
        return False
    d = [int(x) for x in s]
    soma = sum(v * (3 if i % 2 == 0 else 1) for i, v in enumerate(d[:-1][::-1]))
    return (10 - soma % 10) % 10 == d[-1]


def _vazio(v) -> bool:
    return v is None or str(v).strip() == ''


def _zero(v) -> bool:
    return v is None or float(v or 0) == 0


def _fk(tabela: str, campo: str) -> Check:
    return lambda p, c: None if p[campo] in c['ids'][tabela] else f"{campo}={p[campo]} nao existe em {tabela}"


def _data_ruim(v) -> bool:
    return not _vazio(v) and not re.fullmatch(r'\d{4}-\d{2}-\d{2}( .*)?|\d{2}/\d{2}/\d{4}', str(v))


def _promo(p, c):
    ini, fim = p.get('data_promocaoinicial'), p.get('data_promocaofinal')
    if _vazio(ini) or _vazio(fim):
        return None
    return None if (p.get('preco_promocao') or 0) > 0 else 'promocao com datas e sem preco_promocao'


def _margem(p, c):
    if c['cfg'].get('estoque_precificacao_tipo') != 'Margem de lucro':
        return None
    ruins = [k for k in ('margem_ideal', 'margem_lucro', 'margem_lucro2', 'margem_lucro3', 'margem_lucro4') if (p.get(k) or 0) > 100]
    return f"margem > 100%: {ruins}" if ruins else None


def _qtd_min(n: int) -> Check:
    return lambda p, c: (f"qtd_minimapv{n}>0 sem preco_venda{n}" if (p.get(f'qtd_minimapv{n}') or 0) > 0 and _zero(p.get(f'preco_venda{n}')) else None)


def _barras_dup(p, c):
    b = p['codigo_barras']
    return f"barras {b} usado por {c['barras'][b.zfill(15)]} produtos" if b and c['barras'][b.zfill(15)] > 1 else None


def _rms(p, c):
    d = re.sub(r'\D', '', p.get('rms_med') or '')
    return f"RMS com {len(d)} digitos" if d and len(d) < 13 else None


def _saldo(p, c):
    s = c['saldo'].get(p['id'], 0.0)
    return f"estoque {p['estoque']} != soma de estoquesaldo {s}" if abs((p['estoque'] or 0) - s) > 1e-6 else None


def _cest_bebida(p, c):
    ncm = c['ncm'].get(p['id_ncm'], {}).get('codigo', '')
    if c['cfg'].get('bebida_exige_cest') and ncm[:4] in ('2201', '2202', '2203', '2204', '2206', '2208') and p['id_cest'] == 1:
        return f"NCM {ncm} sem CEST"
    return None


# Colunas cujo NULL JA foi visto quebrando a tela (NPE ao abrir o produto). Cresce a cada descoberta.
# Fonte: ProdutoTela.java:4393-4394 (.contains("S") sem checar NULL) + teste na tela (100009, 100015).
NULO_QUEBRA_TELA = {'pode_saneamento_fiscal', 'pode_producao_propria'}


def _nulos(p, c, confirmados: bool):
    """Colunas NULL neste produto, mas NULL em <5% da tabela (o normal da coluna e ter valor)."""
    if confirmados:  # conhecido: NULL quebra a tela em QUALQUER proporcao (ate 100% da tabela)
        ruins = [k for k in NULO_QUEBRA_TELA if p.get(k, 'x') is None]
    else:
        ruins = [k for k, v in p.items() if v is None and c['nulos'].get(k, 1.0) < 0.05 and k not in NULO_QUEBRA_TELA]
    return f"NULL fora do padrao em: {', '.join(ruins)}" if ruins else None


REGRAS: list[Regra] = [
    Regra('R01', 'BLOQUEIA', 'Digite o nome do produto', lambda p, c: 'nome vazio' if _vazio(p['nome']) else None),
    Regra('R02', 'BLOQUEIA', 'Selecione o fabricante', _fk('fabricante', 'id_fabricante')),
    Regra('R03', 'BLOQUEIA', 'Selecione o fornecedor', _fk('fornecedor', 'id_fornecedor')),
    Regra('R04', 'BLOQUEIA', 'Escolha uma categoria', _fk('categoria', 'id_categoria')),
    Regra('R05', 'BLOQUEIA', 'Escolha uma subcategoria', _fk('subcategoria', 'id_subcategoria')),
    Regra('R06', 'BLOQUEIA', 'Codigo de barras (Gtin) invalido',
          lambda p, c: None if (m := motivo_gtin_lc(p['codigo_barras'])) is None else f"GTIN {p['codigo_barras']}: {m}"),
    Regra('R07', 'BLOQUEIA', 'Escolha a origem do produto',
          lambda p, c: None if str(p['origem_produto']) in set('012345678') and p['origem_produto'] != '' else f"origem={p['origem_produto']!r}"),
    Regra('R08', 'BLOQUEIA', 'Escolha o NCM para este produto', _fk('ncm', 'id_ncm')),
    Regra('R09', 'BLOQUEIA', 'Digite uma quantidade valida para a unidade tributavel selecionada',
          lambda p, c: f"unidade tributavel {p['trib_unidadetributavel']!r} com fator {p['trib_fatorunidade']}"
          if (p['trib_unidadetributavel'] is None or not _vazio(p['trib_unidadetributavel'])) and _zero(p['trib_fatorunidade']) else None),  # NULL tambem dispara na tela (100015); '' e ' ' nao
    Regra('R10', 'BLOQUEIA', 'Digite o preco de compra', lambda p, c: 'preco_compra=0' if _zero(p['preco_compra']) else None),
    Regra('R11', 'BLOQUEIA', 'Digite o preco de custo', lambda p, c: 'preco_custo=0' if _zero(p['preco_custo']) else None),
    Regra('R12', 'BLOQUEIA', 'Digite o preco de venda', lambda p, c: 'preco_venda=0' if _zero(p['preco_venda']) else None),
    Regra('R13', 'BLOQUEIA', 'Entre com o preco de venda 2', _qtd_min(2)),
    Regra('R14', 'BLOQUEIA', 'Entre com o preco de venda 3', _qtd_min(3)),
    Regra('R15', 'BLOQUEIA', 'Entre com o preco de venda 4', _qtd_min(4)),
    Regra('R16', 'BLOQUEIA', 'Quantidade de dia de validade invalida', lambda p, c: 'dias de validade vazio' if _vazio(p['qtd_diasvalidade']) else None),
    Regra('R17', 'BLOQUEIA', 'Quantidade da embalagem nao pode ser zero', lambda p, c: 'qtd_embalagem<=0' if (p['qtd_embalagem'] or 0) <= 0 else None),
    Regra('R18', 'BLOQUEIA', 'Data promocao inicial invalida', lambda p, c: f"data={p['data_promocaoinicial']}" if _data_ruim(p['data_promocaoinicial']) else None),
    Regra('R19', 'BLOQUEIA', 'Data promocao final invalida', lambda p, c: f"data={p['data_promocaofinal']}" if _data_ruim(p['data_promocaofinal']) else None),
    Regra('R20', 'BLOQUEIA', 'Entre com preco de promocao', _promo),
    Regra('R21', 'BLOQUEIA', 'Margem maior que 100% (tipo Margem de lucro)', _margem),
    Regra('R23', 'BAIXA', 'Nome repetido (grade): tela so barra ao criar produto novo ou alterar o nome; ATENCAO se for em quase todos',
          lambda p, c: ('nome duplicado' if c['cfg'].get('cadastros_produto_duplicado_nome') == 'NAO' and c['nomes'][p['nome'].strip().upper()] > 1 else None)),
    Regra('R25', 'BLOQUEIA', 'Codigo de barras ja em uso no sistema', _barras_dup),
    Regra('R26', 'BLOQUEIA', 'RMS do medicamento invalido', _rms),
    Regra('R27', 'CONFIRMA', 'Valor do custo maior que preco de venda, deseja prosseguir?',
          lambda p, c: f"custo {p['preco_custo']} > venda {p['preco_venda']}" if (p['preco_custo'] or 0) > (p['preco_venda'] or 0) else None),
    # ---- Qualidade de dados (a tela nao barra) ----
    Regra('Q01', 'ALTA', 'Custo placeholder 0,01',
          lambda p, c: f"custo 0,01; venda {p['preco_venda']}" if p['preco_custo'] == 0.01 else None),
    Regra('Q02', 'ALTA', 'Venda placeholder 0,01',
          lambda p, c: f"venda 0,01; custo {p['preco_custo']}" if p['preco_venda'] == 0.01 else None),
    Regra('Q03', 'ALTA', 'Margem gravada incoerente com custo/venda',
          lambda p, c: f"margem {p['margem_lucro']} vs markup {(p['preco_venda']-p['preco_custo'])/p['preco_custo']*100:.2f}"
          if p['preco_custo'] and abs((p['margem_lucro'] or 0) - (p['preco_venda'] - p['preco_custo']) / p['preco_custo'] * 100) > 1
          and not (p['preco_custo'] > p['preco_venda'] and not p['margem_lucro']) else None),
    Regra('Q04', 'ALTA', 'Estoque do produto diferente do saldo', _saldo),
    Regra('Q05', 'MEDIA', 'NCM generico 00000000',
          lambda p, c: 'NCM 00000000' if c['ncm'].get(p['id_ncm'], {}).get('codigo') == '00000000' else None),
    Regra('Q06', 'MEDIA', 'EAN valido no campo codigo e barras diferente',
          lambda p, c: f"codigo {p['codigo']} / barras {p['codigo_barras'] or '(vazio)'}"
          if p['codigo'] and gtin_ok(p['codigo']) and len(p['codigo']) == 13 and p['codigo'].startswith(('789', '790')) and p['codigo'] != p['codigo_barras'] else None),
    Regra('Q07', 'MEDIA', 'Barras com 8 digitos (nao EAN-13)',
          lambda p, c: f"barras {p['codigo_barras']}" if p['codigo_barras'] and len(p['codigo_barras']) < 12 else None),
    Regra('Q08', 'MEDIA', 'Sem codigo de barras', lambda p, c: 'barras vazio' if _vazio(p['codigo_barras']) else None),
    Regra('Q09', 'MEDIA', 'Codigo duplicado',
          lambda p, c: 'codigo duplicado' if p['codigo'] and c['codigos'][p['codigo']] > 1 else None),
    Regra('Q10', 'MEDIA', 'Unidade/grupo/CST/CFOP inexistentes',
          lambda p, c: next((m for m in (_fk('unidade', 'id_unidade')(p, c), _fk('grupotributacao', 'id_grupotributacao')(p, c),
                                         _fk('cst', 'id_cst')(p, c)) if m), None)),
    Regra('Q11', 'BAIXA', 'Bebida sem CEST (so se bebida_exige_cest=true)', _cest_bebida),
    Regra('Q12', 'BAIXA', 'Grupo tributario com NCM diferente do produto',
          lambda p, c: f"grupo {p['id_grupotributacao']} id_ncm {c['grupos'][p['id_grupotributacao']]['id_ncm']} != produto {p['id_ncm']}"
          if p['id_grupotributacao'] in c['grupos'] and c['grupos'][p['id_grupotributacao']]['id_ncm'] != p['id_ncm'] else None),
    Regra('Q13', 'BAIXA', 'Nome com prefixo numerico NNNN-',
          lambda p, c: 'prefixo numerico' if re.match(r'^\d+-', p['nome'] or '') else None),
    Regra('Q14', 'BAIXA', 'Nome com caractere invalido (encoding)',
          lambda p, c: 'caractere \\ufffd' if '�' in (p['nome'] or '') else None),
    Regra('Q15', 'BAIXA', 'Espacos sobrando no nome',
          lambda p, c: 'espacos' if p['nome'] != ' '.join((p['nome'] or '').split()) else None),
    # Aprendido na tela: coluna NULL em produto cujas colunas quase nunca sao NULL quebra a carga
    # (100009, pode_saneamento_fiscal NULL -> "Erro - SistemaErro no SetProduto: NullPointerException").
    Regra('N01', 'BLOQUEIA', 'Erro - SistemaErro no SetProduto (NullPointerException) ao abrir o produto',
          lambda p, c: _nulos(p, c, True)),
    Regra('N02', 'ALTA', 'NULL fora do padrao da coluna (efeito na tela a confirmar; id_ncm NULL = R08, grupo NULL = vira GRUPO PADRAO)',
          lambda p, c: _nulos(p, c, False)),
    Regra('Q17', 'BAIXA', 'Produto inativo: some da pesquisa da tela (so lista ativos)',
          lambda p, c: 'ativo=0' if str(p.get('ativo')) == '0' else None),
    Regra('Q16', 'BAIXA', 'Produto ativo sem tipo PRODUTO (some das pesquisas)',
          lambda p, c: f"tipo_produto={p['tipo_produto']}" if p['tipo_produto'] != 'PRODUTO' else None),
]
