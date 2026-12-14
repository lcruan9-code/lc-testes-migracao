# test_rodar_migracao.py
import json
from pathlib import Path

import pytest

from rodar_migracao import agregar_achados, finalizar, montar_info_estatica

ACHADOS = [("BLOQUEIA", "R10", 1, "A", "Digite o preco de compra", "x"),
           ("BLOQUEIA", "R10", 2, "B", "Digite o preco de compra", "x"),
           ("BAIXA", "Q15", 3, "C", "Espacos sobrando no nome", "x")]


def test_agregar_conta_por_regra():
    r = agregar_achados(ACHADOS)
    assert ("BLOQUEIA", "R10", 2, "Digite o preco de compra") in r
    assert ("BAIXA", "Q15", 1, "Espacos sobrando no nome") in r


def test_sem_teste_lista_tabelas_com_tela_ausentes():
    info = montar_info_estatica("d.sql", ["produto", "ncm"], {"produto": 2}, {"produto": 2}, "bk.sql", ACHADOS, [])
    motivos = dict(info["sem_teste"])
    assert "receber" in motivos and "fornecedor" in motivos and "produto" not in motivos


def test_finalizar_gera_registro(tmp_path):
    info = montar_info_estatica("d.sql", ["produto"], {"produto": 2}, {"produto": 2}, "bk.sql", ACHADOS, [])
    (tmp_path / "info.json").write_text(json.dumps(info), encoding="utf-8")
    res = [{"tela": "produto", "caso": "base", "id": 1, "mensagem": "ok", "gravou": "gravou"}]
    destino = finalizar(tmp_path, res, ["produto 1 (sem alterar dados)"], pasta_registros=tmp_path / "registros")
    texto = destino.read_text(encoding="utf-8")
    assert "produto 1 (sem alterar dados)" in texto and "R10" in texto


DUMP_MIN = "DROP TABLE IF EXISTS `cliente`;\nCREATE TABLE `cliente` (\n  `id` int(11) NOT NULL\n) ENGINE=InnoDB;\nINSERT INTO `cliente` VALUES (1);\n"


def _ambiente(monkeypatch, tmp_path, avaliar_cadastros=None, avaliar_suite=None):
    import shutil
    import rodar_migracao as rm
    shutil.copy(rm.HERE / "config.json", tmp_path / "config.json")
    monkeypatch.setattr(rm, "HERE", tmp_path)
    monkeypatch.setattr(rm.run_suite, "avaliar", avaliar_suite or (lambda t, cfg: []))
    monkeypatch.setattr(rm.run_cadastros, "avaliar", avaliar_cadastros or (lambda t, cfg: []))
    dump = tmp_path / "d.sql"
    dump.write_text(DUMP_MIN, encoding="utf-8")
    return rm, dump


def test_normaliza_cadastros_sete_campos():
    from rodar_migracao import normalizar_cadastros
    r = normalizar_cadastros([("cliente", "BLOQUEIA", "R20", 5, "N", "msg", "det")])
    assert r == [("BLOQUEIA", "cliente:R20", 5, "N", "msg", "det")]
    assert agregar_achados(r) == [("BLOQUEIA", "cliente:R20", 1, "msg")]


def test_main_conta_bloqueia_de_cadastros(monkeypatch, tmp_path, capsys):
    rm, dump = _ambiente(monkeypatch, tmp_path,
                         avaliar_cadastros=lambda t, cfg: [("cliente", "BLOQUEIA", "R20", 1, "N", "msg", "d")])
    assert rm.main(["x", str(dump), "--sem-aplicar"]) == 1
    assert "BLOQUEIA: 1" in capsys.readouterr().out


def test_main_erro_operacional_sai_com_4(monkeypatch, tmp_path, capsys):
    def quebra(t, cfg):
        raise KeyError("DB")
    rm, dump = _ambiente(monkeypatch, tmp_path, avaliar_suite=quebra)
    assert rm.main(["x", str(dump), "--sem-aplicar"]) == 4
    assert "DB" in capsys.readouterr().out


def _simula_banco(monkeypatch, rm, backup):
    monkeypatch.setattr(rm.conexao, "ler_rede", lambda: {"DB": "db"})
    monkeypatch.setattr(rm.conexao, "escrever_cnf", lambda rede, d: d)
    monkeypatch.setattr(rm.migracao_db, "backup", backup)
    monkeypatch.setattr(rm.migracao_db, "aplicar", lambda *a, **k: None)
    monkeypatch.setattr(rm.migracao_db, "contar", lambda *a, **k: {"cliente": 1})


def test_info_parcial_gravado_apos_aplicar(monkeypatch, tmp_path):
    def quebra(t, cfg):
        raise KeyError("x")
    rm, dump = _ambiente(monkeypatch, tmp_path, avaliar_suite=quebra)
    _simula_banco(monkeypatch, rm, lambda *a, **k: Path("bk.sql"))
    saida = tmp_path / "saida"
    with pytest.raises(KeyError):
        rm.preparar(dump, saida)
    assert json.loads((saida / "info.json").read_text(encoding="utf-8"))["backup"] == "bk.sql"


def test_backup_none_e_nome_com_hora(monkeypatch, tmp_path):
    rm, dump = _ambiente(monkeypatch, tmp_path)
    destinos = []
    _simula_banco(monkeypatch, rm, lambda cnf, db, t, destino, **k: destinos.append(destino))
    info = rm.preparar(dump, tmp_path / "s")
    import re
    assert re.search(r"\d{4}-\d{2}-\d{2}_\d{6}_d\.sql$", str(destinos[0]))
    assert "nenhum" in info["backup"]
