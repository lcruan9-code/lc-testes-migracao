# conexao.py
"""Conexao com o MySQL do LC a partir do rede.txt, sem expor a senha."""
from __future__ import annotations

from pathlib import Path

BIN = Path(r"C:\Program Files\MySQL\MySQL Server 5.5\bin")
MYSQL = str(BIN / "mysql.exe")
MYSQLDUMP = str(BIN / "mysqldump.exe")
CHAVES_REDE = ("IP", "PORT", "USER", "KEY", "DB")
REDE_PADRAO = Path(r"C:\LC sistemas - Softhouse\rede.txt")


def ler_rede(path=REDE_PADRAO) -> dict[str, str]:
    cfg: dict[str, str] = {}
    for linha in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" in linha:
            k, v = linha.split(":", 1)
            cfg[k.strip().upper()] = v.strip()
    return cfg


def escrever_cnf(rede: dict[str, str], destino: Path) -> Path:
    destino = Path(destino)
    faltam = [k for k in CHAVES_REDE if k not in rede]
    if faltam:
        raise KeyError(f"rede.txt sem as chaves: {', '.join(faltam)}")
    senha = rede["KEY"].replace("\\", "\\\\").replace('"', '\\"')
    destino.write_text(
        f'[client]\nhost={rede["IP"]}\nport={rede["PORT"]}\nuser={rede["USER"]}\n'
        f'password="{senha}"\ndefault-character-set=utf8\n',
        encoding="utf-8",
    )
    return destino


def args_mysql(cnf: Path, db: str) -> list[str]:
    return [MYSQL, f"--defaults-extra-file={cnf}", db]


def args_dump(cnf: Path, db: str, tabelas: list[str]) -> list[str]:
    return [MYSQLDUMP, f"--defaults-extra-file={cnf}", db, *tabelas]
