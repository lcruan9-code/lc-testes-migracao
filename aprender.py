# aprender.py
"""Modo APRENDIZADO supervisionado: executa um plano de passos semanticos no LC (via agente da VM),
inspeciona a tela antes/depois de cada acao e registra telas, dialogos e transicoes na base.

O registro e feito por este codigo Python (deterministico), nao pelo Claude: o Claude so escreve
o plano (o que explorar) e revisa/aprova o que foi descoberto.

Uso:
    python aprender.py rodar planos/<plano>.json [chave=valor ...]  # executa na VM e registra
    python aprender.py processar vm_resultados/<id>   # (re)processa um resultado ja baixado
    python aprender.py identificar <arvore.json>      # identifica a tela com a base salva
    python aprender.py resumo                         # contagem por categoria e estado
    python aprender.py reconstruir                    # refaz a base a partir das evidencias + decisoes
    python aprender.py nomear <categoria> <id> <nome> # da nome legivel (revisao humana)
    python aprender.py aprovar <categoria> <id>       # promove a VALIDADO (se pronto)
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import telas
from conhecimento_base import BaseConhecimento, gerar_id

AQUI = Path(__file__).parent
PASTA_BASE = AQUI / "conhecimento"
ORIGEM = "aprendizado-supervisionado"
# hipotese inicial (registrada como conhecimento DESCOBERTO junto de cada dialogo, nao como verdade)
# campos do passo que descrevem a acao (o 'texto' fica como escrito no plano, ex. '{produto_id}')
CAMPOS_ACAO = ("seletor", "aba", "linha", "duplo", "tecla", "texto")
CLASSIFICACAO_DIALOGO = {"sucesso": "SUCESSO", "atencao": "VALIDACAO_BLOQUEADA",
                         "confirmar": "CONFIRMACAO_ADICIONAL", "erro": "ERRO"}


def classificar_dialogo(categoria: str) -> str:
    import inspetor_cliente as insp
    return CLASSIFICACAO_DIALOGO.get(insp.normalizar(categoria), "ESTADO_DESCONHECIDO")


# ---- registro ----
def registrar_estado(base: BaseConhecimento, arvore: dict, sessao: str, evidencia: str | None) -> dict:
    """Registra a tela (ou dialogo) que o usuario ve e devolve {'categoria','id','nome'}."""
    jan = telas.janela_alvo(arvore)
    if jan is None:
        raise ValueError("arvore sem janela visivel")
    dlg = telas.dialogo(jan)
    if dlg is not None and dlg["mensagem"]:
        conteudo = {"tipo": "dialogo", "categoria_dialogo": dlg["categoria"], "botoes": dlg["botoes"],
                    "mensagem_modelo": telas.mensagem_sem_dados(dlg["mensagem"]),
                    "resultado": classificar_dialogo(dlg["categoria"])}
        did = gerar_id("dlg", {k: conteudo[k] for k in ("categoria_dialogo", "botoes", "mensagem_modelo")})
        base.observar("dialogos", did, {**conteudo, "descricao": f"Dialogo {dlg['categoria']}: "
                                        f"{conteudo['mensagem_modelo'][:80]}"}, sessao, ORIGEM, evidencia)
        return {"categoria": "dialogos", "id": did, "nome": dlg["categoria"]}
    ass = telas.assinatura(jan)
    conhecida, _ = telas.identificar(ass, base.todos("telas", ("DESCOBERTO", "EM_VALIDACAO", "VALIDADO")))
    comps = telas.descrever_componentes(jan)
    est = telas.estado_da_tela(jan)
    eid = gerar_id("est", est)
    if conhecida:
        tid, conteudo = conhecida["id"], {}
        estados = dict(conhecida.get("estados", {}))
    else:
        tid = gerar_id("tela", ass)
        nome = ass["titulo"] or "sem titulo"
        conteudo = {"tipo": "tela", "nome": nome, "assinatura": ass,
                    "descricao": f"Tela '{nome}' ({len(ass['chaves'])} elementos estruturais)"}
        estados = {}
    anterior = estados.get(eid, {})
    estados[eid] = {**est, "componentes": comps, "observacoes": anterior.get("observacoes", 0) + 1}
    conteudo["estados"] = estados
    item = base.observar("telas", tid, conteudo, sessao, ORIGEM, evidencia)
    return {"categoria": "telas", "id": tid, "nome": item.get("nome"), "estado": eid}


def registrar_transicao(base: BaseConhecimento, antes: dict, passo: dict, depois: dict,
                        sessao: str, evid_antes: str | None, evid_depois: str | None,
                        vistos: dict | None = None) -> dict:
    """`vistos` evita contar duas vezes o mesmo estado (o 'depois' de um passo e o 'antes' do seguinte)."""
    vistos = {} if vistos is None else vistos

    def estado(arv, ev):
        if id(arv) not in vistos:
            vistos[id(arv)] = registrar_estado(base, arv, sessao, ev)
        return vistos[id(arv)]

    origem = estado(antes, evid_antes)
    destino = estado(depois, evid_depois)
    acao = {"tipo": passo["acao"], **{k: passo[k] for k in CAMPOS_ACAO if k in passo}}
    aid = gerar_id("acao", {"origem": origem["id"], "estado_origem": origem.get("estado"), "acao": acao})
    resultado = {"categoria": destino["categoria"], "id": destino["id"]}
    if destino.get("estado"):
        resultado["estado"] = destino["estado"]
    if destino["categoria"] == "dialogos":
        resultado["classificacao"] = base.obter("dialogos", destino["id"])["resultado"]
    comparar: tuple[str, ...] = ("resultado",)
    conteudo = {"tipo": "acao", "tela_origem": origem["id"], "estado_origem": origem.get("estado"),
                "acao": acao, "resultado": resultado,
                "dependencias": sorted({origem["id"], destino["id"]}),
                "descricao": passo.get("descricao") or
                f"{acao['tipo']} {json.dumps({k: v for k, v in acao.items() if k != 'tipo'}, ensure_ascii=False)}"
                f" em {origem['nome']}"}
    if passo.get("depende_de_dados"):  # resultado varia com o registro: guarda variantes, nao divergencia
        existente = base.obter("acoes", aid) or {}
        variantes = dict(existente.get("variantes", {}))
        vk = gerar_id("res", resultado)
        variantes[vk] = {"resultado": resultado, "observacoes": variantes.get(vk, {}).get("observacoes", 0) + 1}
        conteudo.pop("resultado")
        conteudo.update({"depende_de_dados": True, "variantes": variantes})
        comparar = ()
    return base.observar("acoes", aid, conteudo, sessao, ORIGEM, evid_depois, comparar=comparar)


def registrar_previsao(base: BaseConhecimento, regra: dict, sessao: str, evidencia: str | None,
                       previsto_aceito: bool, observado_aceito: bool) -> dict:
    """Confere uma regra de validacao contra a tela: cada conferencia e uma observacao de 'acerto'.
    Um acerto diferente do registrado vira divergencia (e bloqueia a validacao)."""
    rid = gerar_id("val", {"regra": regra["regra"]})
    conteudo = {"tipo": "validacao", **regra, "acerto": previsto_aceito == observado_aceito}
    return base.observar("validacoes", rid, conteudo, sessao, ORIGEM, evidencia, comparar=("acerto",))


def registrar_excecao(base: BaseConhecimento, sessao: str, etapa: dict, evidencia: str | None) -> dict:
    eid = gerar_id("exc", {"sessao": sessao, "etapa": etapa.get("nome")})
    return base.observar("excecoes", eid, {"tipo": "excecao", "etapa": etapa.get("nome"),
                                           "erro": etapa.get("erro"),
                                           "descricao": f"Falha na etapa {etapa.get('nome')!r}"},
                         sessao, ORIGEM, evidencia)


# ---- job ----
def substituir(texto: str, parametros: dict) -> str:
    """'{produto_id}' -> valor informado na hora (dados nao ficam no plano versionado)."""
    for k, v in parametros.items():
        texto = texto.replace("{" + k + "}", str(v))
    if re.search(r"\{(?!senha\})[a-z_]+\}", texto):
        raise ValueError(f"parametro sem valor em {texto!r}")
    return texto


def acao_do_agente(p: dict, parametros: dict) -> dict:
    tipo = p["acao"]
    if tipo == "clicar":
        return {"action": "clicar_elemento", "seletor": p["seletor"], "duplo": bool(p.get("duplo"))}
    if tipo == "clicar_aba":
        return {"action": "clicar_aba", "seletor": p.get("seletor", {}), "aba": p["aba"]}
    if tipo == "clicar_linha":
        return {"action": "clicar_linha", "seletor": p["seletor"], "linha": int(p.get("linha", 0)),
                "duplo": bool(p.get("duplo"))}
    if tipo == "digitar":
        return {"action": "digitar_em", "seletor": p["seletor"], "texto": substituir(p["texto"], parametros)}
    if tipo == "tecla":
        return {"action": "key", "text": p["tecla"]}
    raise ValueError(f"acao de aprendizado nao suportada: {tipo!r}")


def montar_job(plano: dict, job_id: str, parametros: dict | None = None) -> dict:
    """Job do agente: abre o LC com inspetor, faz login, inspeciona, e para cada passo:
    acao semantica + espera + inspecao. Cada passo vira uma etapa com nome 'passo N'."""
    inspecionar = {"action": "inspecionar"}
    etapas = [{"nome": "abrir LC", "op_lc": "abrir"}, {"nome": "foco", "op_lc": "foco"}]
    if plano.get("login", True):
        login = json.loads((AQUI / "roteiro_tela.json").read_text(encoding="utf-8"))["_login"]["sequencia"][:5]
        etapas.append({"nome": "login", "acoes": login + [{"action": "wait", "duration": 6}]})
    etapas.append({"nome": "inicial", "acoes": [inspecionar]})
    for n, p in enumerate(plano["passos"], 1):
        etapas.append({"nome": f"passo {n}", "acoes": [
            acao_do_agente(p, parametros or {}),
            {"action": "wait", "duration": float(p.get("espera", 2))}, inspecionar]})
    if plano.get("fechar", True):
        etapas.append({"nome": "fechar LC", "op_lc": "fechar"})
    return {"id": job_id, "fator_espera": 1.0, "etapas": etapas, "plano": plano}


def _arvore(pasta: Path, etapa: dict) -> tuple[dict | None, str | None]:
    arqs = [i for i in etapa.get("imagens", []) if i.endswith("_arvore.json")]
    if not arqs:
        return None, None
    f = pasta / arqs[-1]
    return json.loads(f.read_text(encoding="utf-8")), str(f.relative_to(AQUI)) if f.is_relative_to(AQUI) else str(f)


INTERPRETACAO = ("depende_de_dados", "descricao")  # metadados que nao mudam o que foi executado


def interpretar_com_plano_atual(plano: dict) -> list[dict]:
    """Aplica as marcacoes de interpretacao do plano atual (planos/<id>.json) aos passos executados,
    quando o passo e o mesmo (mesma acao e alvo). Assim, reprocessar evidencias antigas usa o
    entendimento atual sem fingir que a execucao foi diferente."""
    arq = AQUI / "planos" / f"{plano['id']}.json"
    if not arq.exists():
        return plano["passos"]
    atuais = json.loads(arq.read_text(encoding="utf-8"))["passos"]
    chave = lambda p: json.dumps({k: p.get(k) for k in ("acao", *CAMPOS_ACAO)}, sort_keys=True)
    por_chave = {chave(p): p for p in atuais}
    return [{**p, **{k: por_chave[chave(p)][k] for k in INTERPRETACAO if k in por_chave.get(chave(p), {})}}
            for p in plano["passos"]]


def ultimo_resultado(acao: dict) -> dict:
    """Para acoes com variantes: o resultado desta observacao e a variante mais recente registrada."""
    return list(acao.get("variantes", {}).values())[-1]["resultado"] if acao.get("variantes") else {}


def processar(pasta: Path, base: BaseConhecimento) -> dict:
    """Le job.json + resultado.json de vm_resultados/<id> e registra o aprendizado."""
    job = json.loads((pasta / "job.json").read_text(encoding="utf-8"))
    res = json.loads((pasta / "resultado.json").read_text(encoding="utf-8"))
    sessao, passos = job["id"], interpretar_com_plano_atual(job["plano"])
    etapas = {e["nome"]: e for e in res["etapas"]}
    rel = {"sessao": sessao, "transicoes": [], "excecoes": []}
    falhas = [e for e in res["etapas"] if not e["ok"]]
    for e in falhas:
        rel["excecoes"].append(registrar_excecao(base, sessao, e, None)["id"])
    antes, ev_antes = _arvore(pasta, etapas.get("inicial", {}))
    vistos: dict = {}
    for n, p in enumerate(passos, 1):
        etapa = etapas.get(f"passo {n}")
        if antes is None or etapa is None or not etapa["ok"]:
            break  # nao registra transicao sem estado anterior e posterior observados
        depois, ev_depois = _arvore(pasta, etapa)
        acao = registrar_transicao(base, antes, p, depois, sessao, ev_antes, ev_depois, vistos)
        rel["transicoes"].append({"passo": n, "acao": acao["id"], "resultado": acao.get("resultado") or ultimo_resultado(acao),
                                  "estado": acao["estado"], "observacoes": acao["observacoes"]})
        antes, ev_antes = depois, ev_depois
    return rel


def rodar(plano_arq: Path, base: BaseConhecimento, parametros: dict | None = None) -> dict:
    import vm_ciclo
    plano = json.loads(plano_arq.read_text(encoding="utf-8"))
    job_id = f"apr-{plano['id']}-{datetime.now():%Y%m%d-%H%M%S}"
    job = montar_job(plano, job_id, parametros)
    pasta = AQUI / "vm_resultados" / job_id
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
    vm_ciclo.rodar_job(pasta / "job.json", job_id, 60)
    return processar(pasta, base)


DERIVADAS_DE_EVIDENCIA = ("telas", "acoes", "dialogos", "excecoes")


def reconstruir(base: BaseConhecimento, pasta_evidencias: Path = AQUI / "vm_resultados") -> dict:
    """Refaz telas/acoes/dialogos/excecoes reprocessando todas as sessoes de aprendizado em ordem
    cronologica e reaplica as decisoes humanas. Validacoes e decisoes sao preservadas."""
    import shutil
    for cat in DERIVADAS_DE_EVIDENCIA:
        shutil.rmtree(base.pasta / cat, ignore_errors=True)
    base.carregar()
    pastas = sorted((p for p in pasta_evidencias.glob("apr-*") if (p / "job.json").exists()
                     and (p / "resultado.json").exists()), key=lambda p: p.name[-15:])
    sessoes = [processar(p, base)["sessao"] for p in pastas]
    return {"sessoes": len(sessoes), "decisoes_nao_aplicadas": base.reaplicar_decisoes(), "resumo": base.resumo()}


def identificar_arquivo(arq: Path, base: BaseConhecimento) -> dict:
    arvore = json.loads(arq.read_text(encoding="utf-8"))
    jan = telas.janela_alvo(arvore)
    dlg = telas.dialogo(jan)
    if dlg is not None and dlg["mensagem"]:
        return {"dialogo": dlg["categoria"], "classificacao": classificar_dialogo(dlg["categoria"])}
    t, nota = telas.identificar(telas.assinatura(jan), base.todos("telas", ("DESCOBERTO", "EM_VALIDACAO", "VALIDADO")))
    if t is None:
        return {"tela": None, "semelhanca": round(nota, 3), "situacao": "ESTADO_DESCONHECIDO"}
    return {"tela": t["id"], "nome": t["nome"], "estado": t["estado"], "semelhanca": round(nota, 3)}


def main(argv: list[str]) -> int:
    base = BaseConhecimento(PASTA_BASE).carregar()
    cmd = argv[0] if argv else "resumo"
    if cmd == "rodar":  # rodar <plano> [chave=valor ...]
        r = rodar(Path(argv[1]), base, dict(a.split("=", 1) for a in argv[2:]))
    elif cmd == "processar":
        r = processar(Path(argv[1]), base)
    elif cmd == "identificar":
        r = identificar_arquivo(Path(argv[1]), base)
    elif cmd == "reconstruir":
        r = reconstruir(base)
    elif cmd == "nomear":
        r = base.nomear(argv[1], argv[2], " ".join(argv[3:]), por="revisao")
        r = {"id": r["id"], "nome": r["nome"]}
    elif cmd == "aprovar":
        r = base.aprovar(argv[1], argv[2], por="revisao")
        r = {"id": r["id"], "estado": r["estado"]}
    else:
        r = base.resumo()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
