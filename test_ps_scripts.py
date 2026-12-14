# test_ps_scripts.py
import subprocess
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent


def ps(script: str):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / script)],
        capture_output=True, text=True, encoding="utf-8",
    )


def lc_aberto() -> bool:
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "(Get-Process javaw -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowTitle -like 'Migra*'}).Count"],
                       capture_output=True, text=True)
    return r.stdout.strip() not in ("", "0")


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell/Windows")
def test_janela_sem_lc_sai_com_2():
    if lc_aberto():
        pytest.skip("LC aberto: teste cobre apenas o caso fechado")
    assert ps("lc_janela.ps1").returncode == 2


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell/Windows")
def test_ler_dialogo_sem_dialogo_sai_com_3():
    assert ps("lc_ler_dialogo.ps1").returncode == 3


def test_ler_dialogo_forca_saida_utf8_e_mantem_bom():
    raw = (AQUI / "lc_ler_dialogo.ps1").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8" in raw.decode("utf-8-sig")
