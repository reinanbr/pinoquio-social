#!/usr/bin/env python3
"""
Lê TODOS os posts do feed de cada conta que você segue e salva num JSON, por conta, os
posts com mais curtidas e os com mais comentários, além das médias.

Arquivos gerados:
    analise_posts.json        resultado final (reescrito após cada conta, então já dá para
                              abrir enquanto roda)
    analise_cache/<conta>.json números de cada post lido; permite retomar uma conta grande do
                              ponto onde parou e refazer o ranking sem consultar o Instagram de novo

Contas já analisadas por completo são puladas nas próximas execuções (use --refazer para
buscar os números de novo). Uso: veja o README.md ou rode com --help.
"""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import instaloader
from instaloader.exceptions import InstaloaderException, InvalidArgumentException, LoginRequiredException
from instaloader.nodeiterator import FrozenNodeIterator

from insta_comum import argumentos_comuns, pausar, preparar

TIPOS = {1: "foto", 2: "video", 8: "carrossel"}
SALVAR_A_CADA = 120  # posts: de quanto em quanto o progresso de uma conta grande é gravado


def agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def gravar_json(caminho: Path, dados) -> None:
    # Grava num temporário e troca no fim: uma interrupção no meio nunca deixa o JSON pela metade.
    tmp = caminho.with_name(caminho.name + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, caminho)


def ler_json(caminho: Path) -> Optional[dict]:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def metricas(post: instaloader.Post) -> dict:
    """Números de um post, tirados do que já veio na listagem do perfil.

    Não usa post.comments do instaloader: com os dados dessa listagem ele faria uma
    requisição extra por post, o que multiplicaria o tempo e o risco de bloqueio."""
    no = post._node
    m = no.get("iphone_struct") or {}
    curtidas = m.get("like_count", (no.get("edge_media_preview_like") or {}).get("count"))
    comentarios = m.get("comment_count", no.get("comments"))
    visualizacoes = next((m[k] for k in ("play_count", "ig_play_count", "view_count")
                          if m.get(k) is not None), no.get("video_view_count"))
    return {
        "shortcode": post.shortcode,
        "url": f"https://www.instagram.com/p/{post.shortcode}/",
        "data": post.date_local.isoformat(timespec="seconds"),
        "tipo": TIPOS.get(m.get("media_type"), post.typename),
        "reel": m.get("product_type") == "clips",
        "curtidas": curtidas,
        "comentarios": comentarios,
        "visualizacoes": visualizacoes,
        # O dono escondeu as curtidas: o número pode vir zerado ou impreciso.
        "curtidas_ocultas": bool(m.get("like_and_view_counts_disabled")),
        "legenda": (post.caption or "")[:200],
    }


def _cache_serve(cache: Optional[dict], max_posts: Optional[int]) -> bool:
    """Se uma análise completa já gravada cobre o limite de posts pedido agora."""
    if not cache or not cache.get("completo"):
        return False
    feito = cache.get("max_posts")
    return feito is None or (max_posts is not None and feito >= max_posts)


def analisar_conta(perfil: instaloader.Profile, pasta_cache: Path, max_posts: Optional[int],
                   refazer: bool) -> Tuple[dict, bool]:
    """Lê os posts da conta e grava o cache dela. Devolve (dados, se consultou o Instagram)."""
    arq = pasta_cache / f"{perfil.username}.json"
    cache = None if refazer else ler_json(arq)
    if _cache_serve(cache, max_posts):
        return cache, False

    posts = perfil.get_posts()
    coletados = {}
    retomado = False
    if cache and not cache.get("completo") and cache.get("iterador") and cache.get("max_posts") == max_posts:
        try:
            posts.thaw(FrozenNodeIterator(**cache["iterador"]))
            coletados = {p["shortcode"]: p for p in cache.get("posts", [])}
            retomado = True
            print(f"    retomando: {len(coletados)} posts já lidos antes")
        except (InvalidArgumentException, TypeError):
            pass  # progresso salvo não serve mais (ex.: outra versão do instaloader): começa do zero

    dados = {
        "username": perfil.username,
        "id": perfil.userid,
        "posts_no_perfil": perfil.mediacount,
        "max_posts": max_posts,
        "completo": False,
        "atualizado_em": None,
        "posts": [],
        "iterador": None,
    }

    def salvar(completo: bool) -> None:
        dados["posts"] = list(coletados.values())
        dados["completo"] = completo
        dados["iterador"] = None if completo else posts.freeze()._asdict()
        dados["atualizado_em"] = agora()
        gravar_json(arq, dados)

    novos = 0
    try:
        for post in posts:
            coletados[post.shortcode] = metricas(post)
            novos += 1
            if max_posts and len(coletados) >= max_posts:
                break
            if novos % SALVAR_A_CADA == 0:
                salvar(False)
                print(f"    {len(coletados)} posts lidos...")
    except KeyboardInterrupt:
        if coletados:
            salvar(False)
        raise
    except Exception:
        if retomado and novos == 0:
            arq.unlink(missing_ok=True)  # a retomada em si falhou: a próxima execução começa do zero
        elif coletados:
            salvar(False)
        raise
    salvar(True)
    return dados, True


