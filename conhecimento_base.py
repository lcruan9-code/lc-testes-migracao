# conhecimento_base.py
"""Base de conhecimento persistente do testador (um JSON por item + historico append-only).

Estrutura em disco (pasta `conhecimento/`):
    telas/<id>.json        telas conhecidas (assinatura + componentes estruturais)
    acoes/<id>.json        comportamentos: tela de origem + alvo + acao -> resultado observado
    dialogos/<id>.json     dialogos/mensagens observados e a classificacao do resultado
    fluxos/<id>.json       caminhos de navegacao (sequencias de acoes)
    excecoes/<id>.json     estados desconhecidos encontrados (para aprender depois)
    validacoes/<id>.json   regras de validacao do LC e o quanto a previsao bateu com a tela
    historico/aprendizado.jsonl   log de todos os eventos (descoberta, observacao, promocao...)

Estados: DESCOBERTO -> EM_VALIDACAO -> VALIDADO; OBSOLETO quando deixa de corresponder.
Uma observacao isolada NUNCA vira VALIDADO: a promocao exige observacoes consistentes em
sessoes diferentes, nenhuma divergencia em aberto e aprovacao explicita (`aprovar`).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

CATEGORIAS = ("telas", "acoes", "dialogos", "fluxos", "excecoes", "validacoes")
ESTADOS = ("DESCOBERTO", "EM_VALIDACAO", "VALIDADO", "OBSOLETO")
MIN_OBSERVACOES_VALIDAR = 3
MIN_SESSOES_VALIDAR = 2


class ErroConhecimento(Exception):
    pass


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def gerar_id(prefixo: str, conteudo: object) -> str:
    """Id estavel derivado do conteudo identificador (o mesmo item gera o mesmo id)."""
    h = hashlib.sha1(json.dumps(conteudo, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return f"{prefixo}-{h[:10]}"


class BaseConhecimento:
    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self.itens: dict[str, dict[str, dict]] = {c: {} for c in CATEGORIAS}

    # ---- persistencia ----
    def carregar(self) -> "BaseConhecimento":
        for cat in CATEGORIAS:
            d = self.pasta / cat
            self.itens[cat] = {}
            if d.is_dir():
                for f in sorted(d.glob("*.json")):
                    item = json.loads(f.read_text(encoding="utf-8"))
                    self.itens[cat][item["id"]] = item
        return self

    def _gravar(self, cat: str, item: dict) -> None:
        d = self.pasta / cat
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f"{item['id']}.json.tmp"
        tmp.write_text(json.dumps(item, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, d / f"{item['id']}.json")  # escrita atomica

    def _historico(self, evento: str, cat: str, item_id: str, **extra) -> None:
        d = self.pasta / "historico"
        d.mkdir(parents=True, exist_ok=True)
        linha = {"quando": agora(), "evento": evento, "categoria": cat, "id": item_id, **extra}
        with open(d / "aprendizado.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False, sort_keys=True) + "\n")

    # ---- consulta ----
    def todos(self, cat: str, estados: tuple[str, ...] | None = None) -> list[dict]:
        return [i for i in self.itens[cat].values() if estados is None or i["estado"] in estados]

    def obter(self, cat: str, item_id: str) -> dict | None:
        return self.itens[cat].get(item_id)

    # ---- aprendizado ----
    def observar(self, cat: str, item_id: str, conteudo: dict, sessao: str, origem: str,
                 evidencia: str | None = None, comparar: tuple[str, ...] = ()) -> dict:
        """Registra uma observacao. Novo item -> DESCOBERTO. Item existente: conta a observacao;
        se algum campo de `comparar` divergir do registrado, guarda a divergencia (nao sobrescreve)."""
        item = self.itens[cat].get(item_id)
        if item is None:
            item = {"id": item_id, "categoria": cat, "estado": "DESCOBERTO", "versao": 1,
                    "descoberto_em": agora(), "atualizado_em": agora(), "origem": origem,
                    "observacoes": 0, "sessoes": [], "evidencias": [], "divergencias": [],
                    "dependencias": [], **conteudo}
            self._historico("descoberto", cat, item_id, sessao=sessao, origem=origem)
        else:
            difs = {k: {"registrado": item.get(k), "observado": conteudo.get(k)}
                    for k in comparar if item.get(k) != conteudo.get(k)}
            if difs:
                item["divergencias"].append({"quando": agora(), "sessao": sessao, "campos": difs,
                                             "evidencia": evidencia})
                self._historico("divergencia", cat, item_id, sessao=sessao, campos=sorted(difs))
            for k, v in conteudo.items():  # campos nao comparados podem ser enriquecidos
                if k not in comparar:
                    item[k] = v
            item["atualizado_em"] = agora()
        item["observacoes"] += 1
        if sessao not in item["sessoes"]:
            item["sessoes"].append(sessao)
        if evidencia and evidencia not in item["evidencias"]:
            item["evidencias"] = (item["evidencias"] + [evidencia])[-10:]
        if item["estado"] == "DESCOBERTO" and item["observacoes"] >= 2 and not item["divergencias"]:
            item["estado"] = "EM_VALIDACAO"
            self._historico("em_validacao", cat, item_id)
        self.itens[cat][item_id] = item
        self._gravar(cat, item)
        self._historico("observado", cat, item_id, sessao=sessao)
        return item

    def pronto_para_validar(self, item: dict) -> tuple[bool, str]:
        if item["divergencias"]:
            return False, f"{len(item['divergencias'])} divergencia(s) em aberto"
        if item["observacoes"] < MIN_OBSERVACOES_VALIDAR:
            return False, f"{item['observacoes']} observacao(oes); minimo {MIN_OBSERVACOES_VALIDAR}"
        if len(item["sessoes"]) < MIN_SESSOES_VALIDAR:
            return False, f"{len(item['sessoes'])} sessao(oes); minimo {MIN_SESSOES_VALIDAR}"
        return True, "ok"

    def aprovar(self, cat: str, item_id: str, por: str, registrar: bool = True) -> dict:
        """Promove a VALIDADO (so se reproduzido o suficiente e sem divergencias)."""
        item = self._exigir(cat, item_id)
        ok, motivo = self.pronto_para_validar(item)
        if not ok:
            raise ErroConhecimento(f"{item_id} nao pode ser validado: {motivo}")
        if registrar:
            self._decisao("aprovar", cat, item_id, por)
        return self._mudar_estado(cat, item, "VALIDADO", por)

    def _decisao(self, acao: str, cat: str, item_id: str, por: str, **extra) -> None:
        """Decisoes humanas ficam em decisoes.jsonl: sobrevivem a reconstrucao da base."""
        self.pasta.mkdir(parents=True, exist_ok=True)
        linha = {"quando": agora(), "acao": acao, "categoria": cat, "id": item_id, "por": por, **extra}
        with open(self.pasta / "decisoes.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False, sort_keys=True) + "\n")

    def reaplicar_decisoes(self) -> list[str]:
        """Reaplica nomear/aprovar/rejeitar apos reconstruir; devolve as que nao se aplicam mais."""
        arq = self.pasta / "decisoes.jsonl"
        falhas = []
        if not arq.exists():
            return falhas
        for linha in arq.read_text(encoding="utf-8").splitlines():
            d = json.loads(linha)
            try:
                if d["acao"] == "nomear":
                    self.nomear(d["categoria"], d["id"], d["nome"], d["por"], registrar=False)
                elif d["acao"] == "aprovar":
                    self.aprovar(d["categoria"], d["id"], d["por"], registrar=False)
                elif d["acao"] == "rejeitar":
                    self.rejeitar(d["categoria"], d["id"], d["por"], d["motivo"], registrar=False)
            except ErroConhecimento as e:
                falhas.append(f"{d['acao']} {d['id']}: {e}")
        return falhas

    def nomear(self, cat: str, item_id: str, nome: str, por: str, registrar: bool = True) -> dict:
        """Revisao humana: nome legivel. Nao muda o estado de validacao."""
        item = self._exigir(cat, item_id)
        if registrar:
            self._decisao("nomear", cat, item_id, por, nome=nome)
        anterior, item["nome"], item["atualizado_em"] = item.get("nome"), nome, agora()
        self._gravar(cat, item)
        self._historico("nomeado", cat, item_id, de=anterior, para=nome, por=por)
        return item

    def rejeitar(self, cat: str, item_id: str, por: str, motivo: str, registrar: bool = True) -> dict:
        item = self._exigir(cat, item_id)
        if registrar:
            self._decisao("rejeitar", cat, item_id, por, motivo=motivo)
        item["rejeicao"] = {"por": por, "motivo": motivo, "quando": agora()}
        return self._mudar_estado(cat, item, "OBSOLETO", por)

    def _exigir(self, cat: str, item_id: str) -> dict:
        item = self.itens[cat].get(item_id)
        if item is None:
            raise ErroConhecimento(f"{cat}/{item_id} nao existe")
        return item

    def _mudar_estado(self, cat: str, item: dict, estado: str, por: str) -> dict:
        anterior = item["estado"]
        item["estado"], item["atualizado_em"] = estado, agora()
        item["versao"] += 1
        self._gravar(cat, item)
        self._historico("estado", cat, item["id"], de=anterior, para=estado, por=por)
        return item

    def resumo(self) -> dict[str, dict[str, int]]:
        r: dict[str, dict[str, int]] = {}
        for cat in CATEGORIAS:
            cont = {e: 0 for e in ESTADOS}
            for i in self.itens[cat].values():
                cont[i["estado"]] += 1
            r[cat] = cont
        return r
