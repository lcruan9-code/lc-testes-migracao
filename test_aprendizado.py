# test_aprendizado.py
import json

import pytest

import aprender
import inspetor_cliente as insp
import telas
from conhecimento_base import BaseConhecimento, ErroConhecimento, gerar_id


def comp(base, texto=None, filhos=(), **kw):
    c = {"id": kw.pop("id", "x"), "classe": base, "base": base, "visivel": True, "habilitado": True,
         "x": 10, "y": 20, "w": 100, "h": 30, **kw}
    if texto is not None:
        c["texto"] = texto
    if filhos:
        c["filhos"] = list(filhos)
    return c


def arvore(titulo, *filhos, modal=False, base="javax.swing.JFrame"):
    jan = {"indice": 0, "titulo": titulo, "base": base, "classe": base, "modal": modal, "ativa": True,
           "x": 0, "y": 0, "w": 800, "h": 600, "raiz": comp(base, filhos=filhos)}
    return {"ok": True, "janelas": [jan]}


def tela_login():
    return arvore("ACESSO V4.0.0", comp("javax.swing.JLabel", "Login:"), comp("javax.swing.JLabel", "Senha:"),
                  comp("javax.swing.JComboBox", "ADMIN"), comp("javax.swing.JPasswordField", senha=True),
                  comp("javax.swing.JButton", "Entrar"), comp("javax.swing.JButton", "Sair"))


def tela_produto(nome_registro="ACUCAR 1KG"):
    return arvore("PRODUTO / Empresa X  << V4.0.0 >>", comp("javax.swing.JLabel", "Nome:"),
                  comp("javax.swing.JTextField", nome_registro, editavel=True),
                  comp("javax.swing.JButton", "Salvar"), comp("javax.swing.JButton", "Sair"),
                  comp("javax.swing.JTable", colunas=["CODIGO", "NOME"], amostra=[["1", "SEGREDO"]]),
                  base="javax.swing.JDialog")


def dialogo_sucesso():
    return arvore("V4.0.0", comp("javax.swing.JLabel", "Sucesso - ADMIN"),
                  comp("javax.swing.JTextArea", "Produto 123 alterado com sucesso"),
                  comp("javax.swing.JButton", "OK"), modal=True, base="javax.swing.JDialog")


# ---- inspetor_cliente ----
def test_normaliza_acento_caixa_espacos_e_html():
    assert insp.normalizar("  Atenção  -  ADMIN ") == "atencao - admin"
    assert insp.normalizar("<html><b>Salvar</b></html>") == "salvar"


def test_localizar_por_tipo_e_texto_e_ambiguidade():
    a = tela_login()
    j, c = insp.localizar_um(a, {"tipo": "botao", "texto": "entrar"})
    assert c["texto"] == "Entrar" and insp.centro(c) == (60, 35)
    with pytest.raises(insp.ErroInspetor):
        insp.localizar_um(a, {"tipo": "botao"})  # dois botoes: ambiguo, nao adivinha
    assert insp.localizar_um(a, {"tipo": "botao", "indice": 1})[1]["texto"] == "Sair"
    with pytest.raises(insp.ErroInspetor):
        insp.localizar_um(a, {"tipo": "botao", "texto": "Inexistente"})


def test_seletor_por_janela():
    assert insp.localizar(tela_produto(), {"tipo": "botao", "texto": "Sair", "janela": "produto"})
    assert not insp.localizar(tela_produto(), {"tipo": "botao", "texto": "Sair", "janela": "cliente"})


# ---- telas ----
def test_titulo_padrao_tira_empresa_e_versao():
    assert telas.titulo_padrao("PRODUTO / Empresa X  << V4.0.0 >>") == "produto"
    assert telas.titulo_padrao("ACESSO V4.0.0") == "acesso"
    assert telas.titulo_padrao("Empresa X  << V4.0.0 >>3011/2026") == ""


