# enviar_tela.py
"""Cliente da fila do agente_tela: monta jobs a partir do roteiro/casos, envia e aguarda."""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).parent


def montar_job(casos: list[dict], roteiro: dict, com_login: bool = True,
               abrir_lc: bool = True, fechar_lc: bool = False) -> dict:
    """Job = [abrir LC] + login + um etapa por caso de tela. A senha NAO vai no job ({senha})."""
    etapas: list[dict] = []
    if abrir_lc:
        etapas.append({"nome": "abrir LC", "op_lc": "abrir"})
    etapas.append({"nome": "foco", "op_lc": "foco"})
    if com_login:
        etapas.append({"nome": "login", "acoes": roteiro["_login"]["sequencia"]})
    for c in casos:
        etapas.append({"nome": f"{c['tela']} {c['id']} {c.get('caso', '')}".strip(), "acoes": c["acoes"]})
    if fechar_lc:
        etapas.append({"nome": "fechar LC", "op_lc": "fechar"})
    return {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6], "etapas": etapas}


def enviar(fila: Path, job: dict) -> str:
    pend = fila / "pendente"
    pend.mkdir(parents=True, exist_ok=True)
    tmp = pend / f"{job['id']}.tmp"
    tmp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    tmp.replace(pend / f"{job['id']}.json")  # so aparece pronto para o agente
    return job["id"]


def aguardar(fila: Path, job_id: str, timeout: float = 1800, ciclo: float = 3.0) -> dict:
    res = fila / "feito" / job_id / "resultado.json"
    fim = time.time() + timeout
    while time.time() < fim:
        if res.exists():
            return json.loads(res.read_text(encoding="utf-8"))
        time.sleep(ciclo)
    raise TimeoutError(f"job {job_id} nao terminou em {timeout}s (agente ligado?)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fila", required=True)
    ap.add_argument("--casos", required=True, help="casos.json da migracao")
    ap.add_argument("--sem-abrir", action="store_true")
    ap.add_argument("--fechar", action="store_true")
    ap.add_argument("--timeout", type=float, default=1800)
    a = ap.parse_args()
    roteiro = json.loads((AQUI / "roteiro_tela.json").read_text(encoding="utf-8"))
    casos = json.loads(Path(a.casos).read_text(encoding="utf-8"))
    fila = Path(a.fila)
    job = montar_job(casos, roteiro, abrir_lc=not a.sem_abrir, fechar_lc=a.fechar)
    jid = enviar(fila, job)
    print(f"job {jid} enviado ({len(job['etapas'])} etapas); aguardando...")
    res = aguardar(fila, jid, a.timeout)
    for e in res["etapas"]:
        print(("OK  " if e["ok"] else "ERRO"), e["nome"], e.get("erro", ""), e.get("imagens", ""))
    print("imagens em", fila / "feito" / jid)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
