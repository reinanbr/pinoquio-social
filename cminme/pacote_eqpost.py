"""Gera o pacote de um post do cminme para o publicador/piloto do eqpost (phyjs), do mesmo
jeito que as outras marcas: publicar/pacotes/<data>_<post>/ com video.mp4 + legendas.json.

    .venv/bin/python pacote_eqpost.py --data 2026-12-14 --post p1

Pega o próximo post da fila (publicar/fila.json, gerada pelo organizar_publicacao.py) que:
  - seja de uma conta listada em contas_autorizadas.txt (quem combinou a divulgação);
  - ainda não tenha virado pacote.
Sem contas autorizadas (arquivo ausente ou vazio) ou sem posts, sai com código 3: o piloto
entende "sem conteúdo" e não publica nada. Nunca há opção para publicar contas não autorizadas.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
FILA = RAIZ / "publicar" / "fila.json"
PACOTES = RAIZ / "publicar" / "pacotes"
USADOS = RAIZ / "publicar" / "eqpost_pacotes.json"
AUTORIZADAS = RAIZ / "contas_autorizadas.txt"
POSTS = ["p1", "p2", "p3"]
SEM_CONTEUDO = 3
REDE = {"instagram": "instagram", "tiktok": "tiktok", "kwai": "kwai", "youtube_shorts": "youtube"}


def autorizadas() -> set[str]:
    if not AUTORIZADAS.is_file():
        return set()
    nomes = set()
    for linha in AUTORIZADAS.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#", 1)[0].strip().lstrip("@").lower()
        if linha:
            nomes.add(linha)
    return nomes


def _ler(arq: Path, padrao):
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else padrao


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data")
    ap.add_argument("--post", required=True, choices=POSTS)
    a = ap.parse_args(argv)
    d = date.fromisoformat(a.data) if a.data else date.today()
    chave = f"{d.isoformat()}_{a.post}"
    pasta = PACOTES / chave
    if (pasta / "video.mp4").exists() and (pasta / "legendas.json").exists():
        print(f"= {pasta} já existe")
        return 0
    ok = autorizadas()
    if not ok:
        print(f"✖ nenhuma conta autorizada ({AUTORIZADAS.name} ausente ou vazio): nada a postar")
        return SEM_CONTEUDO
    usados = _ler(USADOS, {})
    ja = set(usados.values())
    itens = [i for i in _ler(FILA, {"itens": []})["itens"]
             if i["conta"].lower() in ok and i["post_id"] not in ja and i["plataforma"] in REDE]
    if not itens:
        print("✖ nenhum post de conta autorizada na fila (rode o organizar_publicacao.py)")
        return SEM_CONTEUDO
    post_id = itens[0]["post_id"]  # a fila já vem na ordem (contas intercaladas)
    do_post = {REDE[i["plataforma"]]: i for i in itens if i["post_id"] == post_id}
    base = next(iter(do_post.values()))
    video = RAIZ / base["video"]
    if not video.exists():
        print(f"✖ vídeo não encontrado: {video}")
        return 1
    leg = {"slot": a.post, "ordem": POSTS.index(a.post) + 1, "data": d.isoformat(), "post_id": post_id,
           "conta": base["conta"], "credito": base.get("credito"), "redes": sorted(do_post),
           "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds")}
    for rede, item in do_post.items():
        if rede == "youtube":
            titulo = item.get("titulo") or item["legenda"].strip().splitlines()[0]
            leg[rede] = {"titulo": titulo[:100], "descricao": item["legenda"]}
        else:
            leg[rede] = item["legenda"]
    tmp = PACOTES / f".{chave}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        os.link(video, tmp / "video.mp4")
    except OSError:
        shutil.copy2(video, tmp / "video.mp4")
    if base.get("capa") and (RAIZ / base["capa"]).exists():
        shutil.copy2(RAIZ / base["capa"], tmp / "capa.jpg")
    (tmp / "legendas.json").write_text(json.dumps(leg, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.rmtree(pasta, ignore_errors=True)
    os.replace(tmp, pasta)
    usados[chave] = post_id
    USADOS.write_text(json.dumps(usados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✔ {pasta} (@{base['conta']} · {', '.join(sorted(do_post))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
