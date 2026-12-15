# test_carregar_base.py
import io

import carregar_base as cb

DUMP = """-- MySQL Administrator dump 1.4
/*!40101 SET NAMES utf8 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
CREATE DATABASE IF NOT EXISTS lc_relatorio;
USE lc_relatorio;

--
-- Definition of table `categoria`
--

DROP TABLE IF EXISTS `categoria`;
CREATE TABLE `categoria` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `nome` varchar(60) DEFAULT NULL,
  `conferido` char(1) DEFAULT 'N',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=latin1;

--
-- Dumping data for table `categoria`
--

/*!40000 ALTER TABLE `categoria` DISABLE KEYS */;
INSERT INTO `categoria` (`id`,`nome`,`conferido`) VALUES
 (1,'PADRAO','N'),
 (2,'BEBIDAS','S');
/*!40000 ALTER TABLE `categoria` ENABLE KEYS */;


--
-- Definition of table `usuario`
--

CREATE TABLE `usuario` (
  `id` int(11) NOT NULL,
  `senha` varchar(60) DEFAULT NULL
) ENGINE=InnoDB;

--
-- Dumping data for table `usuario`
--

INSERT INTO `usuario` (`id`,`senha`) VALUES
 (1,'segredo');

--
-- Definition of table `vazia`
--

CREATE TABLE `vazia` (
  `id` int(11) NOT NULL
) ENGINE=InnoDB;

--
-- Dumping data for table `vazia`
--

/*!40000 ALTER TABLE `vazia` DISABLE KEYS */;
/*!40000 ALTER TABLE `vazia` ENABLE KEYS */;

--
-- Definition of table `so_no_dump`
--

CREATE TABLE `so_no_dump` (
  `id` int(11) NOT NULL
) ENGINE=InnoDB;

--
-- Dumping data for table `so_no_dump`
--

INSERT INTO `so_no_dump` (`id`) VALUES
 (9);


/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
"""

DESTINO = {"categoria": {"id", "nome", "comissao"}, "usuario": {"id", "senha"}, "vazia": {"id"}}


def gerar():
    out = io.StringIO()
    rel = cb.gerar(io.StringIO(DUMP), out, DESTINO)
    return rel, out.getvalue()


def test_so_dados_no_banco_de_destino_sem_recriar_estrutura():
    rel, sql = gerar()
    assert rel.carregadas == ["categoria"]
    assert "USE `lc_sistemas`;" in sql and "lc_relatorio" not in sql
    assert "CREATE TABLE" not in sql and "DROP TABLE" not in sql
    assert sql.index("TRUNCATE TABLE `categoria`;") < sql.index("INSERT INTO `categoria`")
    assert " (2,'BEBIDAS','S');" in sql


def test_coluna_que_so_o_dump_tem_e_adicionada_antes_do_insert():
    rel, sql = gerar()
    assert rel.colunas_adicionadas == ["categoria.conferido"]
    assert "ALTER TABLE `categoria` ADD COLUMN `conferido` char(1) DEFAULT 'N';" in sql
    assert sql.index("ADD COLUMN `conferido`") < sql.index("INSERT INTO `categoria`")


def test_tabelas_de_sistema_vazias_e_extras_ficam_de_fora():
    rel, sql = gerar()
    assert rel.sistema == ["usuario"] and "segredo" not in sql
    assert rel.sem_dados == ["vazia"] and "TRUNCATE TABLE `vazia`" not in sql
    assert rel.fora_do_destino == ["so_no_dump"] and "so_no_dump" not in sql


def test_cabecalho_e_rodape_preservados():
    _, sql = gerar()
    assert sql.startswith("/*!40101 SET NAMES utf8 */;")
    assert sql.rstrip().endswith("/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;")


def test_ler_colunas_destino(tmp_path):
    f = tmp_path / "c.txt"
    f.write_text("Produto ID\nproduto nome\nlinha com tres\n\n", encoding="utf-8")
    assert cb.ler_colunas_destino(f) == {"produto": {"id", "nome"}}
