import json
from pathlib import Path

import pytest

import agente_tela as ag
import enviar_tela as en


class Falso:
    def __init__(self, tela=(2912, 1638)):
        self._tela, self.log = tela, []

    def tela(self): return self._tela
    def mover(self, x, y): self.log.append(("mover", x, y))
    def clicar(self, x, y, vezes=1, botao="left"): self.log.append(("clicar", x, y, vezes, botao))
    def digitar(self, t): self.log.append(("digitar", t))
    def tecla(self, t): self.log.append(("tecla", tuple(t)))
    def rolar(self, x, y, c): self.log.append(("rolar", x, y, c))
    def foto(self, reg, caminho):
        self.log.append(("foto", reg)); Path(caminho).write_bytes(b"png")


def test_traduz_teclas():
    assert ag.traduzir_tecla("Return") == ["enter"]
    assert ag.traduzir_tecla("ctrl+A") == ["ctrl", "a"]
    assert ag.traduzir_tecla("BackSpace") == ["backspace"]


def test_escala_coordenadas_para_a_tela_real():
    assert ag.escalar((728, 409), (2912, 1638)) == (1456, 818)
    assert ag.escalar_regiao((480, 270, 980, 440), (1456, 819)) == (480, 270, 500, 170)


def test_executa_cliques_digita_e_zoom(tmp_path):
    d = Falso((1456, 819))
    acoes = [{"action": "left_click", "coordinate": [10, 20]},
             {"action": "double_click", "coordinate": [30, 40]},
             {"action": "type", "text": "100000"},
             {"action": "key", "text": "Return"},
             {"action": "zoom", "region": [0, 0, 100, 50]}]
    imgs = ag.executar_acoes(acoes, tmp_path, d)
    assert d.log[0] == ("clicar", 10, 20, 1, "left")
    assert d.log[1] == ("clicar", 30, 40, 2, "left")
    assert ("digitar", "100000") in d.log and ("tecla", ("enter",)) in d.log
    assert imgs == ["01_zoom.png"] and (tmp_path / imgs[0]).exists()


def test_acao_fora_da_lista_e_recusada(tmp_path):
    with pytest.raises(ag.ErroAgente):
        ag.executar_acoes([{"action": "shell", "text": "del *"}], tmp_path, Falso())


def test_senha_vem_do_ambiente_e_nao_do_job(tmp_path):
    d = Falso()
    ag.executar_acoes([{"action": "type", "text": "{senha}"}], tmp_path, d, senha="xyz")
    assert ("digitar", "xyz") in d.log
    with pytest.raises(ag.ErroAgente):
        ag.executar_acoes([{"action": "type", "text": "{senha}"}], tmp_path, Falso(), senha=None)


def test_texto_nao_ascii_e_recusado(tmp_path):
    with pytest.raises(ag.ErroAgente):
        ag.executar_acoes([{"action": "type", "text": "ação"}], tmp_path, Falso())


def test_fila_ponta_a_ponta(tmp_path, monkeypatch):
    monkeypatch.setattr(ag, "op_lc", lambda op, estado: f"{op} simulado")
    roteiro = {"_login": {"sequencia": [{"action": "type", "text": "{senha}"}]}}
    casos = [{"tela": "produto", "id": 1, "caso": "base",
              "acoes": [{"action": "left_click", "coordinate": [1, 1]}, {"action": "zoom", "region": [0, 0, 10, 10]}]}]
    job = en.montar_job(casos, roteiro, abrir_lc=False)
    assert "xyz" not in json.dumps(job)
    jid = en.enviar(tmp_path, job)
    ag.servir(tmp_path, Falso(), "xyz", uma_vez=True)
    res = en.aguardar(tmp_path, jid, timeout=2)
    assert res["ok"] and [e["nome"] for e in res["etapas"]][-1] == "produto 1 base"
    assert (tmp_path / "feito" / jid / res["etapas"][-1]["imagens"][0]).exists()


def test_falha_numa_etapa_para_o_job(tmp_path):
    job = {"id": "j1", "etapas": [{"nome": "ruim", "acoes": [{"action": "shell"}]},
                                  {"nome": "nao roda", "acoes": []}]}
    en.enviar(tmp_path, job)
    ag.servir(tmp_path, Falso(), None, uma_vez=True)
    res = en.aguardar(tmp_path, "j1", timeout=2)
    assert not res["ok"] and len(res["etapas"]) == 1


def test_foco_com_falha_para_o_job(tmp_path, monkeypatch):
    class R:  # resultado falso do powershell
        returncode, stderr, stdout = 1, "bloqueado", ""
    monkeypatch.setattr(ag.subprocess, "run", lambda *a, **k: R())
    monkeypatch.setattr(ag.time, "sleep", lambda s: None)
    res = ag.rodar_job({"id": "f", "etapas": [{"nome": "foco", "op_lc": "foco"}, {"nome": "x", "acoes": []}]},
                       tmp_path, Falso(), None, tmp_path)
    assert not res["ok"] and len(res["etapas"]) == 1


def test_fator_de_espera_reduz_o_tempo(tmp_path, monkeypatch):
    dormiu = []
    monkeypatch.setattr(ag.time, "sleep", lambda s: dormiu.append(s))
    ag.executar_acoes([{"action": "wait", "duration": 6}], tmp_path, Falso(), fator_espera=0.5)
    assert dormiu == [3.0]


