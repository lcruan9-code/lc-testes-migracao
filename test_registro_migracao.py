# test_registro_migracao.py
from registro_migracao import gerar_registro, salvar_registro

INFO = {
    "dump": "TabelasParaImportacao (18).sql", "data": "2026-12-09", "tabelas": ["produto", "fornecedor"],
    "contagens_dump": {"produto": 5777, "fornecedor": 39}, "contagens_banco": {"produto": 5777, "fornecedor": 39},
    "backup": "backups/2026-12-09_dump18.sql",
    "achados": [("BLOQUEIA", "R10", 1, "Digite o preco de compra")],
    "estoque": [], "sem_teste": [("receber", "tabela ausente do dump")],
    "resultados_tela": [{"tela": "produto", "caso": "base", "id": 100000,
                         "mensagem": "Produto alterado com sucesso", "gravou": "gravou"}],
    "gravacoes": ["produto 100000 (sem alterar dados)"],
}


def test_registro_tem_secoes_e_dados():
    md = gerar_registro(INFO)
    for trecho in ["# Registro de migracao", "TabelasParaImportacao (18).sql", "5777", "R10",
                   "receber", "tabela ausente do dump", "Produto alterado com sucesso", "produto 100000"]:
        assert trecho in md
    assert "KEY" not in md and "senha" not in md.lower()


def test_salvar_nome_do_arquivo(tmp_path):
    p = salvar_registro(INFO, tmp_path)
    assert p.name == "2026-12-09_TabelasParaImportacao (18).md" and p.read_text(encoding="utf-8").startswith("# Registro")


def test_escapa_pipe_e_quebra_e_usa_nome_do_dump():
    info = dict(INFO, dump="C:/x/y/d.sql", achados=[("BLOQUEIA", "R1", 1, "a | b\nc")])
    md = gerar_registro(info)
    assert "a \\| b c" in md and "# Registro de migracao - d.sql" in md
