#!/usr/bin/env python3
"""
Baixa os N posts mais recentes (padrão: 2) de cada conta que o seu perfil segue.

Estrutura gerada:
    downloads/
        <conta>/
            post_<conta>_1_<AAAA-MM-DD_HH-MM-SS>/   <- post mais recente
                post_<conta>_1_<...>.jpg | .webp | .mp4   (carrossel: _1, _2, ...)
                post_<conta>_1_<...>.txt                  (legenda)
            post_<conta>_2_<AAAA-MM-DD_HH-MM-SS>/

Uso: veja o README.md ou rode com --help.
"""
import argparse
from itertools import islice
from pathlib import Path

import instaloader
from instaloader.exceptions import InstaloaderException, LoginRequiredException

from insta_comum import argumentos_comuns, pausar, preparar

MAX_FIXADOS = 3  # o Instagram deixa fixar até 3 posts no topo do perfil


def ultimos_posts(perfil: instaloader.Profile, n: int) -> list:
    # Posts fixados aparecem primeiro mesmo sendo antigos: pega alguns a mais e ordena por data.
    candidatos = list(islice(perfil.get_posts(), n + MAX_FIXADOS))
    candidatos.sort(key=lambda p: p.date_utc, reverse=True)
    return candidatos[:n]


def baixar_conta(L: instaloader.Instaloader, perfil: instaloader.Profile, n: int, saida: Path) -> int:
    baixados = 0
    posts = ultimos_posts(perfil, n)
    if not posts:
        print("    nenhum post disponível")
        return 0
    for ordem, post in enumerate(posts, start=1):
        nome = f"post_{perfil.username}_{ordem}_{post.date_local:%Y-%m-%d_%H-%M-%S}"
        destino = saida / perfil.username / nome
        if destino.is_dir() and any(destino.iterdir()):
            print(f"    {nome} já existe, pulando")
            continue
        L.filename_pattern = nome
        L.download_post(post, target=destino)  # Path: o instaloader usa o caminho como está
        print(f"    {nome} baixado")
        baixados += 1
    return baixados


def main() -> None:
    ap = argparse.ArgumentParser(description="Baixa os últimos posts das contas que você segue.")
    argumentos_comuns(ap, pausa_padrao=6.0)
    ap.add_argument("--posts", type=int, default=2, help="posts por conta (padrão: 2)")
    ap.add_argument("--saida", type=Path, default=Path("downloads"), help="pasta de destino (padrão: downloads)")
    args = ap.parse_args()

    L, usuario, perfis, total = preparar(
        args,
        dirname_pattern="{target}",
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        post_metadata_txt_pattern="{caption}",
    )
    print(f"{total} contas. Baixando {args.posts} posts de cada uma em '{args.saida}/'.\n")

    falhas = []
    baixados = 0
    try:
        for i, perfil in enumerate(perfis, start=1):
            print(f"[{i}/{total}] @{perfil.username}")
            try:
                baixados += baixar_conta(L, perfil, args.posts, args.saida)
            except LoginRequiredException:
                raise
            except (InstaloaderException, OSError) as e:
                print(f"    erro: {e}")
                falhas.append((perfil.username, str(e)))
            pausar(args.pausa)
    except KeyboardInterrupt:
        print("\nInterrompido. Rode de novo para continuar: o que já foi baixado é pulado.")
    except LoginRequiredException:
        print("\nA sessão caiu no meio do caminho. Rode de novo para logar e continuar.")
    except InstaloaderException as e:
        print(f"\nErro ao buscar a lista de contas: {e}\nRode de novo mais tarde para continuar.")

    print(f"\nPronto: {baixados} posts novos em '{args.saida}/'.")
    if falhas:
        print(f"{len(falhas)} contas com erro:")
        for nome, erro in falhas:
            print(f"  @{nome}: {erro}")


if __name__ == "__main__":
    main()