# ---- acoes semanticas (lc-inspetor) ----
ARVORE = {"ok": True, "janelas": [{"titulo": "PRODUTO / X", "base": "javax.swing.JDialog", "ativa": True,
          "raiz": {"id": "w0", "base": "javax.swing.JDialog", "visivel": True, "filhos": [
              {"id": "w0/0", "base": "javax.swing.JButton", "texto": " Salvar", "visivel": True,
               "habilitado": True, "x": 1300, "y": 800, "w": 120, "h": 30}]}}]}


def test_clicar_elemento_usa_limites_reais_sem_escalar(tmp_path):
    d = Falso((2912, 1638))  # tela real diferente do quadro: a posicao do inspetor ja e real
    ag.executar_acoes([{"action": "clicar_elemento", "seletor": {"tipo": "botao", "texto": "salvar"}}],
                      tmp_path, d, inspetor=lambda: json.loads(json.dumps(ARVORE)))
    assert d.log == [("clicar", 1360, 815, 1, "left")]


def test_inspecionar_grava_arvore(tmp_path):
    imgs = ag.executar_acoes([{"action": "inspecionar"}], tmp_path, Falso(), prefixo="03_",
                             inspetor=lambda: ARVORE)
    assert imgs == ["03_01_arvore.json"]
    assert json.loads((tmp_path / imgs[0]).read_text(encoding="utf-8"))["janelas"][0]["titulo"] == "PRODUTO / X"


def test_elemento_ausente_para_sem_adivinhar(tmp_path, monkeypatch):
    monkeypatch.setattr(ag.time, "sleep", lambda s: None)
    d = Falso()
    with pytest.raises(ag.ErroAgente, match="achou 0"):
        ag.executar_acoes([{"action": "clicar_elemento", "seletor": {"tipo": "botao", "texto": "Excluir"}}],
                          tmp_path, d, inspetor=lambda: ARVORE)
    with pytest.raises(ag.ErroAgente, match="nao apareceu"):
        ag.executar_acoes([{"action": "esperar_elemento", "timeout": 0,
                            "seletor": {"tipo": "botao", "texto": "Excluir"}}], tmp_path, d, inspetor=lambda: ARVORE)
    assert d.log == []  # nenhum clique as cegas


FORM = {"ok": True, "janelas": [{"titulo": "PRODUTO / X", "base": "javax.swing.JDialog", "ativa": True,
        "raiz": {"id": "w0", "base": "javax.swing.JDialog", "visivel": True, "filhos": [
            {"id": "a", "base": "javax.swing.JLabel", "texto": "Nome:", "visivel": True, "x": 10, "y": 100, "w": 50, "h": 20},
            {"id": "b", "base": "javax.swing.JTextField", "texto": "", "visivel": True, "x": 70, "y": 98, "w": 200, "h": 24},
            {"id": "c", "base": "javax.swing.JLabel", "texto": "Codigo:", "visivel": True, "x": 10, "y": 140, "w": 50, "h": 20},
            {"id": "d", "base": "javax.swing.JTextField", "texto": "", "visivel": True, "x": 70, "y": 138, "w": 200, "h": 24},
            {"id": "e", "base": "javax.swing.JTabbedPane", "visivel": True, "x": 0, "y": 200, "w": 400, "h": 300,
             "abas": [{"texto": "Pesquisar", "x": 5, "y": 200, "w": 60, "h": 20},
                      {"texto": "Precos", "x": 70, "y": 200, "w": 50, "h": 20, "habilitado": False}]},
            {"id": "f", "base": "javax.swing.JTable", "visivel": True, "x": 0, "y": 240, "w": 800, "h": 400,
             "linhas": 3, "altura_linha": 20}]}}]}


def test_digitar_em_campo_achado_pelo_rotulo(tmp_path):
    d = Falso()
    ag.executar_acoes([{"action": "digitar_em", "seletor": {"rotulo": "codigo:"}, "texto": "123"}],
                      tmp_path, d, inspetor=lambda: json.loads(json.dumps(FORM)))
    assert d.log == [("clicar", 170, 150, 3, "left"), ("digitar", "123")]


def test_clicar_aba_e_linha(tmp_path):
    d = Falso()
    f = lambda: json.loads(json.dumps(FORM))
    ag.executar_acoes([{"action": "clicar_aba", "seletor": {"janela": "produto"}, "aba": "pesquisar"},
                       {"action": "clicar_linha", "seletor": {"tipo": "tabela"}, "linha": 1, "duplo": True}],
                      tmp_path, d, inspetor=f)
    assert d.log == [("clicar", 35, 210, 1, "left"), ("clicar", 150, 270, 2, "left")]
    with pytest.raises(ag.ErroAgente, match="desabilitada"):
        ag.executar_acoes([{"action": "clicar_aba", "aba": "Precos"}], tmp_path, d, inspetor=f)
    with pytest.raises(ag.ErroAgente, match="nao existe"):
        ag.executar_acoes([{"action": "clicar_linha", "seletor": {"tipo": "tabela"}, "linha": 3}], tmp_path, d, inspetor=f)


def test_rotulo_contem(tmp_path):
    d = Falso()
    ag.executar_acoes([{"action": "digitar_em", "seletor": {"rotulo_contem": "nome"}, "texto": "x"}],
                      tmp_path, d, inspetor=lambda: json.loads(json.dumps(FORM)))
    assert d.log[0] == ("clicar", 170, 110, 3, "left")
