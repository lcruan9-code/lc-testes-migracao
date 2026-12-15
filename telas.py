# telas.py
"""Assinatura, identificacao e descricao estrutural das telas do LC a partir da arvore do inspetor.

So guarda o que e ESTRUTURA da interface (botoes, abas, menus, rotulos de campo, cabecalhos de
tabela, tipos de campo). Valores de registros (conteudo de campos, celulas, combos, textos livres)
nunca entram na descricao: a base de conhecimento e publica e nao pode carregar dado de cliente.
"""
from __future__ import annotations

import re

import inspetor_cliente as insp

LIMIAR_IDENTIFICACAO = 0.8  # semelhanca minima entre assinaturas para considerar a mesma tela
TIPOS_ESTRUTURAIS = {"botao", "abas", "menu", "marcador", "alternador"}
TIPOS_ENTRADA = {"campo", "senha", "texto_longo", "combo", "tabela", "lista", "marcador", "alternador"}
_VERSAO = re.compile(r"<<.*$|\bv\d+(\.\d+)*\b", re.IGNORECASE)


def titulo_padrao(titulo: str | None) -> str:
    """'PRODUTO / Empresa << V4.0.0 >>' -> 'produto'; 'ACESSO V4.0.0' -> 'acesso'.
    Janela sem ' / ' (principal: so nome da empresa + versao) -> '' (identifica pelos elementos)."""
    t = titulo or ""
    if " / " in t:
        return insp.normalizar(t.split(" / ")[0])
    if "<<" in t:  # titulo = nome da empresa + versao: nao e estrutura
        return ""
    return insp.normalizar(_VERSAO.sub("", t))


def _rotulo_de_campo(c: dict) -> bool:
    return c["tipo"] == "rotulo" and insp.normalizar(c.get("texto")).endswith(":")


def chave(c: dict) -> str | None:
    """Chave estavel e sem dados de um componente estrutural (ou None se nao for estrutural)."""
    texto = insp.normalizar(c.get("texto"))
    if c["tipo"] in TIPOS_ESTRUTURAIS and texto:
        return f"{c['tipo']}:{texto}"
    if _rotulo_de_campo(c):
        return f"rotulo:{texto}"
    if c["tipo"] == "tabela" and c.get("colunas"):
        return "tabela:" + "|".join(insp.normalizar(x) for x in c["colunas"])
    return None


def janela_alvo(arvore: dict) -> dict | None:
    """A janela que o usuario ve: a ativa (dialogos modais ficam ativos por cima)."""
    return insp.janela_ativa(arvore)


def _componentes(jan: dict):
    arv = {"janelas": [jan]}
    return [c for _, c in insp.elementos(arv) if c.get("visivel")]


def assinatura(jan: dict) -> dict:
    chaves = sorted({k for c in _componentes(jan) if (k := chave(c))})
    return {"base": jan.get("base"), "titulo": titulo_padrao(jan.get("titulo")),
            "modal": bool(jan.get("modal")), "chaves": chaves}


def semelhanca(a: dict, b: dict) -> float:
    """0..1. Classe base e modal precisam bater. Janela com titulo estrutural: o titulo identifica
    (a aba aberta muda os elementos visiveis, mas e a mesma tela). Sem titulo: Jaccard das chaves."""
    if a.get("base") != b.get("base") or a.get("modal") != b.get("modal"):
        return 0.0
    if a.get("titulo") and b.get("titulo"):
        return 1.0 if a["titulo"] == b["titulo"] else 0.0
    ca, cb = set(a.get("chaves", [])), set(b.get("chaves", []))
    if not ca and not cb:
        return 1.0 if a.get("titulo") == b.get("titulo") else 0.0
    return len(ca & cb) / len(ca | cb)


def estado_da_tela(jan: dict) -> dict:
    """Estado dentro da mesma tela: abas selecionadas (na ordem da arvore) e menu aberto."""
    comps = _componentes(jan)
    abas = []
    for c in comps:
        if c["tipo"] == "abas" and c.get("abas") and 0 <= c.get("aba_selecionada", -1) < len(c["abas"]):
            abas.append(c["abas"][c["aba_selecionada"]]["texto"].strip())
    menu = sorted({(c.get("texto") or "").strip() for c in comps if c["tipo"] == "item_menu" and c.get("texto")})
    return {"abas": abas, "menu_aberto": menu}


def identificar(ass: dict, telas: list[dict]) -> tuple[dict | None, float]:
    """Tela conhecida mais parecida com a assinatura (ou None abaixo do limiar)."""
    melhor, nota = None, 0.0
    for t in telas:
        s = semelhanca(ass, t["assinatura"])
        if s > nota:
            melhor, nota = t, s
    return (melhor, nota) if nota >= LIMIAR_IDENTIFICACAO else (None, nota)


def descrever_componentes(jan: dict) -> list[dict]:
    """Componentes da tela sem dados: tipo, texto estrutural, classe, estado e posicao relativa."""
    ox, oy = jan.get("x", 0), jan.get("y", 0)
    saida = []
    for c in _componentes(jan):
        k = chave(c)
        if not k and c["tipo"] not in TIPOS_ENTRADA:
            continue
        d = {"tipo": c["tipo"], "classe": c.get("classe"), "habilitado": c.get("habilitado")}
        if k:
            d["chave"] = k
            if c["tipo"] != "tabela":
                d["texto"] = (c.get("texto") or "").strip()
        if c["tipo"] in TIPOS_ENTRADA:
            d["entrada"] = True
            if "editavel" in c:
                d["editavel"] = c["editavel"]
        if c["tipo"] == "abas":
            d["abas"] = [a["texto"] for a in c.get("abas", [])]
        if c["tipo"] == "tabela":
            d["colunas"] = c.get("colunas", [])
        if c["tipo"] == "menu":
            d["itens"] = _itens_menu(c.get("itens", []))
        if c.get("nome"):
            d["nome"] = c["nome"]
        if "x" in c:  # posicao relativa a janela: ultimo recurso, nunca o principal
            d["rel"] = [c["x"] - ox, c["y"] - oy, c["w"], c["h"]]
        saida.append(d)
    return saida


def _itens_menu(itens: list[dict]) -> list:
    return [{"texto": i["texto"].strip(), **({"itens": _itens_menu(i["itens"])} if i.get("itens") else {})}
            for i in itens if i.get("texto")]


def dialogo(jan: dict) -> dict | None:
    """Dialogo de mensagem do LC: categoria ('Sucesso', 'Atencao', 'Confirmar'...), botoes e mensagem."""
    if not jan.get("modal"):
        return None
    comps = _componentes(jan)
    botoes = [(c.get("texto") or "").strip() for c in comps if c["tipo"] == "botao" and (c.get("texto") or "").strip()]
    rotulos = [(c.get("texto") or "").strip() for c in comps if c["tipo"] == "rotulo" and (c.get("texto") or "").strip()]
    textos = [(c.get("texto") or "").strip() for c in comps if c["tipo"] == "texto_longo"]
    categoria = rotulos[0].split(" - ")[0].strip() if rotulos else ""
    return {"categoria": categoria, "botoes": botoes, "mensagem": textos[0] if textos else ""}


def mensagem_sem_dados(msg: str) -> str:
    """Modelo da mensagem para a base: digitos viram '#'. O texto integral fica so na evidencia."""
    return re.sub(r"\d", "#", " ".join(msg.split()))[:300]
