# test_conexao.py
from conexao import ler_rede, escrever_cnf, args_mysql, args_dump

REDE = "IP:127.0.0.1\nDB:lc_sistemas\nUSER:root\nKEY:segredo\nPORT:3306\nTERMINAL_TIPO:SRV\n"


def test_ler_rede(tmp_path):
    f = tmp_path / "rede.txt"
    f.write_text(REDE, encoding="utf-8")
    r = ler_rede(f)
    assert r["DB"] == "lc_sistemas" and r["PORT"] == "3306" and r["KEY"] == "segredo"


def test_cnf_tem_credenciais_e_args_nao(tmp_path):
    f = tmp_path / "rede.txt"
    f.write_text(REDE, encoding="utf-8")
    cnf = escrever_cnf(ler_rede(f), tmp_path / "x.cnf")
    txt = cnf.read_text(encoding="utf-8")
    assert 'password="segredo"' in txt and "port=3306" in txt and "user=root" in txt
    args = args_mysql(cnf, "lc_sistemas") + args_dump(cnf, "lc_sistemas", ["produto"])
    assert "segredo" not in " ".join(args)
    assert any(a.startswith("--defaults-extra-file=") for a in args)


def test_cnf_escapa_senha_e_exige_chaves(tmp_path):
    import pytest
    rede = {"IP": "h", "PORT": "1", "USER": "u", "KEY": 'a"b\\c', "DB": "d"}
    txt = escrever_cnf(rede, tmp_path / "y.cnf").read_text(encoding="utf-8")
    assert 'password="a\\"b\\\\c"' in txt
    for k in ("IP", "PORT", "USER", "KEY", "DB"):
        incompleta = {c: v for c, v in rede.items() if c != k}
        with pytest.raises(KeyError, match=k):
            escrever_cnf(incompleta, tmp_path / "z.cnf")