def test_assinatura_e_descricao_nao_carregam_dados_de_registro():
    jan = telas.janela_alvo(tela_produto("PRODUTO SIGILOSO"))
    ass = telas.assinatura(jan)
    comps = telas.descrever_componentes(jan)
    texto = json.dumps([ass, comps], ensure_ascii=False)
    assert "SIGILOSO" not in texto and "SEGREDO" not in texto and "Empresa X" not in texto
    assert "botao:salvar" in ass["chaves"] and "rotulo:nome:" in ass["chaves"]
    assert any(c.get("entrada") and c["tipo"] == "campo" for c in comps)


def test_mesma_tela_com_dados_diferentes_e_identificada():
    t = {"id": "tela-1", "assinatura": telas.assinatura(telas.janela_alvo(tela_produto("A")))}
    achada, nota = telas.identificar(telas.assinatura(telas.janela_alvo(tela_produto("B"))), [t])
    assert achada is t and nota == 1.0
    assert telas.identificar(telas.assinatura(telas.janela_alvo(tela_login())), [t])[0] is None


def test_dialogo_e_mensagem_sem_digitos():
    d = telas.dialogo(telas.janela_alvo(dialogo_sucesso()))
    assert d["categoria"] == "Sucesso" and d["botoes"] == ["OK"]
    assert telas.mensagem_sem_dados(d["mensagem"]) == "Produto ### alterado com sucesso"


# ---- conhecimento_base ----
def test_observacao_isolada_nao_valida_e_promocao_exige_sessoes(tmp_path):
    b = BaseConhecimento(tmp_path)
    b.observar("telas", "t1", {"nome": "x"}, "s1", "teste")
    assert b.obter("telas", "t1")["estado"] == "DESCOBERTO"
    with pytest.raises(ErroConhecimento):
        b.aprovar("telas", "t1", "rev")
    b.observar("telas", "t1", {"nome": "x"}, "s1", "teste")
    assert b.obter("telas", "t1")["estado"] == "EM_VALIDACAO"
    b.observar("telas", "t1", {"nome": "x"}, "s1", "teste")
    with pytest.raises(ErroConhecimento, match="sessao"):
        b.aprovar("telas", "t1", "rev")  # 3 observacoes, mas numa sessao so
    b.observar("telas", "t1", {"nome": "x"}, "s2", "teste")
    assert b.aprovar("telas", "t1", "rev")["estado"] == "VALIDADO"


def test_divergencia_bloqueia_validacao_e_nao_sobrescreve(tmp_path):
    b = BaseConhecimento(tmp_path)
    for s in ("s1", "s2", "s3"):
        b.observar("acoes", "a1", {"resultado": "tela-A"}, s, "t", comparar=("resultado",))
    b.observar("acoes", "a1", {"resultado": "tela-B"}, "s4", "t", comparar=("resultado",))
    item = b.obter("acoes", "a1")
    assert item["resultado"] == "tela-A" and len(item["divergencias"]) == 1
    with pytest.raises(ErroConhecimento, match="divergencia"):
        b.aprovar("acoes", "a1", "rev")


