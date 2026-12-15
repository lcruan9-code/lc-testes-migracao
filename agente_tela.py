# agente_tela.py
"""Agente PyAutoGUI: roda no PC de testes e executa as sequencias de tela do roteiro.

Recebe jobs por uma pasta compartilhada (fila) e devolve resultado + imagens (zooms).
So executa acoes de uma lista fixa (cliques, digitacao, teclas, esperas, zoom) e
operacoes do LC (abrir/fechar/foco); nao roda comandos arbitrarios.

Uso no PC de testes:
    set LC_SENHA_TESTE=<senha do ADMIN de teste>
    python agente_tela.py --servir C:\\caminho\\da\\fila
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

import inspetor_cliente as insp

QUADRO = (1456, 819)  # quadro de coordenadas dos roteiros
LC_DIR = Path(r"C:\LC sistemas - Softhouse")
TECLAS = {"return": "enter", "backspace": "backspace", "escape": "esc", "delete": "delete",
          "tab": "tab", "space": "space", "up": "up", "down": "down", "left": "left", "right": "right",
          "home": "home", "end": "end", "page_up": "pageup", "page_down": "pagedown"}
ACOES = {"left_click", "double_click", "triple_click", "right_click", "type", "key", "wait",
         "zoom", "screenshot", "scroll", "mouse_move",
         "inspecionar", "esperar_elemento", "clicar_elemento", "clicar_aba", "clicar_linha",
         "digitar_em"}  # semanticas (lc-inspetor)
INSPETOR_JAR = Path(__file__).with_name("inspetor") / "lc-inspetor.jar"
MAX_ESPERA = 30
FOCO_TENTATIVAS = 12


class ErroAgente(Exception):
    pass


def traduzir_tecla(texto: str) -> list[str]:
    """'ctrl+a' -> ['ctrl','a']; 'Return' -> ['enter']."""
    partes = [p.strip() for p in texto.split("+") if p.strip()]
    return [TECLAS.get(p.lower(), p.lower()) for p in partes]


def escalar(coord, tela: tuple[int, int]) -> tuple[int, int]:
    return (round(coord[0] * tela[0] / QUADRO[0]), round(coord[1] * tela[1] / QUADRO[1]))


def escalar_regiao(reg, tela):
    x0, y0 = escalar(reg[:2], tela)
    x1, y1 = escalar(reg[2:], tela)
    return (x0, y0, x1 - x0, y1 - y0)


def preparar_texto(texto: str, senha: str | None) -> str:
    if "{senha}" in texto:
        if not senha:
            raise ErroAgente("sequencia pede {senha} mas LC_SENHA_TESTE nao esta definida neste PC")
        texto = texto.replace("{senha}", senha)
    if not texto.isascii():
        raise ErroAgente("texto nao ASCII nao e suportado pelo agente")
    return texto


class DriverPyAutoGUI:
    def __init__(self):
        import pyautogui
        pyautogui.FAILSAFE = True  # mouse no canto superior esquerdo aborta
        pyautogui.PAUSE = 0.05
        self.g = pyautogui

    def tela(self):
        s = self.g.size()
        return (s.width, s.height)

    def mover(self, x, y): self.g.moveTo(x, y)
    def clicar(self, x, y, vezes=1, botao="left"): self.g.click(x, y, clicks=vezes, interval=0.06, button=botao)
    def digitar(self, texto): self.g.write(texto, interval=0.02)
    def tecla(self, teclas): self.g.hotkey(*teclas) if len(teclas) > 1 else self.g.press(teclas[0])
    def rolar(self, x, y, cliques): self.g.scroll(cliques, x=x, y=y)
    def foto(self, regiao, caminho):
        self.g.screenshot(str(caminho), region=regiao) if regiao else self.g.screenshot(str(caminho))


def esperar_elemento(sel: dict, inspetor, timeout: float, intervalo: float = 0.5) -> tuple[dict, dict]:
    """Espera ate um unico elemento casar com o seletor; sem isso, erro (nao adivinha)."""
    limite = time.monotonic() + timeout
    ultimo = ""
    while True:
        try:
            return insp.localizar_um(inspetor(), sel)
        except insp.ErroInspetor as e:
            ultimo = str(e)
        if time.monotonic() >= limite:
            raise ErroAgente(f"elemento nao apareceu em {timeout:.0f}s: {ultimo}")
        time.sleep(intervalo)


def alvo_semantico(a: dict, arvore: dict) -> tuple[int, int]:
    """Ponto de clique de uma acao semantica; elemento ausente/ambiguo vira ErroAgente."""
    try:
        if a["action"] == "clicar_aba":
            ab = insp.aba(arvore, a.get("seletor", {}), a["aba"])
            return (ab["x"] + ab["w"] // 2, ab["y"] + ab["h"] // 2)
        _, c = insp.localizar_um(arvore, a["seletor"])
        if a["action"] == "clicar_linha":
            return insp.centro_linha(c, int(a.get("linha", 0)))
        return insp.centro(c)
    except (insp.ErroInspetor, KeyError) as e:
        raise ErroAgente(f"{a['action']}: {e}") from e


def executar_acoes(acoes: list[dict], saida: Path, driver, senha: str | None = None,
                   prefixo: str = "", fator_espera: float = 1.0, inspetor=insp.consultar) -> list[str]:
    """Executa as acoes e devolve os nomes dos arquivos gerados (imagens e arvores)."""
    saida.mkdir(parents=True, exist_ok=True)
    tela = driver.tela()
    imagens: list[str] = []
    for i, a in enumerate(acoes):
        tipo = a.get("action")
        if tipo not in ACOES:
            raise ErroAgente(f"acao nao permitida: {tipo!r}")
        if tipo == "wait":
            time.sleep(min(float(a.get("duration", 1)), MAX_ESPERA) * fator_espera)
        elif tipo == "type":
            driver.digitar(preparar_texto(a["text"], senha))
        elif tipo == "key":
            for _ in range(int(a.get("repeat", 1))):
                driver.tecla(traduzir_tecla(a["text"]))
        elif tipo in ("zoom", "screenshot"):
            nome = f"{prefixo}{len(imagens) + 1:02d}_{tipo}.png"
            reg = escalar_regiao(a["region"], tela) if tipo == "zoom" and a.get("region") else None
            driver.foto(reg, saida / nome)
            imagens.append(nome)
        elif tipo == "inspecionar":
            nome = f"{prefixo}{len(imagens) + 1:02d}_arvore.json"
            (saida / nome).write_text(json.dumps(inspetor(), ensure_ascii=False), encoding="utf-8")
            imagens.append(nome)
        elif tipo == "esperar_elemento":
            esperar_elemento(a["seletor"], inspetor, min(float(a.get("timeout", 10)), MAX_ESPERA))
        elif tipo in ("clicar_elemento", "clicar_aba", "clicar_linha", "digitar_em"):
            x, y = alvo_semantico(a, inspetor())  # pixels reais lidos da arvore viva
            if tipo == "digitar_em":
                driver.clicar(x, y, 3, "left")  # seleciona o conteudo para substituir
                driver.digitar(preparar_texto(a["texto"], senha))
            else:
                driver.clicar(x, y, 2 if a.get("duplo") else 1, "left")
        elif tipo == "scroll":
            x, y = escalar(a["coordinate"], tela)
            sinal = 1 if a.get("scroll_direction") == "up" else -1
            driver.rolar(x, y, sinal * int(a.get("scroll_amount", 3)) * 100)
        else:  # mouse_move / cliques
            x, y = escalar(a["coordinate"], tela)
            if tipo == "mouse_move":
                driver.mover(x, y)
            else:
                vezes = {"double_click": 2, "triple_click": 3}.get(tipo, 1)
                driver.clicar(x, y, vezes, "right" if tipo == "right_click" else "left")
    return imagens


# ---- operacoes do LC (abrir/fechar/foco) ----
def op_lc(op: str, estado: Path) -> str:
    pidf = estado / "lc.pid"
    if op == "abrir":
        if pidf.exists():  # evita duas instancias: fecha a anterior aberta por este agente
            op_lc("fechar", estado)
        cmd = [str(LC_DIR / "java" / "bin" / "javaw.exe")]
        if INSPETOR_JAR.exists():  # inspetor somente leitura, escuta so em 127.0.0.1
            cmd.append(f"-javaagent:{INSPETOR_JAR}={insp.PORTA}")
        p = subprocess.Popen(cmd + ["-jar", "-Xms512m", "PI.jar"], cwd=str(LC_DIR))
        pidf.write_text(str(p.pid))
        time.sleep(12)
        return f"LC aberto (pid {p.pid}{', com inspetor' if INSPETOR_JAR.exists() else ''})"
    if op == "fechar":
        if not pidf.exists():
            return "LC nao foi aberto por este agente; nada fechado"
        pid = pidf.read_text().strip()
        subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
        pidf.unlink()
        return f"LC (pid {pid}) fechado"
    if op == "foco":
        script = str(Path(__file__).with_name("lc_janela.ps1"))
        for _ in range(FOCO_TENTATIVAS):  # o LC pode demorar a mostrar a janela
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                               capture_output=True, text=True)
            if r.returncode == 0:
                return "foco ok"
            time.sleep(5)
        raise ErroAgente(f"foco falhou: {(r.stderr or r.stdout)[:200]}")
    raise ErroAgente(f"operacao do LC desconhecida: {op!r}")


def rodar_job(job: dict, pasta_saida: Path, driver, senha: str | None, estado: Path) -> dict:
    resultado = {"id": job["id"], "etapas": [], "ok": True}
    for n, etapa in enumerate(job.get("etapas", [])):
        nome = etapa.get("nome", f"etapa{n + 1}")
        try:
            if "op_lc" in etapa:
                msg = op_lc(etapa["op_lc"], estado)
                resultado["etapas"].append({"nome": nome, "ok": True, "msg": msg, "imagens": []})
            else:
                imgs = executar_acoes(etapa["acoes"], pasta_saida, driver, senha, prefixo=f"{n + 1:02d}_",
                                     fator_espera=float(job.get("fator_espera", 1.0)))
                resultado["etapas"].append({"nome": nome, "ok": True, "imagens": imgs})
        except Exception as e:  # registra e para o job
            resultado["etapas"].append({"nome": nome, "ok": False, "erro": f"{type(e).__name__}: {e}",
                                        "imagens": []})
            resultado["ok"] = False
            if not isinstance(e, ErroAgente):
                resultado["traceback"] = traceback.format_exc()[-800:]
            break
    return resultado


def servir(fila: Path, driver, senha: str | None, ciclo: float = 2.0, uma_vez: bool = False) -> None:
    for sub in ("pendente", "andamento", "feito"):
        (fila / sub).mkdir(parents=True, exist_ok=True)
    estado = fila / "estado"
    estado.mkdir(exist_ok=True)
    print(f"agente servindo {fila} (tela {driver.tela()}); crie o arquivo PARAR para encerrar")
    while not (fila / "PARAR").exists():
        jobs = sorted((fila / "pendente").glob("*.json"))
        if jobs:
            f = jobs[0]
            andamento = fila / "andamento" / f.name
            f.replace(andamento)
            job = json.loads(andamento.read_text(encoding="utf-8"))
            destino = fila / "feito" / job["id"]
            destino.mkdir(parents=True, exist_ok=True)
            res = rodar_job(job, destino, driver, senha, estado)
            (destino / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            andamento.unlink()
            print(f"job {job['id']}: {'ok' if res['ok'] else 'FALHOU'}")
            if uma_vez:
                return
        elif uma_vez:
            return
        else:
            time.sleep(ciclo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--servir", required=True, help="pasta da fila")
    a = ap.parse_args()
    servir(Path(a.servir), DriverPyAutoGUI(), os.environ.get("LC_SENHA_TESTE"))


if __name__ == "__main__":
    sys.exit(main())
