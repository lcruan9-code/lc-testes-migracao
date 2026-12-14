"""Regras de Cliente (C*, espelham as 21 validacoes de mapa-cliente.md), Fornecedor (F*) e Contas a Receber (T*).
F* e T* sao qualidade de dados (telas ainda nao mapeadas); suba para 'BLOQUEIA' quando confirmar na tela."""
from __future__ import annotations

import re
from datetime import datetime

from regras_produto import Regra


def so_digitos(s) -> str:
    return re.sub(r'\D', '', s or '')


def cpf_ok(d: str) -> bool:
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (s * 10 % 11) % 10 != int(d[n]):
            return False
    return True


def cnpj_ok(d: str) -> bool:
    if len(d) != 14 or d == d[0] * 14:
        return False
    for n, pesos in ((12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]), (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])):
        r = sum(int(d[i]) * pesos[i] for i in range(n)) % 11
        if int(d[n]) != (0 if r < 2 else 11 - r):
            return False
    return True


def data_ok(v) -> bool:
    if v is None or str(v).strip() in ('', '/  /', '  /  /'):
        return True
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y'):
        try:
            datetime.strptime(str(v)[:19 if ' ' in str(v) else 10], fmt)
            return True
        except ValueError:
            pass
    return False


def _datas(*campos: str, nome: str):
    return lambda r, c: next((f"{k}={r.get(k)!r}" for k in campos if not data_ok(r.get(k))), None)


def _doc_cliente(r, c):
    d, t = so_digitos(r['cpf_cnpj']), r['tipo']
    if r['id'] <= 2:  # ids 1/2 sao reservados (CLIENTE FINAL / SAIDAS)
        return None
    if t == 'F' and not cpf_ok(d):
        return f"CPF invalido: {r['cpf_cnpj']!r}"
    if t == 'J' and not cnpj_ok(d):
        return f"CNPJ invalido: {r['cpf_cnpj']!r}"
    return None


def _dup_doc(r, c):
    d = so_digitos(r['cpf_cnpj'])
    if r['id'] <= 2 or not d or c['docs'][d] <= 1:
        return None
    flag = 'cadastros_cliente_duplicado_cpf' if r['tipo'] == 'F' else 'cadastros_cliente_duplicado_cnpj'
    return f"documento {d} em {c['docs'][d]} clientes" if c['cfg'].get(flag) == 'NAO' else None


def _ie(r, c):
    ie, ind = (r.get('ie') or ''), str(r.get('ie_indicador'))
    if ind == '1' and not ie:
        return 'Contribuinte ICMS sem IE'
    if ind == '2' and ie.strip():
        return 'Isento com IE preenchida'
    if r['tipo'] == 'E' and (ind != '9' or ie.strip()):
        return 'Estrangeiro deve ser ind. 9 e sem IE'
    return None


def _cpf_opc(campo: str):
    return lambda r, c: (f"{campo}={r[campo]!r}" if so_digitos(r.get(campo)) and not cpf_ok(so_digitos(r[campo])) else None)


# Colunas que a tela le com .equals/.contains sem checar NULL (mapa-cliente.md, ponto 7). Cresce ao confirmar na tela.
NULO_QUEBRA_CLIENTE = {'pode_aprazo', 'pode_cartacobranca'}

REGRAS_CLIENTE: list[Regra] = [
    Regra('C01', 'BLOQUEIA', 'Entre com nome do cliente', lambda r, c: 'nome vazio' if not (r['nome'] or '').strip() else None),
    Regra('C02', 'BLOQUEIA', 'Entre com a razao social do cliente',
          lambda r, c: 'CNPJ sem razao social' if r['tipo'] == 'J' and not (r['razao_social'] or '').strip() else None),
    Regra('C03', 'BLOQUEIA', 'Regra de inscricao estadual (obrigatoria/isento/estrangeiro)', _ie),
    Regra('C07', 'BLOQUEIA', 'Data de emissao RG invalida', _datas('emissao', nome='rg')),
    Regra('C08', 'BLOQUEIA', 'Selecione o pais', lambda r, c: None if r['id_pais'] in c['ids']['pais'] or not c['ids']['pais'] else f"id_pais={r['id_pais']} inexistente"),
    Regra('C09', 'BLOQUEIA', 'Data de nascimento invalida (ADICIONAIS)', _datas('nascimento_adi', nome='nasc')),
    Regra('C10', 'BLOQUEIA', 'Data de admissao invalida (EMPRESA)', _datas('admissao_emp', nome='adm')),
    Regra('C11', 'BLOQUEIA', 'Datas invalidas (CONJUGE)', _datas('nascimento_conj', 'admissao_conj', nome='conj')),
    Regra('C13', 'BLOQUEIA', 'Datas invalidas (AVALISTA)', _datas('avalista_nascimento', 'avalista_admissao', nome='aval')),
    Regra('C15', 'BLOQUEIA', 'CPF invalido (CONJUGE)', _cpf_opc('cpf_conj')),
    Regra('C16', 'BLOQUEIA', 'CPF invalido (AVALISTA)', _cpf_opc('avalista_cpf')),
    Regra('C17', 'BLOQUEIA', 'Entre com CPF/CNPJ do cliente',
          lambda r, c: 'documento vazio' if r['id'] > 2 and not so_digitos(r['cpf_cnpj']) and (r['tipo'] == 'J' or c['cfg'].get('cadastros_cliente_obrigatorio_cpf') == 'SIM') else None),
    Regra('C19', 'BLOQUEIA', 'CPF/CNPJ invalido', _doc_cliente),
    Regra('C21', 'BLOQUEIA', 'CPF/CNPJ ja em uso (duplicidade)', _dup_doc),
    Regra('C30', 'BLOQUEIA', 'Erro ao abrir o cliente (NullPointerException)',
          lambda r, c: f"NULL em {[k for k in NULO_QUEBRA_CLIENTE if r.get(k, 'x') is None]}" if any(r.get(k, 'x') is None for k in NULO_QUEBRA_CLIENTE) else None),
    Regra('C31', 'ALTA', 'Tipo (F/J/E) incoerente com o tamanho do documento',
          lambda r, c: f"tipo {r['tipo']} doc {len(so_digitos(r['cpf_cnpj']))} digitos" if r['id'] > 2 and ((r['tipo'] == 'F' and len(so_digitos(r['cpf_cnpj'])) != 11) or (r['tipo'] == 'J' and len(so_digitos(r['cpf_cnpj'])) != 14)) else None),
    Regra('C32', 'MEDIA', 'Cidade/estado nao informados (0)',
          lambda r, c: 'sem cidade/estado' if not r['id_cidade'] or not r['id_estado'] else None),
    Regra('C33', 'BAIXA', 'Texto com encoding quebrado / espacos sobrando',
          lambda r, c: 'encoding' if any('�' in (r.get(k) or '') for k in ('nome', 'endereco', 'bairro', 'razao_social')) else None),
]