def resumir(dados: dict, top: int) -> dict:
    posts = dados["posts"]
    com_curtidas = [p for p in posts if p["curtidas"] is not None]
    com_comentarios = [p for p in posts if p["comentarios"] is not None]

    def media(valores: list) -> Optional[float]:
        return round(sum(valores) / len(valores), 1) if valores else None

    return {
        "status": "ok" if posts else "sem_posts",
        "posts_no_perfil": dados["posts_no_perfil"],
        "posts_analisados": len(posts),
        "limite_de_posts": dados["max_posts"],
        "media_curtidas": media([p["curtidas"] for p in com_curtidas]),
        "media_comentarios": media([p["comentarios"] for p in com_comentarios]),
        "mais_curtidos": sorted(com_curtidas, key=lambda p: p["curtidas"], reverse=True)[:top],
        "mais_comentados": sorted(com_comentarios, key=lambda p: p["comentarios"], reverse=True)[:top],
        "analisado_em": dados["atualizado_em"],
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Analisa todos os posts das contas que você segue e salva os mais curtidos "
                    "e mais comentados de cada uma em JSON.")
    argumentos_comuns(ap, pausa_padrao=5.0)
    ap.add_argument("--saida", type=Path, default=Path("analise_posts.json"),
                    help="arquivo JSON do resultado (padrão: analise_posts.json)")
    ap.add_argument("--cache", type=Path, default=Path("analise_cache"),
                    help="pasta do progresso por conta (padrão: analise_cache)")
    ap.add_argument("--top", type=int, default=3,
                    help="quantos posts listar em cada ranking por conta (padrão: 3)")
    ap.add_argument("--max-posts", type=int, default=None,
                    help="lê no máximo esse número de posts por conta, os mais recentes (padrão: todos)")
    ap.add_argument("--refazer", action="store_true",
                    help="consulta de novo até as contas já analisadas, para atualizar os números")
    args = ap.parse_args()
    if args.max_posts is not None and args.max_posts < 1:
        ap.error("--max-posts precisa ser 1 ou mais")

    args.cache.mkdir(parents=True, exist_ok=True)
    L, usuario, perfis, total = preparar(
        args, download_pictures=False, download_videos=False, save_metadata=False)

    alcance = f"os {args.max_posts} posts mais recentes" if args.max_posts else "todos os posts"
    resultado = {
        "gerado_em": None,
        "conta": usuario,
        "criterio": f"{alcance} do feed de cada conta; top {args.top} por curtidas e por comentários",
        "resumo": {},
        "contas": {},
    }

    def gravar() -> None:
        contas = list(resultado["contas"].values())
        resultado["gerado_em"] = agora()
        resultado["resumo"] = {
            "contas": len(contas),
            "ok": sum(c["status"] == "ok" for c in contas),
            "sem_posts": sum(c["status"] == "sem_posts" for c in contas),
            "com_erro": sum(c["status"] == "erro" for c in contas),
            "posts_analisados": sum(c.get("posts_analisados", 0) for c in contas),
        }
        gravar_json(args.saida, resultado)

    print(f"{total} contas. Analisando {alcance} de cada uma; resultado em '{args.saida}'.\n")
    try:
        for i, perfil in enumerate(perfis, start=1):
            print(f"[{i}/{total}] @{perfil.username}")
            consultou = True
            try:
                dados, consultou = analisar_conta(perfil, args.cache, args.max_posts, args.refazer)
                r = resumir(dados, args.top)
                resultado["contas"][perfil.username] = r
                if not consultou:
                    print("    já analisada antes (cache)")
                elif r["status"] == "sem_posts":
                    print("    nenhum post disponível")
                else:
                    top_c, top_m = r["mais_curtidos"], r["mais_comentados"]
                    print(f"    {r['posts_analisados']} posts | "
                          f"mais curtido: {top_c[0]['curtidas'] if top_c else '-'} curtidas | "
                          f"mais comentado: {top_m[0]['comentarios'] if top_m else '-'} comentários")
            except LoginRequiredException:
                raise
            except (InstaloaderException, OSError) as e:
                print(f"    erro: {e}")
                resultado["contas"][perfil.username] = {"status": "erro", "erro": str(e)}
            gravar()
            if consultou:
                pausar(args.pausa)
    except KeyboardInterrupt:
        print("\nInterrompido. Rode de novo para continuar: contas prontas são puladas e "
              "a conta que estava no meio retoma de onde parou.")
    except LoginRequiredException:
        print("\nA sessão caiu no meio do caminho. Rode de novo para logar e continuar.")
    except InstaloaderException as e:
        print(f"\nErro ao buscar a lista de contas: {e}\nRode de novo mais tarde para continuar.")

    gravar()
    s = resultado["resumo"]
    print(f"\nPronto: {s['contas']} contas no '{args.saida}' ({s['ok']} com posts, "
          f"{s['sem_posts']} sem posts, {s['com_erro']} com erro), {s['posts_analisados']} posts analisados.")
    erros = {n: c["erro"] for n, c in resultado["contas"].items() if c["status"] == "erro"}
    for nome, erro in erros.items():
        print(f"  @{nome}: {erro}")


if __name__ == "__main__":
    main()
