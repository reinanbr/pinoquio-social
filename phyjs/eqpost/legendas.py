"""Legendas, títulos e hashtags por plataforma (TikTok, Instagram, X, Kwai, YouTube Shorts)."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from eqpost.config import marca_canal, resolver, url_canal
from eqpost.estilo import sem_marcas
from eqpost.textos import t as textos_de

PLATAFORMAS = ("tiktok", "instagram", "x", "kwai", "youtube")


def hashtag(s: str) -> str:
    s = s.lstrip("#")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return "#" + re.sub(r"[^0-9A-Za-z_]", "", s).lower()


def _hashtags(item, conf: dict, cfg: dict) -> list[str]:
    da_categoria = (cfg.get("categorias", {}).get(item.categoria) or {}).get("hashtags", [])
    vistas, lista = set(), []
    fontes = [*item.tags[:2], *da_categoria, *item.tags[2:], *conf.get("hashtags", [])]
    for h in (hashtag(t) for t in fontes):
        if len(h) > 1 and h not in vistas:
            vistas.add(h)
            lista.append(h)
    return lista[: conf.get("max_hashtags", 5)]


def _cortar(s: str, limite: int) -> str:
    if len(s) <= limite:
        return s
    corte = s[: limite - 1].rsplit(" ", 1)[0]
    return corte.rstrip(" ,.;:") + "…"


def _montar(blocos: list[str], tags: list[str], limite: int) -> str:
    """Junta blocos; se passar do limite, encurta o bloco mais longo (nunca as hashtags)."""
    rodape = " ".join(tags)
    blocos = [b for b in blocos if b]
    while True:
        texto = "\n\n".join([*blocos, rodape]).strip()
        if len(texto) <= limite or not blocos:
            return texto[:limite]
        i = max(range(len(blocos)), key=lambda k: len(blocos[k]))
        excesso = len(texto) - limite
        blocos[i] = _cortar(blocos[i], max(20, len(blocos[i]) - excesso - 1))
        if len(blocos[i]) <= 21:
            blocos.pop(i)


def credito_musica(cfg: dict, musica) -> dict | None:
    """Crédito da trilha: creditos.json da pasta de música (exigido por licenças como a CC BY)
    ou, sem ele, o nome do arquivo no formato "Autor - Título.m4a"."""
    if not musica:
        return None
    arq = resolver(cfg["audio"]["musica_dir"]) / "creditos.json"
    try:
        cred = json.loads(arq.read_text(encoding="utf-8")).get(Path(musica).name)
    except (FileNotFoundError, json.JSONDecodeError):
        cred = None
    if cred:
        return cred
    autor, sep, titulo = Path(musica).stem.partition(" - ")
    return {"titulo": titulo.strip(), "autor": autor.strip()} if sep else None


def linha_credito(cfg: dict, cred: dict, com_link: bool = False) -> str:
    """'Música: "Cornfield Chase", de Hans Zimmer (Interstellar)' — com fonte e licença, se houver."""
    linha = textos_de(cfg)["legenda_musica"].format(titulo=cred["titulo"], autor=cred["autor"])
    extras = [x for x in (cred.get("obra"), cred.get("fonte")) if x]
    if extras:
        linha += f" ({', '.join(extras)})"
    if cred.get("licenca"):
        linha += f", {cred['licenca']}"
    return linha + (f"\n{cred['url_licenca']}" if com_link and cred.get("url_licenca") else "")


def redes_trilha_no_app(cfg: dict) -> set:
    """Redes que recebem o vídeo SEM a trilha do arquivo (a trilha é escolhida na biblioteca do
    app, publicacao.trilhas): nelas o crédito da música do arquivo não vai."""
    if not (cfg.get("publicacao") or {}).get("trilhas"):
        return set()
    from eqpost.apps_celular import APPS
    return {rede for rede, app in APPS.items() if app.get("som")}


def gerar(item, cfg: dict, musica=None) -> dict:
    canal = cfg["canal"]
    tx = textos_de(cfg)
    plat = cfg.get("plataformas", {})
    gancho = sem_marcas(item.gancho)
    corpo = sem_marcas(item.legenda)
    if item.rotulo_final:
        modelo_final = item.rotulo_final.strip().capitalize() + ": {}"
    else:
        modelo_final = tx["legenda_dica"] if item.tipo == "noticia" else tx["legenda_curiosidade"]
    # todas as curiosidades do vídeo, uma por linha (14/12/2026: mais curiosidades em cada post)
    curiosidade = "\n".join(modelo_final.format(sem_marcas(c)) for c in item.lista_curiosidades())
    site = marca_canal(cfg)  # o canal é referenciado pelo site, nunca por @
    mais = tx["legenda_mais"].format(site) if site else ""
    cta = f"{canal['cta']}. {mais}".strip() if mais else canal["cta"]
    cta_yt = f"{canal['cta']}. {tx['legenda_mais'].format(url_canal(cfg))}" if site else canal["cta"]
    saida: dict = {}

    cred = credito_musica(cfg, musica)
    sem_credito = redes_trilha_no_app(cfg)

    def credito(rede: str, com_link: bool = False) -> str:
        if not cred or rede in sem_credito:
            return ""
        return linha_credito(cfg, cred, com_link)

    c = plat.get("tiktok", {})
    saida["tiktok"] = _montar([gancho, corpo, cta, credito("tiktok")], _hashtags(item, c, cfg),
                              c.get("max_caracteres", 2200))

    c = plat.get("instagram", {})
    saida["instagram"] = _montar([gancho, corpo, curiosidade, tx["legenda_salvar"].format(site) if site else "",
                                  credito("instagram")],
                                 _hashtags(item, c, cfg), c.get("max_caracteres", 2200))

    c = plat.get("kwai", {})
    saida["kwai"] = _montar([gancho, corpo, cta, credito("kwai")], _hashtags(item, c, cfg), c.get("max_caracteres", 2000))

    c = plat.get("x", {})
    saida["x"] = _montar([gancho, mais, credito("x")], _hashtags(item, c, cfg), c.get("max_caracteres", 280))

    c = plat.get("youtube", {})
    tags_yt = _hashtags(item, c, cfg)
    titulo = _cortar(f"{item.titulo} #shorts", c.get("max_titulo", 100))
    fontes = (tx["legenda_fontes"] + "\n" + "\n".join(f"• {f}" for f in item.fontes)) if item.fontes else ""
    saida["youtube"] = {
        "titulo": titulo,
        "descricao": _montar([gancho, corpo, curiosidade, cta_yt, fontes, credito("youtube", com_link=True)], tags_yt, c.get("max_caracteres", 5000)),
        "tags": [t.lstrip("#") for t in tags_yt],
    }
    if cred:  # a mesma faixa é buscada na biblioteca de sons dos apps que têm uma (TikTok)
        saida["trilha"] = {"titulo": cred["titulo"], "autor": cred["autor"], "arquivo": Path(musica).name}
    return saida


def salvar(legendas: dict, pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "legendas.json").write_text(json.dumps(legendas, ensure_ascii=False, indent=2), encoding="utf-8")
    for nome in PLATAFORMAS:
        valor = legendas[nome]
        if isinstance(valor, dict):
            texto = f"TÍTULO:\n{valor['titulo']}\n\nDESCRIÇÃO:\n{valor['descricao']}\n\nTAGS:\n{', '.join(valor['tags'])}\n"
        else:
            texto = valor + "\n"
        (pasta / f"{nome}.txt").write_text(texto, encoding="utf-8")
