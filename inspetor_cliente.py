# inspetor_cliente.py
"""Cliente do lc-inspetor (agente Java dentro do LC) e localizacao semantica de elementos.

O inspetor devolve a arvore Swing (janelas -> componentes) com classe, classe Swing base,
texto, nome, papel acessivel, estado e limites em pixels REAIS da tela. Aqui:
- consultar(): le a arvore pelo socket local (127.0.0.1);
- elementos(): achata a arvore em (janela, componente) com o tipo semantico;
- localizar(): encontra elementos por seletor (tipo, texto, janela...), sem coordenadas fixas.
"""
from __future__ import annotations

import json
import socket
import unicodedata
from typing import Iterator

PORTA = 47011
TIMEOUT = 15.0

# classe Swing base -> tipo semantico (ordem importa: mais especifico primeiro)
TIPOS = [
    ("javax.swing.JPasswordField", "senha"),
    ("javax.swing.JFormattedTextField", "campo"),
    ("javax.swing.JTextField", "campo"),
    ("javax.swing.JTextArea", "texto_longo"),
    ("javax.swing.JTextPane", "texto_longo"),
    ("javax.swing.JEditorPane", "texto_longo"),
    ("javax.swing.JCheckBox", "marcador"),
    ("javax.swing.JRadioButton", "marcador"),
    ("javax.swing.JToggleButton", "alternador"),
    ("javax.swing.JMenuBar", "barra_menu"),
    ("javax.swing.JMenu", "menu"),
    ("javax.swing.JMenuItem", "item_menu"),
    ("javax.swing.JButton", "botao"),
    ("javax.swing.JComboBox", "combo"),
    ("javax.swing.JTable", "tabela"),
    ("javax.swing.JTabbedPane", "abas"),
    ("javax.swing.JList", "lista"),
    ("javax.swing.JLabel", "rotulo"),
    ("javax.swing.JOptionPane", "dialogo"),
    ("javax.swing.JDialog", "janela_dialogo"),
    ("javax.swing.JFrame", "janela"),
    ("javax.swing.JScrollPane", "rolagem"),
    ("javax.swing.JPanel", "painel"),
]
INTERATIVOS = {"senha", "campo", "texto_longo", "marcador", "alternador", "menu", "item_menu",
               "botao", "combo", "tabela", "abas", "lista"}


class ErroInspetor(Exception):
    pass


def consultar(cmd: str = "arvore", porta: int = PORTA, timeout: float = TIMEOUT) -> dict:
    """Envia um comando ao inspetor e devolve o JSON. Levanta ErroInspetor se indisponivel."""
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=timeout) as s:
            s.sendall((cmd + "\n").encode("utf-8"))
            partes = []
            while True:
                b = s.recv(65536)
                if not b:
                    break
                partes.append(b)
    except OSError as e:
        raise ErroInspetor(f"inspetor indisponivel na porta {porta}: {e}") from e
    dados = json.loads(b"".join(partes).decode("utf-8"))
    if not dados.get("ok"):
        raise ErroInspetor(f"inspetor respondeu erro: {dados.get('erro')}")
    return dados


def tipo_de(base: str) -> str:
    for classe, tipo in TIPOS:
        if base == classe:
            return tipo
    return "outro"


def normalizar(texto: str | None) -> str:
    """Compara textos sem acento, caixa, espacos extras e marcacao HTML simples do Swing."""
    if not texto:
        return ""
    t = texto
    if t.lower().startswith("<html>"):
        import re
        t = re.sub(r"<[^>]+>", " ", t)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


def elementos(arvore: dict) -> Iterator[tuple[dict, dict]]:
    """Percorre todas as janelas e devolve (janela, componente) com 'tipo' calculado."""
    for jan in arvore.get("janelas", []):
        pilha = [jan["raiz"]]
        while pilha:
            c = pilha.pop()
            c.setdefault("tipo", tipo_de(c.get("base", "")))
            yield jan, c
            pilha.extend(reversed(c.get("filhos", [])))


def janela_ativa(arvore: dict) -> dict | None:
    janelas = arvore.get("janelas", [])
    ativas = [j for j in janelas if j.get("ativa")]
    if ativas:
        return ativas[0]
    modais = [j for j in janelas if j.get("modal")]
    return modais[-1] if modais else (janelas[-1] if janelas else None)


def _casa(jan: dict, c: dict, sel: dict) -> bool:
    if "janela" in sel and normalizar(sel["janela"]) not in normalizar(jan.get("titulo")):
        return False
    if sel.get("so_janela_ativa") and not jan.get("ativa"):
        return False
    if "tipo" in sel and c["tipo"] != sel["tipo"]:
        return False
    if "texto" in sel and normalizar(c.get("texto")) != normalizar(sel["texto"]):
        return False
    if "texto_contem" in sel and normalizar(sel["texto_contem"]) not in normalizar(c.get("texto")):
        return False
    if "nome" in sel and c.get("nome") != sel["nome"]:
        return False
    if "classe" in sel and c.get("classe") != sel["classe"]:
        return False
    return c.get("visivel", False)


def localizar(arvore: dict, sel: dict) -> list[tuple[dict, dict]]:
    """Todos os componentes visiveis que casam com o seletor, na ordem da arvore."""
    return [(j, c) for j, c in elementos(arvore) if _casa(j, c, sel)]


def localizar_um(arvore: dict, sel: dict) -> tuple[dict, dict]:
    """Exatamente um elemento (ou o 'indice' pedido). Ambiguidade ou ausencia e erro."""
    achados = localizar(arvore, sel)
    if "indice" in sel:
        i = int(sel["indice"])
        if i >= len(achados):
            raise ErroInspetor(f"seletor {sel} achou {len(achados)} elemento(s), indice {i} inexistente")
        return achados[i]
    if len(achados) != 1:
        raise ErroInspetor(f"seletor {sel} achou {len(achados)} elementos (esperado 1)")
    return achados[0]


def centro(c: dict) -> tuple[int, int]:
    if not all(k in c for k in ("x", "y", "w", "h")):
        raise ErroInspetor(f"elemento {c.get('id')} sem limites na tela")
    return (c["x"] + c["w"] // 2, c["y"] + c["h"] // 2)