def test_persiste_e_recarrega_apos_reinicio(tmp_path):
    b = BaseConhecimento(tmp_path)
    b.observar("telas", "t1", {"nome": "x"}, "s1", "teste", evidencia="e1.json")
    nova = BaseConhecimento(tmp_path).carregar()  # "reinicio": outro objeto lendo o disco
    assert nova.obter("telas", "t1")["evidencias"] == ["e1.json"]
    hist = (tmp_path / "historico" / "aprendizado.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(hist[0])["evento"] == "descoberto"


def test_rejeitar_marca_obsoleto(tmp_path):
    b = BaseConhecimento(tmp_path)
    b.observar("telas", "t1", {"nome": "x"}, "s1", "teste")
    assert b.rejeitar("telas", "t1", "rev", "nao corresponde")["estado"] == "OBSOLETO"


def test_gerar_id_estavel():
    assert gerar_id("tela", {"a": 1, "b": 2}) == gerar_id("tela", {"b": 2, "a": 1})


# ---- aprender ----
def test_transicao_registra_origem_acao_e_destino(tmp_path):
    b = BaseConhecimento(tmp_path)
    passo = {"acao": "clicar", "seletor": {"tipo": "botao", "texto": "Salvar"}, "descricao": "Salvar produto"}
    a = aprender.registrar_transicao(b, tela_produto(), passo, dialogo_sucesso(), "s1", None, None)
    assert a["estado"] == "DESCOBERTO" and a["resultado"]["classificacao"] == "SUCESSO"
    assert b.obter("telas", a["tela_origem"])["nome"] == "produto"
    assert "123" not in json.dumps(b.todos("dialogos"))  # digitos da mensagem nao vao para a base
    a2 = aprender.registrar_transicao(b, tela_produto("outro"), passo, dialogo_sucesso(), "s2", None, None)
    assert a2["id"] == a["id"] and a2["observacoes"] == 2 and a2["estado"] == "EM_VALIDACAO"


def test_montar_job_inspeciona_antes_e_depois_de_cada_passo():
    plano = {"id": "p", "login": False, "passos": [
        {"acao": "clicar", "seletor": {"tipo": "botao", "texto": "Produto"}, "espera": 3}]}
    job = aprender.montar_job(plano, "j1")
    nomes = [e["nome"] for e in job["etapas"]]
    assert nomes == ["abrir LC", "foco", "inicial", "passo 1", "fechar LC"]
    acoes = job["etapas"][3]["acoes"]
    assert acoes[0]["action"] == "clicar_elemento" and acoes[-1]["action"] == "inspecionar"
    with pytest.raises(ValueError):
        aprender.montar_job({"id": "p", "passos": [{"acao": "apagar", "seletor": {}}]}, "j2")


def test_processar_resultado_do_agente(tmp_path):
    pasta = tmp_path / "job"
    pasta.mkdir()
    plano = {"id": "p", "login": False, "passos": [{"acao": "clicar", "seletor": {"tipo": "botao", "texto": "Entrar"}}]}
    (pasta / "job.json").write_text(json.dumps(aprender.montar_job(plano, "j1")), encoding="utf-8")
    (pasta / "01_arvore.json").write_text(json.dumps(tela_login()), encoding="utf-8")
    (pasta / "02_arvore.json").write_text(json.dumps(tela_produto()), encoding="utf-8")
    (pasta / "resultado.json").write_text(json.dumps({"id": "j1", "ok": True, "etapas": [
        {"nome": "inicial", "ok": True, "imagens": ["01_arvore.json"]},
        {"nome": "passo 1", "ok": True, "imagens": ["02_arvore.json"]}]}), encoding="utf-8")
    b = BaseConhecimento(tmp_path / "base")
    r = aprender.processar(pasta, b)
    assert len(r["transicoes"]) == 1 and not r["excecoes"]
    assert {t["nome"] for t in b.todos("telas")} == {"acesso", "produto"}


def test_mesmo_estado_entre_passos_conta_uma_vez(tmp_path):
    b = BaseConhecimento(tmp_path)
    vistos = {}
    meio = tela_produto()
    p = {"acao": "clicar", "seletor": {"tipo": "botao", "texto": "X"}}
    aprender.registrar_transicao(b, tela_login(), p, meio, "s1", None, None, vistos)
    aprender.registrar_transicao(b, meio, p, tela_login(), "s1", None, None, vistos)
    prod = [t for t in b.todos("telas") if t["nome"] == "produto"][0]
    assert prod["observacoes"] == 1 and prod["estado"] == "DESCOBERTO"


def test_nomear_nao_muda_estado(tmp_path):
    b = BaseConhecimento(tmp_path)
    b.observar("telas", "t1", {"nome": "sem titulo"}, "s1", "t")
    assert b.nomear("telas", "t1", "principal", "rev")["estado"] == "DESCOBERTO"
    assert BaseConhecimento(tmp_path).carregar().obter("telas", "t1")["nome"] == "principal"


def tela_produto_aba(aba_sel, nome_registro="X"):
    a = tela_produto(nome_registro)
    a["janelas"][0]["raiz"]["filhos"].append(
        comp("javax.swing.JTabbedPane", abas=[{"texto": "Pesquisar"}, {"texto": "Precos"}], aba_selecionada=aba_sel))
    if aba_sel == 1:
        a["janelas"][0]["raiz"]["filhos"].append(comp("javax.swing.JLabel", "Preco Venda:"))
    return a


def test_aba_diferente_e_estado_da_mesma_tela(tmp_path):
    b = BaseConhecimento(tmp_path)
    p = {"acao": "clicar_aba", "aba": "Precos"}
    a = aprender.registrar_transicao(b, tela_produto_aba(0), p, tela_produto_aba(1), "s1", None, None, {})
    assert len(b.todos("telas")) == 1
    tela = b.todos("telas")[0]
    assert a["resultado"]["id"] == tela["id"] and a["resultado"]["estado"] != a["estado_origem"]
    assert sorted(e["abas"][0] for e in tela["estados"].values()) == ["Pesquisar", "Precos"]


def test_parametros_substituidos_no_job_e_placeholder_na_base(tmp_path):
    plano = {"id": "p", "login": False, "passos": [
        {"acao": "digitar", "seletor": {"rotulo": "Codigo:"}, "texto": "{produto_id}"},
        {"acao": "tecla", "tecla": "Return"}]}
    job = aprender.montar_job(plano, "j", {"produto_id": 42})
    assert job["etapas"][3]["acoes"][0] == {"action": "digitar_em", "seletor": {"rotulo": "Codigo:"}, "texto": "42"}
    assert job["etapas"][4]["acoes"][0] == {"action": "key", "text": "Return"}
    with pytest.raises(ValueError, match="sem valor"):
        aprender.montar_job(plano, "j", {})
    b = BaseConhecimento(tmp_path)
    a = aprender.registrar_transicao(b, tela_produto(), plano["passos"][0], tela_produto(), "s1", None, None, {})
    assert a["acao"]["texto"] == "{produto_id}"


def test_acao_dependente_de_dados_guarda_variantes_sem_divergencia(tmp_path):
    b = BaseConhecimento(tmp_path)
    p = {"acao": "clicar", "seletor": {"tipo": "botao", "texto": "Salvar"}, "depende_de_dados": True}
    atencao = arvore("V4.0.0", comp("javax.swing.JLabel", "Atenção - ADMIN"), comp("javax.swing.JTextArea", "Gtin inválido"),
                     comp("javax.swing.JButton", "OK"), modal=True, base="javax.swing.JDialog")
    aprender.registrar_transicao(b, tela_produto(), p, dialogo_sucesso(), "s1", None, None, {})
    a = aprender.registrar_transicao(b, tela_produto(), p, atencao, "s2", None, None, {})
    assert not a["divergencias"] and "resultado" not in a
    assert sorted(v["resultado"]["classificacao"] for v in a["variantes"].values()) == ["SUCESSO", "VALIDACAO_BLOQUEADA"]


def test_previsao_errada_vira_divergencia(tmp_path):
    b = BaseConhecimento(tmp_path)
    regra = {"regra": "R06", "descricao": "gtin"}
    for s in ("s1", "s2", "s3"):
        aprender.registrar_previsao(b, regra, s, None, True, True)
    item = aprender.registrar_previsao(b, regra, "s4", None, True, False)
    assert item["acerto"] is True and len(item["divergencias"]) == 1


def test_decisoes_sobrevivem_a_reconstrucao(tmp_path):
    b = BaseConhecimento(tmp_path)
    for s in ("s1", "s2", "s3"):
        b.observar("telas", "t1", {"nome": "sem titulo"}, s, "t")
    b.nomear("telas", "t1", "principal", "rev")
    b.aprovar("telas", "t1", "rev")
    nova = BaseConhecimento(tmp_path)  # base "reconstruida": itens refeitos do zero
    for s in ("s1", "s2", "s3"):
        nova.observar("telas", "t1", {"nome": "sem titulo"}, s, "t")
    assert nova.reaplicar_decisoes() == []
    t = nova.obter("telas", "t1")
    assert t["nome"] == "principal" and t["estado"] == "VALIDADO"
