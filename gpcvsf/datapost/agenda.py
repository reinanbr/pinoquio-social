"""Agenda diária: 3 posts por dia, em pt-BR, com foco no Brasil.

  1. clima  — mapa/globo, nunca uma cidade só: globo do Brasil (chuva, calor, tempestades, rios
              voadores…), globo do planeta (corrente de jato, neve, pressão…) ou a vegetação de
              um bioma vista por satélite (infravermelho / NDVI);
  2. geo    — um lugar visto do satélite (cidades, lavouras, litoral) ou uma bacia hidrográfica;
  3. dados  — comparação de cidades por região, mais quente × mais frio do Brasil, ondas gravitacionais.

A rotação é determinística pela data (dia 0 = INICIO), então dá para ver a agenda adiante.
Cada post vira um pacote em saida/<data>_<slot>/ no formato do publicador do eqpost (phyjs):
video.mp4, capa.jpg, legendas.json (com "slot" e "ordem") e os .txt de cada rede.
Os dados do tempo são "ao vivo": o pacote é renderizado perto da hora de publicar."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from .places import CIDADES_BR, RIOS_BR

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "saida"
MUSICAS = RAIZ / "music"
INICIO = date(2026, 12, 9)

SLOTS = {"clima": (1, "Clima do dia"), "geo": (2, "Geografia do dia"), "dados": (3, "Dados do dia")}

BR_VARS = ["precip", "temp", "storm", "pwat", "feels", "cloud", "dewpoint", "humidity", "wind", "gust"]
# "jet" (corrente de jato) fora por enquanto: a API responde 500, "global cache is missing expected
# variable 'u250'" (13/12/2026). Volta quando o servidor tiver o vento em 250 hPa.
# Ordem diferente da do Brasil, para o globo do planeta não repetir a variável do dia anterior.
MUNDO_VARS = ["snow", "pressure", "wind", "precip", "cloud", "temp", "gust", "storm", "humidity", "pwat",
              "feels", "dewpoint"]
FLORESTA = ["Floresta Amazônica", "Pantanal", "Chapada dos Veadeiros", "Serra dos Órgãos",
            "Floresta Nacional do Tapajós", "Serra da Capivara", "Fronteira agrícola de Rondônia",
            "Cânion do Itaimbezinho", "Ilha do Bananal", "Novo Progresso", "Cataratas do Iguaçu"]
GEO_SAT = [("Encontro das Águas", "false-color"), ("Plano Piloto", "urban"),
           ("Lavouras do oeste baiano", "agriculture"), ("Fernando de Noronha", "false-color"),
           ("Porto de Santos", "urban"), ("Delta do Parnaíba", "false-color"), ("Usina de Itaipu", "false-color"),
           ("Lençóis Maranhenses", "false-color"), ("Baía de Guanabara", "urban"),
           ("Rio São Francisco", "agriculture"), ("Jalapão", "false-color"), ("Copacabana", "urban"),
           ("Manhattan", "urban"), ("O Nilo no Cairo", "agriculture"), ("Palm Jumeirah", "urban"),
           ("Monte Fuji", "false-color")]
RIOS = RIOS_BR + ["Rhine", "Danube", "Mississippi River", "Yangtze"]
COMPARA = [("regioes", "temp"), ("nordeste", "temp"), ("sul", "temp"), ("norte", "rain"), ("sudeste", "humidity"),
           ("centro_oeste", "temp"), ("norte_a_sul", "feels"), ("brasil_mundo", "temp"), ("nordeste", "wind"),
           ("sul", "feels"), ("brazil", "rain"), ("sudeste", "temp"), ("norte", "humidity"), ("brasil2", "cloud"),
           ("regioes", "rain"), ("centro_oeste", "humidity")]
GW = ["heaviest", "nearest", "loudest", "farthest", "energetic", "latest"]

# Rodízio de visuais (render/theme.py): cada post sai com um estilo diferente do anterior,
# alternando claro e escuro. O "midnight" (azul-escuro com halo, o visual típico de vídeo de IA)
# ficou fora. Para fixar um só: theme: <nome> no datapost.yaml e ROTACAO = [].
ROTACAO = ["jornal", "lousa", "caderno", "planta", "cafe"]


def _pesos(campo: str) -> dict:
    """Pesos aprendidos (aprendizado.json do gpcvsf, feito por ./eq metricas / ./eq aprender);
    {} se ainda não há ou se o eqpost não está ao lado (../phyjs)."""
    try:
        import sys
        phyjs = Path(__file__).resolve().parents[2] / "phyjs"
        if str(phyjs) not in sys.path:
            sys.path.insert(0, str(phyjs))
        from eqpost import aprendizado
        return aprendizado.pesos(Path(__file__).resolve().parents[1], campo)
    except Exception:
        return {}


def _sortear(opcoes: list, pesos: dict, semente: str, evitar=frozenset()):
    from eqpost import aprendizado
    return aprendizado.sortear(opcoes, pesos, semente, set(evitar))


def tema_do_post(d: date, ordem: int, padrao: str = "midnight") -> str:
    if not ROTACAO:
        return padrao
    # 15/12/2026 (aprendizado): com pesos aprendidos, o visual é sorteado por peso (0,5 a 2), sem
    # repetir no mesmo dia; sem eles, o rodízio fixo de antes
    pesos = _pesos("visual")
    if pesos:
        usados = {tema_do_post(d, o, padrao) for o in range(1, ordem)}
        return _sortear(ROTACAO, pesos, f"visual-{d.isoformat()}-{ordem}", usados)
    return ROTACAO[(d.toordinal() * 3 + ordem - 1) % len(ROTACAO)]


@dataclass
class Post:
    data: date
    slot: str
    template: str
    params: dict
    alternativas: list[tuple[str, dict]] = field(default_factory=list)  # se a API falhar

    @property
    def ordem(self) -> int:
        return SLOTS[self.slot][0]

    @property
    def nome(self) -> str:
        return SLOTS[self.slot][1]

    @property
    def pasta(self) -> Path:
        return SAIDA / f"{self.data.isoformat()}_{self.slot}"

    def descricao(self) -> str:
        return f"{self.template} " + " ".join(f"{k}={v}" for k, v in self.params.items())


def _ciclo(lista: list, i: int, n: int = 3) -> list:
    """O item i da lista e os n-1 seguintes (alternativas, se o primeiro falhar)."""
    return [lista[(i + k) % len(lista)] for k in range(n)]


def _clima(n: int) -> list[tuple[str, dict]]:
    """Foco no mapa/globo, não numa cidade (pedido do usuário em 13/12/2026). A cada três dias:
    globo do Brasil, globo do planeta e o mapa de satélite de um bioma. As alternativas (se a
    fonte falhar) também são mapas: outra variável do globo ou o satélite."""
    j = n // 3
    globo_br = [("world-weather", {"var": v, "regiao": "brasil"}) for v in _ciclo(BR_VARS, j, 2)]
    globo_mundo = [("world-weather", {"var": v, "regiao": "mundo"}) for v in _ciclo(MUNDO_VARS, j, 2)]
    satelite = [("satellite-view", {"spot": s, "mode": "false-color"}) for s in _ciclo(FLORESTA, j, 2)]
    if n % 3 == 0:
        return globo_br + globo_mundo + satelite
    if n % 3 == 1:
        return globo_mundo + globo_br + satelite
    return satelite + globo_br


def _geo(n: int) -> list[tuple[str, dict]]:
    j = n // 2
    # 15/12/2026 (aprendizado): satélite e bacia deixam de alternar dia sim, dia não quando há pesos
    # aprendidos para os dois: o template do dia é sorteado por peso (nenhum dos dois some)
    pesos = _pesos("template")
    if "satellite-view" in pesos and "river-basin" in pesos:
        sat = _sortear(["satellite-view", "river-basin"], pesos, f"geo-{n}") == "satellite-view"
        if sat and n % 2:
            j = n // 2 + len(GEO_SAT) // 2   # outro lugar que o de ontem
    else:
        sat = n % 2 == 0
    if sat:
        return [("satellite-view", {"spot": s, "mode": m}) for s, m in _ciclo(GEO_SAT, j)]
    # 20/12/2026: o Rio Xingu saiu em 19 e 20/12. Os dois dias de cada par (n // 2) davam o mesmo
    # rio quando o sorteio caía em bacia nos dois; no dia ímpar, como no satélite, vai outro rio
    jr = j + (len(RIOS) // 2 if n % 2 else 0)
    return [("river-basin", {"river": r}) for r in _ciclo(RIOS, jr)] + \
           [("satellite-view", {"spot": s, "mode": m}) for s, m in _ciclo(GEO_SAT, j, 1)]


def _dados(n: int) -> list[tuple[str, dict]]:
    w, sem = n % 7, n // 7
    comparar = [("city-compare", {"preset": p, "metric": m})
                for p, m in _ciclo(COMPARA, sem * 4 + [0, 1, 3, 4].index(w) if w in (0, 1, 3, 4) else sem)]
    if w in (0, 1, 3, 4):
        return comparar
    if w == 2:
        return [("hot-vs-cold", {"var": "temp", "where": "brasil"})] + comparar
    if w == 5:
        return [("hot-vs-cold", {"var": "feels", "where": "brasil"})] + comparar
    if sem % 2 == 0:
        return [("gw-catalog", {"focus": GW[(sem // 2) % len(GW)]})] + comparar
    return [("hot-vs-cold", {"var": "temp", "where": "land"})] + comparar


def posts_do_dia(d: date) -> list[Post]:
    n = (d - INICIO).days
    out = []
    for slot, fn in (("clima", _clima), ("geo", _geo), ("dados", _dados)):
        jobs = fn(n)
        out.append(Post(d, slot, jobs[0][0], jobs[0][1], jobs[1:]))
    return out


# ───────────────────────────── pacote ─────────────────────────────

def _com_credito(texto: str, credito: str) -> str:
    """Põe a linha da música antes das hashtags (última linha), ou no fim."""
    linhas = texto.rstrip().split("\n")
    if linhas and linhas[-1].lstrip().startswith("#"):
        return "\n".join(linhas[:-1]).rstrip() + f"\n\n{credito}\n\n{linhas[-1]}"
    return texto.rstrip() + f"\n\n{credito}"


def legendas(manifest: dict, post: Post) -> dict:
    """legendas.json no formato do eqpost: texto por rede + YouTube {titulo, descricao, tags}."""
    from .publish.captions import x_length

    caps = manifest["captions"]
    trilha = manifest.get("trilha")
    cred = ""
    if trilha:
        from .trilha import linha_credito
        cred = "🎵 " + linha_credito(trilha)
    out = {"slot": post.slot, "ordem": post.ordem, "nome": post.nome, "data": post.data.isoformat(),
           "template": manifest["template"], "params": manifest["params"]}
    for rede in ("instagram", "tiktok"):
        out[rede] = _com_credito(caps[rede]["caption"], cred) if cred else caps[rede]["caption"]
    kw = caps["kwai"]["caption"]
    out["kwai"] = kw + f"\n{cred}" if cred and len(kw) + len(cred) + 1 <= 300 else kw
    x = caps["x"]["caption"]
    out["x"] = _com_credito(x, cred) if cred and x_length(_com_credito(x, cred)) <= 280 else x
    sh = caps["shorts"]
    desc = _com_credito(sh["description"], cred) if cred else sh["description"]
    tags = [t.lstrip("#") for t in sh["description"].split() if t.startswith("#")]
    out["youtube"] = {"titulo": sh["title"], "descricao": desc, "tags": tags}
    if trilha:
        out["trilha"] = {"titulo": trilha["titulo"], "autor": trilha.get("autor", ""), "arquivo": trilha["arquivo"]}
    return out


def gerar(post: Post, cfg, log=print) -> Path:
    """Renderiza o post (com as alternativas, se a API falhar) e monta o pacote em post.pasta."""
    from .pipeline import make_post
    from .trilha import escolher

    cfg.x_format = "9x16"          # um só vídeo vertical para todas as redes (como no phyjs)
    cfg.theme = tema_do_post(post.data, post.ordem, cfg.theme)
    log(f"  visual: {cfg.theme}")
    from .trilha import historico
    trilha = escolher(MUSICAS, f"{post.data}:{post.slot}",
                      historico=historico(SAIDA, post.data.isoformat(), post.pasta))
    if trilha is None:
        log(f"  ⚠ nenhuma música em {MUSICAS}: usando o som ambiente gerado")
    tentativas = [(post.template, post.params)] + post.alternativas
    tmp = post.pasta.with_name(post.pasta.name + ".tmp")
    erro = None
    for tpl, params in tentativas:
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            make_post(tpl, params, cfg, platforms=["instagram", "tiktok", "kwai", "shorts", "x"],
                      log=log, out=tmp, trilha=trilha)
            break
        except Exception as e:  # API fora, imagem de satélite indisponível…: tenta a próxima
            erro = e
            log(f"  ✖ {tpl} {params}: {type(e).__name__}: {e}")
    else:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"nenhuma opção do post '{post.slot}' de {post.data} funcionou: {erro}")

    manifest = json.loads((tmp / "post.json").read_text(encoding="utf-8"))
    video = tmp / manifest["files"]["9x16"]
    os.replace(video, tmp / "video.mp4")
    shutil.copy2(tmp / manifest["files"]["cover_9x16"], tmp / "capa.jpg")
    leg = legendas(manifest, post)
    (tmp / "legendas.json").write_text(json.dumps(leg, ensure_ascii=False, indent=2), encoding="utf-8")
    for rede in ("instagram", "tiktok", "kwai", "x"):
        (tmp / f"{rede}.txt").write_text(leg[rede] + "\n", encoding="utf-8")
    yt = leg["youtube"]
    (tmp / "youtube.txt").write_text(f"{yt['titulo']}\n\n{yt['descricao']}\n", encoding="utf-8")
    manifest["files"]["9x16"] = "video.mp4"
    manifest["gerado_em"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (tmp / "post.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for extra in tmp.glob("*_x720x1280.mp4"):
        extra.unlink()
    if post.pasta.exists():
        shutil.rmtree(post.pasta)
    tmp.rename(post.pasta)
    return post.pasta


def gerado_em(pasta: Path) -> datetime | None:
    try:
        return datetime.fromisoformat(json.loads((pasta / "post.json").read_text(encoding="utf-8"))["gerado_em"])
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError):
        return None