REGRAS_FORNECEDOR: list[Regra] = [
    Regra('F01', 'ALTA', 'Fornecedor sem nome', lambda r, c: 'nome vazio' if not (r['nome'] or '').strip() else None),
    Regra('F02', 'ALTA', 'CNPJ/CPF invalido',
          lambda r, c: None if r['id'] <= 2 or cnpj_ok(so_digitos(r['cnpj_cpf'])) or cpf_ok(so_digitos(r['cnpj_cpf'])) else f"documento {r['cnpj_cpf']!r}"),
    Regra('F03', 'MEDIA', 'CNPJ/CPF duplicado',
          lambda r, c: f"doc em {c['docs_f'][so_digitos(r['cnpj_cpf'])]} fornecedores" if r['id'] > 2 and c['docs_f'][so_digitos(r['cnpj_cpf'])] > 1 else None),
    Regra('F04', 'MEDIA', 'Cidade/estado nao informados', lambda r, c: 'sem cidade/estado' if not r['id_cidade'] or not r['id_estado'] else None),
    Regra('F05', 'BLOQUEIA', 'Tipo de fornecedor vazio ou "SEL": tela barra ao salvar (ids 1/2 = cadastros padrao, ignorados)',
          lambda r, c: f"tipo_fornecedor={r.get('tipo_fornecedor')!r}" if r['id'] > 2 and (r.get('tipo_fornecedor') or '').strip().upper() in ('', 'SEL') else None),
]

REGRAS_RECEBER: list[Regra] = [
    Regra('T01', 'ALTA', 'Conta a receber de cliente inexistente', lambda r, c: None if r['id_cliente'] in c['ids']['cliente'] else f"id_cliente={r['id_cliente']}"),
    Regra('T02', 'ALTA', 'Valor original <= 0', lambda r, c: f"valor_original={r['valor_original']}" if (r['valor_original'] or 0) <= 0 else None),
    Regra('T03', 'ALTA', 'Data de vencimento invalida/vazia', lambda r, c: f"vencimento={r['vencimento']!r}" if not r['vencimento'] or not data_ok(r['vencimento']) else None),
    # 'CA' = titulo em aberto (confirmado na tela: os 511 aparecem em Contas a Receber com valor a receber).
    Regra('T04', 'MEDIA', 'Titulo em aberto (CA) com recebimento registrado',
          lambda r, c: 'status CA com data_rec/valor_rec' if r['status'] == 'CA' and (r['data_rec'] or (r['valor_rec'] or 0) > 0) else None),
    Regra('T05', 'BAIXA', 'Status fora do conjunto conhecido (CA)',
          lambda r, c: f"status={r['status']!r}" if r['status'] != 'CA' else None),
    Regra('T07', 'BAIXA', 'Vencimento anterior a emissao',
          lambda r, c: f"venc {r['vencimento']} < emissao {str(r['emissao'])[:10]}" if r['vencimento'] and r['emissao'] and str(r['vencimento'])[:10] < str(r['emissao'])[:10] else None),
    Regra('T08', 'BAIXA', 'Parcela fora do formato n/m', lambda r, c: f"parcela={r['parcela']!r}" if not re.fullmatch(r'\d+/\d+', r['parcela'] or '') else None),
]


# CEST/NCM: id 1 e o padrao do LC (com descricao); os demais vem da migracao.
REGRAS_CEST: list[Regra] = [
    Regra('K01', 'BLOQUEIA', 'Preencha a descricao (tela de CEST barra o salvar)',
          lambda r, c: 'descricao vazia' if r['id'] > 1 and not (r.get('descricao') or '').strip() else None),
]

REGRAS_NCM: list[Regra] = [
    Regra('K02', 'BAIXA', 'NCM sem descricao/vigencia (a tela salva normalmente)',
          lambda r, c: 'descricao e vigencia vazias' if r['id'] > 1 and not (r.get('descricao') or '').strip() and not r.get('vigenciainicio') else None),
]
