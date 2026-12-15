# vm_ciclo.py - ciclo completo de uma migracao na VM: banco -> casos -> job de tela -> vereditos.
# Uso: python vm_ciclo.py "<dump.sql>"   (depois: ler as imagens em vm_resultados/<id> e rodar --finalizar)
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
H = os.environ.get("LC_VM_HOST", "mig@172.19.209.120")  # IP da Default Switch muda a cada boot
SSH = ["ssh", "-i", str(Path.home() / ".ssh" / "lc_vm"), "-o", "BatchMode=yes", H]
SCP = ["scp", "-q", "-i", str(Path.home() / ".ssh" / "lc_vm"), "-o", "BatchMode=yes"]
PY = r"C:\Program Files\Python312\python.exe"
DIR = r"C:\LC sistemas - Softhouse\testes-migracao"
OK = {"action": "left_click", "coordinate": [926, 487]}
ZOOM = {"action": "zoom", "region": [470, 270, 985, 510], "scale": 0.4}
SIM = {"action": "left_click", "coordinate": [933, 487]}  # "Sim (Enter)" do dialogo Confirmar
# botao Sair de cada tela (quadro 1456x819), LC da VM
SAIR = {"produto": (945, 632), "categoria": (938, 607), "subcategoria": (938, 607), "fabricante": (938, 606),
        "cst": (924, 602), "ncm": (920, 590), "cest": (938, 603), "grupotributacao": (938, 612),
        "fornecedor": (935, 616)}


def ssh(cmd: str, timeout: int = 600) -> str:
    r = subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=timeout)
    return "\n".join(l for l in r.stdout.splitlines() if "quantum" not in l and "store now" not in l and "server may" not in l)


def ps_remoto(script: str, nome: str) -> str:
    local = AQUI / nome
    local.write_text(script, encoding="utf-8")
    subprocess.run(SCP + [str(local), f"{H}:C:/Users/mig/{nome}"], check=True)
    return ssh(f"powershell -NoProfile -ExecutionPolicy Bypass -File C:\\Users\\mig\\{nome}")


def rodar_job(job: Path, jid: str, max_polls: int = 100) -> int:
    """Envia o job para a fila da VM, espera o resultado e baixa em vm_resultados/<jid> (sem depender de bash)."""
    subprocess.run(SCP + [str(job), f"{H}:C:/fila_tela/pendente/{jid}.tmp"], check=True)
    ssh(f"powershell -NoProfile -Command \"Rename-Item 'C:\\fila_tela\\pendente\\{jid}.tmp' '{jid}.json'\"")
    print("job enviado:", jid, flush=True)
    for _ in range(max_polls):
        time.sleep(6)
        if ssh(f"powershell -NoProfile -Command \"Test-Path 'C:\\fila_tela\\feito\\{jid}\\resultado.json'\"").strip() == "True":
            break
    else:
        print("job sem resultado no tempo limite", flush=True)
        return 1
    destino = AQUI / "vm_resultados" / jid
    destino.mkdir(parents=True, exist_ok=True)
    subprocess.run(SCP + ["-r", f"{H}:C:/fila_tela/feito/{jid}/*", str(destino)], check=True)
    r = json.loads((destino / "resultado.json").read_text(encoding="utf-8"))
    for e in r["etapas"]:
        print(e["nome"], e["ok"], e.get("msg", e.get("erro", "")), e["imagens"], flush=True)
    return 0 if r["ok"] else 1


def adaptar(caso: dict) -> list[dict]:
    """Casos gerados (coordenadas do PC) -> acoes para o LC da VM, fechando a tela no fim."""
    acoes = []
    for a in caso["acoes"]:
        if a.get("action") == "zoom":
            acoes.append(ZOOM)
        elif a.get("action") == "left_click" and a.get("coordinate") == [850, 629]:
            acoes.append({**a, "coordinate": [754, 629]})  # Novo fica mais a esquerda na VM
        else:
            acoes.append(a)
    if not any(a.get("action") == "zoom" for a in acoes):
        acoes.append(ZOOM)  # sempre registrar o dialogo de resultado do Salvar
    if "R27" in str(caso.get("caso", "")):
        # dialogo "custo maior que venda, deseja prosseguir?": Sim, depois registrar o resultado
        acoes += [SIM, {"action": "wait", "duration": 2}, ZOOM]
    sair = SAIR[caso["tela"]]
    return acoes + [OK, {"action": "wait", "duration": 1}, {"action": "left_click", "coordinate": list(sair)},
                    {"action": "wait", "duration": 1}]


def main(dump: Path) -> int:
    import re, unicodedata
    stem = "mig_" + re.sub(r"[^A-Za-z0-9]+", "_", unicodedata.normalize("NFKD", dump.stem).encode("ascii", "ignore").decode()).strip("_")[:30]
    print("rodada:", stem, flush=True)
    subprocess.run(SCP + [str(dump), f"{H}:C:/Users/mig/{stem}.sql"], check=True)
    print(ps_remoto(f"""$env:PYTHONIOENCODING='utf-8'; $py='{PY}'
Get-Process javaw -EA SilentlyContinue | Stop-Process -Force
Remove-Item 'C:\\fila_tela\\estado\\lc.pid' -EA SilentlyContinue
Set-Location '{DIR}'
& $py -I limpar_banco.py 'C:\\Users\\mig\\marco_zero.sql' 2>&1 | Select-Object -Last 2
& $py rodar_migracao.py 'C:\\Users\\mig\\{stem}.sql' 2>&1 | Select-Object -Last 2
""", "vm_rodada.ps1"))
    saida = AQUI / f"saida_{stem}"
    saida.mkdir(exist_ok=True)
    subprocess.run(SCP + ["-r", f"{H}:C:/LC sistemas - Softhouse/testes-migracao/saida_{stem}/*", str(saida)], check=True)
    casos = [c for c in json.loads((saida / "casos.json").read_text(encoding="utf-8"))
             if c.get("id") is not None and c["tela"] in SAIR]
    itens = [f"{c['tela']}:{c['id']}" for c in casos]
    print("casos:", itens)
    print(ps_remoto(f"""$env:PYTHONIOENCODING='utf-8'; Set-Location '{DIR}'
foreach ($i in '{"','".join(itens)}') {{ $p=$i.Split(':'); & '{PY}' .sdd\\snap.py $p[0] $p[1] antes | Out-Null }}
""", "vm_antes.ps1"))
    login = json.loads((AQUI / "roteiro_tela.json").read_text(encoding="utf-8"))["_login"]["sequencia"][:5]
    etapas = [{"nome": "abrir LC", "op_lc": "abrir"}, {"nome": "foco", "op_lc": "foco"},
              {"nome": "login", "acoes": login + [{"action": "wait", "duration": 5}]}]
    etapas += [{"nome": f"{c['tela']} {c['id']} {c.get('caso', '')}", "acoes": adaptar(c)} for c in casos]
    etapas.append({"nome": "tela final", "acoes": [{"action": "screenshot", "scale": 0.3}]})
    jid = "ciclo-" + stem
    (AQUI / "job_ciclo.json").write_text(json.dumps({"id": jid, "fator_espera": 0.5, "etapas": etapas}), encoding="utf-8")
    rc = rodar_job(AQUI / "job_ciclo.json", jid)
    print(ps_remoto(f"""$env:PYTHONIOENCODING='utf-8'; Set-Location '{DIR}'
Get-Process javaw -EA SilentlyContinue | Stop-Process -Force
& '{PY}' veredito_snaps.py {' '.join(itens)} --restaurar
""", "vm_depois.ps1"))
    return rc


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
