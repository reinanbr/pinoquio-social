"""Agenda: vários posts por dia (agenda.posts), cada um com a sua fila; histórico em estado.json.

Cada dia tem os posts de `agenda.posts` (na ordem de publicação) e, no dia do boletim semanal
(`agenda.informe_semanal`), mais um: o "informe" (O Céu da Semana), calculado na hora.

Ordem de decisão para um post (data, slot):
  1. já gerado para essa data e slot (estado.json)  → o mesmo item
  2. fixado manualmente em agenda.yaml              → aquele item (ou "sky" = boletim do céu)
  3. slot "informe"                                 → boletim do céu calculado para a data
  4. fila do slot (agenda.posts.<slot>.fila)        → menor 'ordem' ainda não usado;
     se a fila acabou, a reserva do slot (agenda.posts.<slot>.reserva)
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from eqpost.config import RAIZ

ARQ_ESTADO = RAIZ / "estado.json"
ARQ_AGENDA = RAIZ / "agenda.yaml"
DIAS_SEMANA = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SLOT_INFORME = "informe"
SLOT_MANUAL = "manual"  # item fixado em agenda.yaml que não cabe em nenhum slot


class FilaVazia(Exception):
    pass


# ───────────────────────────── estado ─────────────────────────────

def carregar_estado() -> dict:
    if ARQ_ESTADO.exists():
        return json.loads(ARQ_ESTADO.read_text(encoding="utf-8"))
    return {"historico": []}


def salvar_estado(estado: dict, cfg: dict | None = None) -> None:
    ordem = {s: i for i, s in enumerate([*slots(cfg), SLOT_INFORME])} if cfg else {}
    estado["historico"].sort(key=lambda e: (e["data"], ordem.get(e.get("slot"), 99), e.get("slot", "")))
    tmp = ARQ_ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ARQ_ESTADO)


def registrar(estado: dict, data: date, slot: str, item, pasta: Path, meta: dict) -> None:
    chave = data.isoformat()
    estado["historico"] = [e for e in estado["historico"] if not (e["data"] == chave and e.get("slot") == slot)]
    estado["historico"].append({
        "data": chave, "slot": slot, "id": item.id, "tipo": item.tipo, "categoria": item.categoria,
        "pasta": str(pasta.relative_to(RAIZ)) if pasta.is_relative_to(RAIZ) else str(pasta),
        "gerado_em": datetime.now().isoformat(timespec="seconds"), **meta,
    })


def registro(historico: list[dict], data: date, slot: str) -> dict | None:
    chave = data.isoformat()
    return next((r for r in historico if r["data"] == chave and r.get("slot") == slot), None)


# ───────────────────────────── slots ─────────────────────────────

def _lista(v) -> list[str]:
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else [str(v)]


def _filtros(v) -> list[dict]:
    """Normaliza um filtro ou lista de filtros: {tipo: x, categoria: [..]} → {"tipo": [...], ...}."""
    if v is None:
        return []
    return [{"tipo": _lista(f.get("tipo")), "categoria": _lista(f.get("categoria"))}
            for f in (v if isinstance(v, list) else [v])]


def slots(cfg: dict) -> dict[str, dict]:
    """agenda.posts → {slot: {"fila": [filtros], "reserva": [filtros], "nome": str}}, na ordem do config."""
    posts = cfg["agenda"].get("posts") or {"post": {}}
    saida = {}
    for nome, conf in posts.items():
        conf = conf or {}
        saida[str(nome)] = {"fila": _filtros(conf.get("fila")) or [{"tipo": [], "categoria": []}],
                            "reserva": _filtros(conf.get("reserva")),
                            "nome": conf.get("nome") or str(nome)}
    return saida


def _casa(item, filtros: list[dict]) -> bool:
    return any((not f["tipo"] or item.tipo in f["tipo"]) and (not f["categoria"] or item.categoria in f["categoria"])
               for f in filtros)


def slot_do_item(item, cfg: dict) -> str | None:
    """Em que slot o item entra (pela fila; depois pela reserva)."""
    todos = slots(cfg)
    for chave in ("fila", "reserva"):
        for nome, s in todos.items():
            if _casa(item, s[chave]):
                return nome
    return None


def agenda_manual() -> dict[str, object]:
    """agenda.yaml: {'AAAA-MM-DD': 'id' | 'sky' | {slot: id}}."""
    if not ARQ_AGENDA.exists():
        return {}
    dados = yaml.safe_load(ARQ_AGENDA.read_text(encoding="utf-8")) or {}
    return {str(k): (v if isinstance(v, dict) else str(v)) for k, v in dados.items()}


def _manual_do_dia(data: date, por_id: dict, cfg: dict) -> dict[str, str]:
    """Itens fixados em agenda.yaml para a data, por slot ({slot: id})."""
    valor = agenda_manual().get(data.isoformat())
    if valor is None:
        return {}
    if isinstance(valor, dict):
        return {str(s): str(i) for s, i in valor.items()}
    if valor in ("sky", SLOT_INFORME):
        return {SLOT_INFORME: "sky"}
    item = por_id.get(valor)
    slot = slot_do_item(item, cfg) if item else None
    return {slot or SLOT_MANUAL: valor}


def eh_dia_de_informe(data: date, cfg: dict) -> bool:
    dia = (cfg["agenda"].get("informe_semanal") or "").strip().lower()
    return dia in DIAS_SEMANA and data.weekday() == DIAS_SEMANA.index(dia)


def posts_do_dia(data: date, cfg: dict, itens: list | None = None) -> list[str]:
    """Slots do dia, na ordem de publicação (os de agenda.posts + informe/manual, se houver)."""
    lista = list(slots(cfg))
    manual = _manual_do_dia(data, {i.id: i for i in itens or []}, cfg)
    extras = [s for s in manual if s not in lista]
    if eh_dia_de_informe(data, cfg) and SLOT_INFORME not in extras:
        extras.append(SLOT_INFORME)
    return lista + extras


def _informe(data: date, cfg: dict):
    from eqpost import ceu
    if not ceu.disponivel():
        return None
    return ceu.gerar_item(data, cfg)


# ───────────────────────────── escolha ─────────────────────────────

def escolher(data: date, slot: str, itens: list, historico: list[dict], cfg: dict):
    """Item do post (data, slot), dado o histórico. Levanta FilaVazia se não houver."""
    por_id = {i.id: i for i in itens}
    chave = data.isoformat()

    reg = registro(historico, data, slot)
    if reg:
        if slot == SLOT_INFORME:
            item = _informe(data, cfg)
            if item:
                return item
        elif reg["id"] in por_id:
            return por_id[reg["id"]]

    fixo = _manual_do_dia(data, por_id, cfg).get(slot)
    if fixo == "sky" or slot == SLOT_INFORME:
        item = _informe(data, cfg)
        if item:
            return item
        raise FilaVazia(f"{chave} {slot}: o boletim do céu não está disponível (falta o PyEphem?)")
    if fixo:
        if fixo not in por_id:
            raise FilaVazia(f"agenda.yaml fixa '{fixo}' em {chave}, mas esse item não existe")
        return por_id[fixo]

    conf = slots(cfg).get(slot)
    if conf is None:
        raise FilaVazia(f"{chave}: slot '{slot}' não existe em agenda.posts")
    usados = {r["id"] for r in historico}
    reservados = set()
    for d, v in agenda_manual().items():
        if d != chave:
            reservados.update(v.values() if isinstance(v, dict) else [v])
    livres = [i for i in itens if i.id not in usados and i.id not in reservados]
    for filtros in (conf["fila"], conf["reserva"]):
        candidatos = sorted((i for i in livres if _casa(i, filtros)), key=lambda i: (i.ordem, i.id))
        if candidatos:
            return candidatos[0]

    if cfg["agenda"].get("reciclar"):
        ultimo_uso = {r["id"]: r["data"] for r in historico}
        candidatos = [i for i in itens if _casa(i, conf["fila"])]
        if candidatos:
            return min(candidatos, key=lambda i: (ultimo_uso.get(i.id, ""), i.ordem))
    raise FilaVazia(f"não há roteiros inéditos para o post '{slot}' — adicione arquivos em conteudo/ "
                    "(ou ative agenda.reciclar no config.yaml)")


def restantes(itens: list, historico: list[dict], cfg: dict) -> dict[str, int]:
    """Roteiros inéditos na fila de cada slot (sem contar a reserva)."""
    usados = {r["id"] for r in historico}
    return {nome: sum(1 for i in itens if i.id not in usados and _casa(i, s["fila"]))
            for nome, s in slots(cfg).items()}


def planejar(inicio: date, dias: int, itens: list, cfg: dict, historico: list[dict] | None = None):
    """Simula a agenda. Devolve [(data, slot, item|None, situação)]."""
    historico = list(carregar_estado()["historico"] if historico is None else historico)
    plano = []
    for n in range(dias):
        d = inicio + timedelta(days=n)
        for slot in posts_do_dia(d, cfg, itens):
            ja = registro(historico, d, slot) is not None
            try:
                item = escolher(d, slot, itens, historico, cfg)
            except FilaVazia as e:
                plano.append((d, slot, None, str(e)))
                continue
            if not ja:
                historico.append({"data": d.isoformat(), "slot": slot, "id": item.id, "tipo": item.tipo,
                                  "categoria": item.categoria})
            plano.append((d, slot, item, "gerado" if ja else "planejado"))
    return plano
