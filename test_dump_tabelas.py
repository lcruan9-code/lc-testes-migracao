# test_dump_tabelas.py
from dump_tabelas import tabelas_do_dump, contagens_do_dump

DUMP = (
    "DROP TABLE IF EXISTS `produto`;\n"
    "CREATE TABLE `produto` (`id` int(11) NOT NULL, `nome` varchar(10)) ENGINE=InnoDB;\n"
    "INSERT INTO `produto` VALUES (1,'A'),(2,'B');\n"
    "DROP TABLE IF EXISTS `fornecedor`;\n"
    "CREATE TABLE `fornecedor` (`id` int(11) NOT NULL) ENGINE=InnoDB;\n"
    "INSERT INTO `fornecedor` VALUES (7);\n"
)


def test_tabelas_e_contagens(tmp_path):
    f = tmp_path / "d.sql"
    f.write_text(DUMP, encoding="utf-8")
    assert tabelas_do_dump(f) == ["produto", "fornecedor"]
    assert contagens_do_dump(f) == {"produto": 2, "fornecedor": 1}


def test_crases_opcionais_e_minusculas(tmp_path):
    f = tmp_path / "d.sql"
    f.write_text(
        "DROP TABLE IF EXISTS `Usuario`;\nCREATE TABLE funcao (id int);\n"
        "INSERT INTO Cliente VALUES (1);\nTRUNCATE TABLE `NCM`;\nDELETE FROM Receber;\n"
        "DROP TABLE IF EXISTS `usuario`;\n", encoding="utf-8")
    assert tabelas_do_dump(f) == ["usuario", "funcao", "cliente", "ncm", "receber"]


def test_contagem_zero_sem_insert(tmp_path):
    f = tmp_path / "d.sql"
    f.write_text(DUMP + "DROP TABLE IF EXISTS `vazia`;\nCREATE TABLE `vazia` (\n  `id` int(11) NOT NULL\n) ENGINE=InnoDB;\n",
                 encoding="utf-8")
    assert contagens_do_dump(f)["vazia"] == 0
