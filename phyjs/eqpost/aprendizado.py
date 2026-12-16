"""Aprendizado: o que mais rendeu em cada conta, e o que os logs ensinam.

Junta as visualizações lidas pelo robô (metricas.json) com o que se sabe de cada vídeo:
- phyjs: tipo/horário do post (prova, equação, conceito…), categoria, visual, duração e música
  (estado.json e legendas.json);
- gpcvsf: horário (clima, geo, dados), template, visual (post.json) e duração.

Cada rede tem a sua escala (mil visualizações no YouTube não valem o mesmo que no Kwai), então
cada leitura vira um índice: visualizações ÷ mediana da marca naquela rede. A nota de um vídeo é
a média geométrica dos índices nas redes lidas; a de uma característica (um visual, um template)
é a média das notas dos vídeos que a têm, puxada para 1 quando há poucos vídeos (k = 2).

Saída, na pasta da marca (fora do git):
- aprendizado.json: notas e pesos. Os pesos (0,5 a 2) entram no rodízio de visuais
  (eqpost/estilos.py, datapost/agenda.py) e na escolha do template do gpcvsf. Nenhum peso zera
  uma opção: o rodízio continua testando tudo;
- aprendizado.md: o resumo para ler (os vídeos de maior alcance em cada rede, o que pesa a favor
  e contra, e os erros mais comuns da semana nos logs).

    ./eq aprender                       # refaz com as métricas já lidas
    ./eq metricas                       # lê no celular e refaz
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

K_PRIOR = 2.0          # vídeos "fantasmas" com nota 1 em cada característica (encolhe amostras pequenas)
PESO_MIN, PESO_MAX = 0.5, 2.0
MIN_VIDEOS = 2         # característica com menos vídeos lidos não ganha peso
REDES = ("youtube", "tiktok", "kwai", "instagram")


def _ler_json(p: Path, padrao=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return padrao


def caracteristicas(pasta: Path, historico: dict[str, dict]) -> dict:
    """O que se sabe do vídeo da pasta (pacote do phyjs ou do gpcvsf)."""
    c: dict = {}
    post = _ler_json(pasta / "post.json")
    leg = _ler_json(pasta / "legendas.json", {}) or {}
    if post:   # gpcvsf (datapost)
        c["horario"] = leg.get("slot")
        c["template"] = post.get("template")
        c["visual"] = post.get("theme")
        dur = post.get("duration_s")
    else:      # phyjs (eqpost)
        h = historico.get(pasta.name, {})
        c["horario"] = h.get("slot")
        c["tipo"] = h.get("tipo")
        c["categoria"] = h.get("categoria")
        c["visual"] = h.get("estilo")
        dur = h.get("duracao")
        if isinstance(leg.get("trilha"), dict):
            c["musica"] = leg["trilha"].get("titulo")
    if dur:
        c["duracao"] = "até 30 s" if dur <= 30 else "30–60 s" if dur <= 60 else "mais de 60 s"
    return {k: v for k, v in c.items() if v}


def _historico_phyjs(arq_estado: Path) -> dict[str, dict]:
    est = _ler_json(arq_estado.parent / "estado.json", {}) or {}
    return {Path(h.get("pasta", "")).name: h for h in est.get("historico", []) if h.get("pasta")}


def _erros_da_semana(pasta_log: Path, dias: int = 7) -> list[tuple[str, int]]:
    """As falhas mais comuns no piloto.log nos últimos dias: (rede · etapa, vezes)."""
    arq = pasta_log / "piloto.log"
    if not arq.exists():
        return []
    desde = (date.today() - timedelta(days=dias)).isoformat()
    dia, rede, cont = None, None, Counter()
    for l in arq.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^(\d{4}-\d\d-\d\d) ", l)
        if m:
            dia = m.group(1)
        m = re.search(r"\d\d:\d\d:\d\d (instagram|tiktok|x|kwai|youtube): publicando", l)
        if m:
            rede = m.group(1)
        m = re.search(r"✖ erro \(tentativa \d+ de \d+\): ([^:(]+)(?::\s*([^:(]+))?", l)
        if m and dia and dia >= desde:
            etapa = m.group(1).strip()
            if m.group(2) and etapa in ("conferir a conta", "seguir os passos do app", "abrir o vídeo no app"):
                etapa += ": " + m.group(2).strip()[:60]
            cont[f"{rede or '?'} · {etapa}"] += 1
    return cont.most_common(8)


def atualizar(cfg: dict, arq_estado: Path, pacotes: Path, mostrar: bool = False) -> Path:
    from eqpost import metricas
    dados = metricas.ler(arq_estado)
    leituras = dados.get("leituras", {})
    estado = _ler_json(arq_estado, {"itens": {}}) or {"itens": {}}
    historico = _historico_phyjs(arq_estado)

    # índice de cada leitura: visualizações ÷ mediana da marca naquela rede
    por_rede: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for chave, l in leituras.items():
        pasta, rede = chave.rsplit(":", 1)
        if "#" in pasta:   # versão antiga/cortada que segue no ar: ocupa miniatura, mas não ensina nada
            continue
        if l.get("views") is not None and l.get("estado", "ok") == "ok":
            por_rede[rede].append((pasta, int(l["views"])))
    medianas = {}
    for rede, lst in por_rede.items():
        v = sorted(x for _, x in lst)
        medianas[rede] = v[len(v) // 2] if v else 0
    indices: dict[str, dict[str, float]] = defaultdict(dict)
    for rede, lst in por_rede.items():
        for pasta, v in lst:
            indices[pasta][rede] = (v + 1) / (medianas[rede] + 1)

    videos = []
    for pasta, idx in indices.items():
        nota = math.exp(sum(math.log(x) for x in idx.values()) / len(idx))
        carac = caracteristicas(pacotes / pasta, historico)
        views = {r: v for r in REDES for p, v in por_rede.get(r, []) if p == pasta}
        videos.append({"pasta": pasta, "nota": round(nota, 3), "views": views, **carac})
    videos.sort(key=lambda v: v["nota"], reverse=True)

    # nota de cada característica (média geométrica encolhida para 1)
    notas: dict[str, dict[str, dict]] = {}
    for campo in ("horario", "tipo", "categoria", "template", "visual", "duracao", "musica"):
        grupos: dict[str, list[float]] = defaultdict(list)
        for v in videos:
            if v.get(campo):
                grupos[v[campo]].append(math.log(v["nota"]))
        if len(grupos) >= 2:
            notas[campo] = {val: {"nota": round(math.exp(sum(ls) / (len(ls) + K_PRIOR)), 3), "videos": len(ls)}
                            for val, ls in grupos.items()}
    pesos = {campo: {val: round(min(PESO_MAX, max(PESO_MIN, n["nota"])), 3)
                     for val, n in vals.items() if n["videos"] >= MIN_VIDEOS}
             for campo, vals in notas.items()}
    pesos = {c: p for c, p in pesos.items() if p}

    pasta_log = arq_estado.parent / "saida"
    erros = _erros_da_semana(pasta_log if pasta_log.exists() else pacotes)
    nao_saiu = [(k, e.get("ultimo_erro", "")) for k, e in estado["itens"].items()
                if k.endswith(":youtube") and e.get("status") == "verificar"
                and re.search(r"YouTube (não publicou|bloqueou)", str(e.get("ultimo_erro") or ""))]

    saida = {"atualizado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
             "medianas": medianas, "videos_lidos": len(videos), "notas": notas, "pesos": pesos,
             "top": videos[:10], "erros_da_semana": erros}
    arq = arq_estado.with_name("aprendizado.json")
    arq.write_text(json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = resumo_md(saida, por_rede, nao_saiu)
    arq.with_suffix(".md").write_text(texto, encoding="utf-8")
    if mostrar:
        print(texto)
    return arq


def resumo_md(s: dict, por_rede: dict, nao_saiu: list) -> str:
    out = [f"# Aprendizado · {s['atualizado_em'][:16].replace('T', ' ')}", "",
           f"{s['videos_lidos']} vídeos com visualizações lidas. Índice = visualizações ÷ mediana da rede "
           f"(medianas: {', '.join(f'{r} {m}' for r, m in sorted(s['medianas'].items())) or '—'}).", ""]
    if por_rede:
        out += ["## Maior alcance em cada rede", ""]
        for rede in REDES:
            lst = sorted(por_rede.get(rede, []), key=lambda x: x[1], reverse=True)[:5]
            if lst:
                out.append(f"- **{rede}**: " + "; ".join(f"`{p}` {v}" for p, v in lst))
        out.append("")
    if s["notas"]:
        out += ["## O que pesa a favor e contra", "",
                "Nota 1 = na média da marca. Acima de 1 rende mais; abaixo, menos. Os pesos (0,5 a 2) "
                "entram no rodízio; nada sai do rodízio.", ""]
        nomes = {"horario": "horário", "tipo": "tipo", "categoria": "categoria", "template": "template",
                 "visual": "visual", "duracao": "duração", "musica": "música"}
        for campo, vals in s["notas"].items():
            itens = sorted(vals.items(), key=lambda kv: kv[1]["nota"], reverse=True)
            out.append(f"- **{nomes.get(campo, campo)}**: " +
                       ", ".join(f"{v} {n['nota']:.2f} ({n['videos']})" for v, n in itens))
        out.append("")
    if nao_saiu:
        out += ["## YouTube: Shorts que não estão no ar", ""]
        out += [f"- `{k.rsplit(':', 1)[0]}`: {m}" for k, m in nao_saiu]
        out.append("")
    if s["erros_da_semana"]:
        out += ["## Erros mais comuns na semana (piloto.log)", ""]
        out += [f"- {e}: {n}×" for e, n in s["erros_da_semana"]]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# ───────────────────────────── uso dos pesos ─────────────────────────────

_cache: dict[str, tuple[float, dict]] = {}


def pesos(pasta_marca: Path, campo: str) -> dict[str, float]:
    """Pesos aprendidos de um campo ("visual", "template"…) da marca; {} se ainda não há."""
    arq = pasta_marca / "aprendizado.json"
    try:
        mt = arq.stat().st_mtime
    except OSError:
        return {}
    if str(arq) not in _cache or _cache[str(arq)][0] != mt:
        _cache[str(arq)] = (mt, _ler_json(arq, {}) or {})
    return dict((_cache[str(arq)][1].get("pesos") or {}).get(campo) or {})


def sortear(opcoes: list[str], pesos_: dict[str, float], semente: str, evitar: set[str] = frozenset()) -> str:
    """Escolha ponderada e reprodutível (mesma semente → mesma escolha). Opção sem peso aprendido
    vale 1 (continua sendo testada); as de `evitar` (já usadas no dia) ficam de fora se sobrar outra."""
    import random
    cand = [o for o in opcoes if o not in evitar] or list(opcoes)
    ws = [min(PESO_MAX, max(PESO_MIN, float(pesos_.get(o, 1.0)))) for o in cand]
    return random.Random(semente).choices(cand, weights=ws, k=1)[0]
