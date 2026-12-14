"""ilumitvale — citação do dia e arte do dia (pt-BR), publicados pelo celular com o piloto do
eqpost (phyjs), como as outras marcas.

    python3 -m ilumitvale conferir                    # toda citação do Gutenberg está no texto da obra?
    python3 -m ilumitvale wikiquote                   # baixa/atualiza as citações do Wikiquote
    python3 -m ilumitvale arte                        # baixa/atualiza o catálogo de obras (Met, domínio público)
    python3 -m ilumitvale pacote --post citacao       # gera o post de hoje em saida/<data>_<post>/
    python3 -m ilumitvale fila                        # o que sai nos próximos dias
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

from . import arte, fontes, render, trilha, wikiquote

RAIZ = Path(__file__).resolve().parent.parent
POSTS = ["citacao", "arte"]
SEM_CONTEUDO = 3  # código de saída quando não há o que postar (o piloto pula o post)
ESTADO = RAIZ / "usados.json"

# Rodízio de visuais (um por dia, nunca o mesmo dois dias seguidos)
ROT_CITACAO = ["papel", "lousa", "jornal", "pergaminho", "caderno", "linho"]
ROT_ARTE = ["verde", "gesso", "bordo", "azul", "grafite", "ocre"]

# Citações do Wikiquote que não entram na fila: preconceito, violência, temas que pedem contexto
BLOQUEIO = re.compile(
    r"\b(ra[çc]as?|negr[oa]s?|pret[oa]s?|escrav\w*|caboclo|selvage\w*|judeu\w*|índi[oa]s?|indi[oa]s?|mulheres são|"
    r"a mulher é|inferior\w*|matar|mata-|suic[íi]d\w*|estupr\w*|deus\b|cristo|igreja|pecado|bíblia|alá)",
    re.I)


def _cfg() -> dict:
    return _yaml_com_env(RAIZ / "publicar.yaml")

def _yaml_com_env(arq):
    """YAML com ${NOME} trocados pelo .env da raiz do Pinóquio Social (mesma regra do eqpost)."""
    import sys
    from pathlib import Path as _P
    phyjs = str(_P(__file__).resolve().parents[2] / "phyjs")
    if phyjs not in sys.path:
        sys.path.insert(0, phyjs)
    import yaml
    from eqpost.config import carregar_env, expandir
    carregar_env()
    return expandir(yaml.safe_load(_P(arq).read_text(encoding="utf-8")) or {})



def _id(texto: str) -> str:
    return hashlib.sha1(texto.encode()).hexdigest()[:12]


def _usados() -> dict:
    return json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}


def _anotar(chave: str, valor: dict) -> None:
    u = _usados()
    u[chave] = valor
    ESTADO.write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")


# ───────────────────────── citações ─────────────────────────

def citacoes_gutenberg() -> list[dict]:
    dados = yaml.safe_load((RAIZ / "citacoes.yaml").read_text(encoding="utf-8"))["citacoes"]
    saida = []
    for c in dados:
        autor, obra, ano = fontes.OBRAS[c["gid"]]
        texto = c["texto"].strip()
        if texto[0].islower():  # trecho do meio de uma frase
            texto = "…" + texto
        saida.append({"texto": texto, "autor": autor, "obra": obra, "data": str(ano),
                      "local": c.get("local") or fontes.localizar(c["gid"], c["texto"]), "gid": c["gid"],
                      "origem": "gutenberg",
                      "url": f"https://www.gutenberg.org/ebooks/{c['gid']}"})
    return saida


def boa_para_post(c: dict) -> bool:
    t = c["texto"].strip()
    if not (30 <= len(t) <= 210) or t.startswith(("...", "…", "(", "-", "—")) or not t[0].isupper():
        return False
    if re.search(r"^:|\n:|Fonte:|\[\[|\{\{|http", t) or t.count("\n") > 4 or BLOQUEIO.search(t):
        return False
    return bool(c.get("obra"))


def obra_curta(obra: str, autor: str = "") -> str:
    """Só o título da obra (a referência do Wikiquote pode trazer edição, editora, página…)."""
    o = re.sub(r"[\u200e\u200f]", "", obra or "").strip()
    o = re.sub(r"^(fonte|in)\s*:\s*", "", o, flags=re.I).strip(" ()")
    o = re.sub(r"^(no|na|em)\s+", "", o, flags=re.I)
    if autor and o.lower().startswith(autor.lower()):
        o = o[len(autor):].lstrip(" .,:")
    titulo = re.split(r"\s+-\s+|,\s|;\s|\.\s|\s\(", o)[0].strip(" «»\"“”'.")
    return titulo if 2 < len(titulo) <= 70 else (titulo[:67] + "…" if titulo else "")


def citacoes_wikiquote() -> list[dict]:
    saida = []
    for c in wikiquote.todas():
        if boa_para_post(c):
            c["obra_ref"] = re.sub(r"[\u200e\u200f]", "", c["obra"])
            c["obra"] = obra_curta(c["obra"], c.get("autor", ""))
            if c["obra"]:
                saida.append(c)
    return saida


def citacao_do_dia(d: date) -> dict | None:
    """Mesma data → mesma citação. Dias pares: Gutenberg (conferida no texto); ímpares: Wikiquote."""
    chave = f"{d.isoformat()}_citacao"
    u = _usados()
    if chave in u:
        return u[chave]
    ja = {v.get("id") for k, v in u.items() if k.endswith("_citacao")}
    gut = [c for c in citacoes_gutenberg() if _id(c["texto"]) not in ja]
    wq = [c for c in citacoes_wikiquote() if _id(c["texto"]) not in ja]
    random.Random(2026).shuffle(wq)
    ordem = (gut, wq) if d.toordinal() % 2 == 0 else (wq, gut)
    for lista in ordem:
        if lista:
            c = {**lista[0], "id": _id(lista[0]["texto"])}
            if c["origem"] == "gutenberg" and not fontes.confere(c["gid"], c["texto"]):
                raise SystemExit(f"citação não confere com o texto da obra: {c['texto'][:60]}…")
            return c
    return None


def legendas_citacao(c: dict, cfg: dict, musica: str) -> dict:
    marca = cfg.get("marca", {}).get("assinatura", "ilumitvale")
    autor, obra = c["autor"], c.get("obra", "")
    ref = c.get("obra_ref") or ", ".join(x for x in (obra, c.get("local", ""), c.get("data", "")) if x)
    if c["origem"] == "gutenberg":
        fonte = f"Texto: {obra}, edição em domínio público no Projeto Gutenberg (grafia original)."
    else:
        fonte = f"Fonte: Wikiquote ({c['url']}), CC BY-SA."
    tag_autor = "#" + re.sub(r"[^A-Za-z0-9]", "", unicode_ascii(autor))
    tags = f"#citacao #literatura {tag_autor} #frases #reflexao"
    longa = f"“{c['texto']}”\n\n— {autor}" + (f", {ref}" if ref else "") + f"\n\n{fonte}\n\n" \
            + (f"🎵 {musica}\n\n" if musica else "") + tags
    curta = f"“{c['texto']}”\n— {autor}" + (f", {obra}" if obra else "")
    x = curta if len(curta) <= 250 else f"— {autor}" + (f", {obra}" if obra else "")
    x = (x + f"\n{tag_autor} #citacao")[:280]
    inicio = c["texto"].split("\n")[0]
    titulo = f"{autor}: “{inicio}”"
    if len(titulo) > 90:
        titulo = f"{autor}: “{inicio[:90 - len(autor) - 6].rstrip()}…”"
    kwai = (curta[:230] + "\n" + tags)[:300]
    return {"instagram": longa, "tiktok": longa, "kwai": kwai, "x": x,
            "youtube": {"titulo": f"{titulo} #Shorts"[:100], "descricao": longa + " #Shorts"}}


def unicode_ascii(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


# ───────────────────────── arte ─────────────────────────

def boa_obra(o: dict) -> bool:
    return bool(o.get("imagem") and o.get("artista") and (o.get("titulo_pt") or o.get("titulo")))


def arte_do_dia(d: date) -> dict | None:
    chave = f"{d.isoformat()}_arte"
    u = _usados()
    if chave in u:
        return u[chave]
    ja = {v.get("id") for k, v in u.items() if k.endswith("_arte")}
    vetadas = set(u.get("_obras_vetadas", []))
    obras = [o for o in arte.catalogo() if boa_obra(o) and o["id"] not in ja and o["id"] not in vetadas
             and not arte.tem_nu(o)]
    if not obras:
        return None
    # primeiro as que têm título em português e técnica traduzida; ordem estável, artistas alternados
    random.Random(1872).shuffle(obras)
    obras.sort(key=lambda o: (not o.get("titulo_pt"), not o.get("tecnica_pt")))
    ultimo = next((v.get("artista") for k, v in sorted(u.items(), reverse=True) if k.endswith("_arte")), None)
    obras.sort(key=lambda o: o["artista"] == ultimo)
    for o in obras[:15]:
        if not o.get("wikidata"):  # título em português, consultado só para a obra da vez
            try:
                o["titulo_pt"], o["wikidata"] = arte.titulo_pt(o["id"])
            except Exception:
                pass
        img = arte.imagem(o)
        nu = arte.tem_nu(o, img)
        if nu is False:
            return o
        print(f"   pulando {o['titulo'][:50]} ({'nu na imagem' if nu else 'imagem não classificada'})")
        if nu:
            u = _usados()
            u["_obras_vetadas"] = sorted(set(u.get("_obras_vetadas", [])) | {o["id"]})
            ESTADO.write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")
    return None


def textos_arte(o: dict) -> dict:
    titulo = o.get("titulo_pt") or o["titulo"]
    vida = arte.vida_pt(o.get("vida", ""))
    linhas = [arte.artista_pt(o["artista"]) + (f" ({vida})" if vida else "")]
    extra = ", ".join(x for x in (arte.pais(o), arte.data_pt(o.get("data", ""))) if x)
    if extra:
        linhas.append(extra)
    if o.get("tecnica_pt"):
        linhas.append(o["tecnica_pt"])
    return {"titulo": titulo, "linhas": linhas,
            "acervo": "The Metropolitan Museum of Art, Nova York · domínio público"}


def legendas_arte(o: dict, musica: str) -> dict:
    tx = textos_arte(o)
    titulo = tx["titulo"]
    original = f" (título no museu: “{o['titulo']}”)" if o.get("titulo_pt") and o["titulo_pt"] != o["titulo"] else ""
    corpo = f"🖼️ {titulo}{original}\n" + "\n".join(tx["linhas"])
    tag_artista = arte.hashtag(o["artista"])
    tags = f"#arte #pintura {tag_artista} #museu #historiadaarte"
    acervo = (f"Acervo do The Metropolitan Museum of Art, Nova York (Open Access, domínio público).\n"
              f"{o['url']}")
    longa = f"{corpo}\n\n{acervo}\n\n" + (f"🎵 {musica}\n\n" if musica else "") + tags
    data = arte.data_pt(o.get("data", ""))
    x = f"🖼️ {titulo}\n{arte.artista_pt(o['artista'])}" + (f", {data}" if data else "") + \
        f"\nThe Met (domínio público)\n{tag_artista} #arte"
    yt = f"{titulo}, de {re.split(r' [(]', arte.artista_pt(o['artista']))[0]} #Shorts"
    if len(yt) > 100:
        yt = f"{titulo[:100 - len(' #Shorts') - 1].rstrip()}… #Shorts"
    return {"instagram": longa, "tiktok": longa, "kwai": (f"{corpo}\nThe Met · domínio público\n{tags}")[:300],
            "x": x[:280], "youtube": {"titulo": yt, "descricao": longa + " #Shorts"}}


# ───────────────────────── pacote ─────────────────────────

def _trilha(cfg: dict, semente: str) -> Path | None:
    pastas = (cfg.get("ilumitvale") or {}).get("music_dirs") or []
    pool = RAIZ / ".cache" / "musica_pool"
    pool.mkdir(parents=True, exist_ok=True)
    creditos = {}
    for p in pastas:
        for f in trilha.faixas(Path(p)):
            link = pool / f.name
            if not link.exists():
                link.symlink_to(f)
        arq = Path(p) / "creditos.json"
        if arq.exists():
            creditos.update(json.loads(arq.read_text(encoding="utf-8")))
    (pool / "creditos.json").write_text(json.dumps(creditos, ensure_ascii=False, indent=1), encoding="utf-8")
    return trilha.escolher(pool, semente)


def cmd_pacote(a) -> int:
    cfg = _cfg()
    d = date.fromisoformat(a.data) if a.data else date.today()
    if a.post not in POSTS:
        raise SystemExit(f"post desconhecido: {a.post} (posts do dia: {', '.join(POSTS)})")
    pacotes = Path(cfg["publicacao"]["pacotes"])
    pasta = pacotes / f"{d.isoformat()}_{a.post}"
    if (pasta / "video.mp4").exists() and (pasta / "legendas.json").exists() and not a.forcar:
        print(f"= {pasta} já existe (use --forcar para refazer)")
        return 0
    marca = (cfg.get("marca") or {}).get("assinatura", "ilumitvale")
    pos = POSTS.index(a.post)
    faixa = _trilha(cfg, f"ilumitvale:{d.isoformat()}:{a.post}")
    tmp = pacotes / f".{d.isoformat()}_{a.post}.tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    musica, cred = "", None
    if a.post == "citacao":
        c = citacao_do_dia(d)
        if not c:
            print("✖ sem citações disponíveis (todas já usadas)")
            return SEM_CONTEUDO
        nome = a.estilo or ROT_CITACAO[d.toordinal() % len(ROT_CITACAO)]
        estilo = render.CITACAO[nome]
        print(f"── {d} citação ({c['origem']}): {c['autor']} — {c['texto'][:60]}… · visual: {nome}")
        dur_prev = 14.0
        inicio = trilha.inicio_trecho(faixa, dur_prev, RAIZ / ".cache") if faixa else 0.0
        dur, capa = render.video_citacao(c, estilo, tmp / "video.mp4", marca, faixa, inicio)
        if faixa:
            cred = trilha.credito(faixa)
            musica = trilha.linha_credito(cred)
        leg = legendas_citacao(c, cfg, musica)
        meta = {"citacao": c}
        usado = {"id": c["id"], **{k: c.get(k) for k in ("texto", "autor", "obra", "local", "data", "origem", "url", "gid")}}
    else:
        o = arte_do_dia(d)
        if not o:
            print("✖ sem obras disponíveis no catálogo (rode: python3 -m ilumitvale arte)")
            return SEM_CONTEUDO
        nome = a.estilo or ROT_ARTE[d.toordinal() % len(ROT_ARTE)]
        estilo = render.ARTE[nome]
        print(f"── {d} arte: {o.get('titulo_pt') or o['titulo']} — {o['artista']} · parede: {nome}")
        img = arte.imagem(o)
        inicio = trilha.inicio_trecho(faixa, 16.0, RAIZ / ".cache") if faixa else 0.0
        dur, capa = render.video_arte(o, img, estilo, tmp / "video.mp4", marca, textos_arte(o), faixa, inicio)
        if faixa:
            cred = trilha.credito(faixa)
            musica = trilha.linha_credito(cred)
        leg = legendas_arte(o, musica)
        meta = {"obra": o}
        usado = o
    leg = {"slot": a.post, "ordem": pos + 1, "nome": "Citação" if a.post == "citacao" else "Arte",
           "data": d.isoformat(), "visual": nome, **leg, **meta,
           "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds")}
    if cred:
        leg["trilha"] = {"titulo": cred["titulo"], "autor": cred.get("autor", ""), "arquivo": faixa.name}
    (tmp / "legendas.json").write_text(json.dumps(leg, ensure_ascii=False, indent=2), encoding="utf-8")
    if pasta.exists():
        import shutil
        shutil.rmtree(pasta)
    os.replace(tmp, pasta)
    _anotar(f"{d.isoformat()}_{a.post}", usado)
    print(f"✔ {pasta} ({dur:.1f} s)")
    return 0


def cmd_conferir(a) -> int:
    ruins = 0
    for c in yaml.safe_load((RAIZ / "citacoes.yaml").read_text(encoding="utf-8"))["citacoes"]:
        ok = fontes.confere(c["gid"], c["texto"])
        ruins += not ok
        if not ok or a.verbose:
            print(("✔" if ok else "✖ NÃO ESTÁ NA OBRA:"), fontes.OBRAS[c["gid"]][1], "|", c["texto"][:70])
    wq = citacoes_wikiquote()
    print(f"Gutenberg: {'todas conferem' if not ruins else f'{ruins} não conferem'} · "
          f"Wikiquote: {len(wq)} citações aptas de {len(wikiquote.todas())} salvas")
    return 1 if ruins else 0


def cmd_fila(a) -> int:
    from datetime import timedelta
    d0 = date.today()
    for k in range(a.dias):
        d = d0 + timedelta(days=k)
        print(d, "·", ROT_CITACAO[d.toordinal() % len(ROT_CITACAO)], "/", ROT_ARTE[d.toordinal() % len(ROT_ARTE)])
    print(f"citações disponíveis: Gutenberg {len(citacoes_gutenberg())} + Wikiquote {len(citacoes_wikiquote())}; "
          f"obras: {len([o for o in arte.catalogo() if boa_obra(o)])}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ilumitvale", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pacote", help="gera um post do dia (vídeo + legendas) para o publicador")
    p.add_argument("--data")
    p.add_argument("--post", required=True, help="citacao ou arte")
    p.add_argument("--estilo", help="força um visual (citação: " + ", ".join(render.CITACAO) + "; arte: "
                   + ", ".join(render.ARTE) + ")")
    p.add_argument("--forcar", action="store_true")
    p.set_defaults(fn=cmd_pacote)
    p = sub.add_parser("conferir", help="confere as citações do Gutenberg no texto das obras")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(fn=cmd_conferir)
    sub.add_parser("wikiquote", help="baixa/atualiza as citações do Wikiquote").set_defaults(
        fn=lambda a: print("total:", wikiquote.baixar()) or 0)
    sub.add_parser("arte", help="baixa/atualiza o catálogo de obras do Met").set_defaults(
        fn=lambda a: print("obras:", arte.baixar()) or 0)
    p = sub.add_parser("fila", help="visuais dos próximos dias e o tamanho das filas")
    p.add_argument("--dias", type=int, default=7)
    p.set_defaults(fn=cmd_fila)
    a = ap.parse_args(argv)
    return a.fn(a)
