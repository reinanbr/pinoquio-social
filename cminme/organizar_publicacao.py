#!/usr/bin/env python3
"""
Classifica os posts baixados em downloads/ e deixa tudo pronto para um script de
publicação via ADB rodar depois. Este script NÃO publica nada.

Para cada post:
  1. analisa fotos e vídeos (NudeNet, local) e a legenda;
  2. decide a categoria: todas_as_redes (TikTok, Kwai, YouTube Shorts e Instagram),
     so_instagram ou nenhuma;
  3. gera o vídeo vertical (fotos viram vídeo; todos levam trechos das músicas mais tocadas
     no mundo no lugar do áudio original), a capa, as fotos para carrossel e as legendas
     em inglês com o crédito da conta (o crédito vai só no texto, nunca escrito no vídeo);
  4. atualiza a fila de publicação (publicar/fila.json), uma entrada por post e rede.

Estrutura gerada:
    publicar/
        fila.json                  <- o que o script de publicação lê
        classificacao.json         <- relatório: categoria e motivo de cada post
        todas_as_redes/<conta>/<conta>_<data>/
        so_instagram/<conta>/<conta>_<data>/
        nao_vai/<conta>/<conta>_<data>/    não vai para rede nenhuma: motivo.txt + atalhos
                                           para os arquivos originais (nada é copiado)
            <conta>_<data>.mp4             vídeo 9:16, sem nada escrito por cima
            <conta>_<data>.json            info do post: crédito IG, legenda e título de cada
                                           rede, músicas usadas (o que vai junto com o vídeo)
            <conta>_<data>_capa.jpg
            <conta>_<data>_01.jpg ...      fotos (só posts de foto, para carrossel no Instagram)
            legenda_<rede>.txt             legenda em inglês (titulo_youtube_shorts.txt também)
            post.json                      tudo sobre o post (inclui categoria e motivos)

Uso: veja o README.md ou rode com --help.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import classificador as C
import musicas_top
import textos_en
import video_curto

RAIZ = Path(__file__).resolve().parent
PASTA_POST = re.compile(r"^post_(?P<conta>.+)_(?P<n>\d+)_(?P<data>\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})$")
EXT_FOTO = {".jpg", ".jpeg", ".png", ".webp"}
EXT_VIDEO = {".mp4", ".mov", ".m4v", ".webm"}
CATEGORIAS_PUBLICAVEIS = [C.TODAS, C.SO_INSTA]
PASTA_NAO_VAI = "nao_vai"  # posts que não vão para nenhuma rede (atalhos para os originais)
SALVAR_A_CADA = 10  # posts


# ------------------------------------------------------------------ arquivos auxiliares

def agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ler_json(caminho: Path, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return padrao
    except json.JSONDecodeError as e:
        sys.exit(f"{caminho} não é um JSON válido ({e}). Corrija ou apague o arquivo.")


def gravar_json(caminho: Path, dados, compacto: bool = False) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(caminho.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        if compacto:
            json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)  # troca de uma vez: quem lê nunca pega o arquivo pela metade


def ler_lista(caminho: Path):
    """Lista de contas (uma por linha, # comenta). None se o arquivo não existir."""
    if not caminho.is_file():
        return None
    nomes = set()
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#", 1)[0].strip().lstrip("@").lower()
        if linha:
            nomes.add(linha)
    return nomes


def rel(caminho: Path) -> str:
    return os.path.relpath(caminho, RAIZ)


# ------------------------------------------------------------------ posts baixados

def _indice_carrossel(arquivo: Path, base: str) -> int:
    resto = arquivo.stem[len(base):]
    return int(resto[1:]) if re.fullmatch(r"_\d+", resto) else 0


def encontrar_posts(downloads: Path) -> list:
    """Posts em downloads/<conta>/post_<conta>_<n>_<data>/, sem repetição.

    O mesmo post pode estar em duas pastas (a numeração muda quando a conta publica algo
    novo), então o id é conta + data, e fica a pasta com mais mídias."""
    if not downloads.is_dir():
        sys.exit(f"A pasta '{downloads}' não existe. Rode antes o baixar_posts.py.")
    posts = {}
    for pasta_conta in sorted(p for p in downloads.iterdir() if p.is_dir()):
        conta = pasta_conta.name
        for pasta in sorted(p for p in pasta_conta.iterdir() if p.is_dir()):
            m = PASTA_POST.match(pasta.name)
            if not m:
                continue
            midias = [a for a in pasta.iterdir() if a.suffix.lower() in EXT_FOTO | EXT_VIDEO]
            if not midias:
                continue
            midias.sort(key=lambda a: (_indice_carrossel(a, pasta.name), a.name))
            legendas = sorted(pasta.glob("*.txt"))
            pid = f"{conta}_{m['data']}"
            if pid in posts and len(posts[pid]["midias"]) >= len(midias):
                continue
            posts[pid] = {
                "id": pid,
                "conta": conta,
                "data": m["data"],
                "pasta": pasta,
                "midias": midias,
                "legenda": legendas[0].read_text(encoding="utf-8", errors="replace") if legendas else "",
            }
    # por conta e, dentro de cada conta, do mais recente para o mais antigo
    ordenados = sorted(posts.values(), key=lambda p: p["data"], reverse=True)
    return sorted(ordenados, key=lambda p: p["conta"].lower())


def tipo_midia(arquivo: Path) -> str:
    return "video" if arquivo.suffix.lower() in EXT_VIDEO else "foto"


def assinatura(post: dict) -> list:
    return [[a.name, a.stat().st_size, int(a.stat().st_mtime)] for a in post["midias"]]


# ------------------------------------------------------------------ classificação

class Classificacao:
    def __init__(self, cache_arquivo: Path, refazer: bool):
        self.arquivo = cache_arquivo
        self.cache = {} if refazer else ler_json(cache_arquivo, {})
        self.detector = None
        self.alterado = 0

    def deteccoes(self, post: dict) -> dict:
        """Detecções do NudeNet de cada mídia do post (do cache, quando possível)."""
        sig = assinatura(post)
        guardado = self.cache.get(post["id"])
        if guardado and guardado.get("assinatura") == sig:
            return guardado["itens"]
        if self.detector is None:
            print("Carregando o detector (NudeNet)...")
            self.detector = C.Detector()
        itens = {}
        for midia in post["midias"]:
            tipo = tipo_midia(midia)
            try:
                quadros = self.detector.foto(str(midia)) if tipo == "foto" else self.detector.video(str(midia))
                itens[midia.name] = {"tipo": tipo, "quadros": quadros}
            except Exception as e:  # arquivo corrompido etc.: a mídia fica de fora
                itens[midia.name] = {"tipo": tipo, "erro": str(e)}
        self.cache[post["id"]] = {"assinatura": sig, "itens": itens}
        self.alterado += 1
        if self.alterado % SALVAR_A_CADA == 0:
            self.salvar()
        return itens

    def salvar(self) -> None:
        if self.alterado:
            gravar_json(self.arquivo, self.cache, compacto=True)

    def classificar(self, post: dict, revisao: dict, bloqueio_nome) -> dict:
        resultado = {
            "id": post["id"],
            "conta": post["conta"],
            "data": post["data"],
            "origem": rel(post["pasta"]),
            "categoria": C.NENHUMA,
            "plataformas": [],
            "sensual": False,
            "bloqueio_idade": False,
            "revisao_manual": False,
            "motivos": [],
            "itens": [],
        }
        if bloqueio_nome:
            resultado["bloqueio_idade"] = True
            resultado["motivos"].append(
                f"o nome da conta sugere menor de idade ('{bloqueio_nome}'): nada desta conta é "
                "organizado. Se você conferiu que ela é maior de 18, ponha a conta em maiores_verificadas.txt")
            return resultado

        legenda = C.analisar_legenda(post["legenda"])
        if legenda["bloqueio_idade"]:
            resultado.update(bloqueio_idade=True, motivos=legenda["motivos"])
            return resultado  # nem analisa as imagens

        deteccoes = self.deteccoes(post)
        itens = []
        for midia in post["midias"]:
            d = deteccoes.get(midia.name, {"tipo": tipo_midia(midia), "erro": "não analisado"})
            if "erro" in d:
                itens.append({"arquivo": midia.name, "tipo": d["tipo"], "nivel": None, "erro": d["erro"]})
                continue
            itens.append({"arquivo": midia.name, "tipo": d["tipo"], **C.avaliar_item(d["quadros"], d["tipo"])})
        resultado["itens"] = itens
        validos = [i for i in itens if i["nivel"]]
        if not validos:
            resultado["motivos"].append("nenhuma mídia do post pôde ser lida")
            return resultado

        melhor = min((i["nivel"] for i in validos), key=C.ORDEM.index)
        categoria = C._pior(melhor, legenda["piso"])
        motivos = list(legenda["motivos"])
        for i in validos:
            if not i["motivos"]:
                continue
            if C.ORDEM.index(i["nivel"]) > C.ORDEM.index(categoria):
                motivos.append(f"{i['arquivo']} fica de fora ({i['nivel']}): {'; '.join(i['motivos'])}")
            elif i["nivel"] == categoria:
                motivos += [f"{i['arquivo']}: {m}" for m in i["motivos"]]
        manual = revisao.get(post["id"])
        if manual:
            if manual not in C.ORDEM:
                print(f"    revisao.json: '{manual}' não é uma categoria válida ({', '.join(C.ORDEM)}); ignorado")
            else:
                categoria = manual
                resultado["revisao_manual"] = True
                motivos = [f"categoria definida à mão em revisao.json ({manual})"]
                for i in validos:  # a revisão vale para o post inteiro
                    i["nivel"] = manual
        resultado.update(categoria=categoria, plataformas=C.PLATAFORMAS[categoria], motivos=motivos)
        usados = [i for i in validos if C.ORDEM.index(i["nivel"]) <= C.ORDEM.index(categoria)]
        resultado["sensual"] = any(i.get("sensual") for i in usados)
        return resultado


# ------------------------------------------------------------------ pasta de publicação

def pasta_do_post(saida: Path, categoria: str, post: dict) -> Path:
    return saida / categoria / post["conta"] / post["id"]


def arrumar_pasta(saida: Path, post: dict, categoria: str) -> None:
    """Tira o post de outra categoria (se a classificação mudou desde a última vez)."""
    destino = pasta_do_post(saida, categoria, post) if categoria != C.NENHUMA else None
    for outra in CATEGORIAS_PUBLICAVEIS:
        antiga = pasta_do_post(saida, outra, post)
        if outra == categoria or not antiga.exists():
            continue
        if destino and not destino.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(antiga), str(destino))
        else:
            shutil.rmtree(antiga)
        try:
            antiga.parent.rmdir()  # pasta da conta vazia
        except OSError:
            pass


def atualizar_nao_vai(saida: Path, post: dict, resultado: dict) -> None:
    """Post que não vai para nenhuma rede: pasta com o motivo e atalhos para os originais.

    Posts bloqueados por possível menor de idade não entram aqui (só no relatório)."""
    pasta = saida / PASTA_NAO_VAI / post["conta"] / post["id"]
    if pasta.exists():
        shutil.rmtree(pasta)  # só atalhos e o motivo.txt: os originais não são tocados
    if resultado["categoria"] != C.NENHUMA or resultado["bloqueio_idade"]:
        try:
            pasta.parent.rmdir()  # pasta da conta vazia
        except OSError:
            pass
        return
    pasta.mkdir(parents=True)
    for midia in post["midias"]:
        (pasta / midia.name).symlink_to(os.path.relpath(midia.resolve(), pasta.resolve()))
    linhas = [f"Post: {post['id']}", f"Original: {rel(post['pasta'])}", "",
              "Não vai para nenhuma rede. Motivos:"]
    linhas += [f"  - {m}" for m in resultado["motivos"]] or ["  - (sem motivo registrado)"]
    linhas += ["", "Se o detector errou, ponha no revisao.json:",
               f'  "{post["id"]}": "todas_as_redes"   (ou "so_instagram")',
               "e rode o organizar_publicacao.py de novo."]
    (pasta / "motivo.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")


def preparar_post(post: dict, resultado: dict, saida: Path, musicas: list, opcoes: dict,
                  refazer: bool = False) -> None:
    categoria = resultado["categoria"]
    pasta = pasta_do_post(saida, categoria, post)
    pasta.mkdir(parents=True, exist_ok=True)
    pid, conta = post["id"], post["conta"]

    usados = [i for i in resultado["itens"]
              if i["nivel"] and C.ORDEM.index(i["nivel"]) <= C.ORDEM.index(categoria)]
    por_nome = {m.name: m for m in post["midias"]}
    midias_video = [{"caminho": str(por_nome[i["arquivo"]]), "tipo": i["tipo"]} for i in usados]

    anterior = ler_json(pasta / "post.json", {})
    video = pasta / f"{pid}.mp4"
    capa = pasta / f"{pid}_capa.jpg"
    pedido = {"midias": [i["arquivo"] for i in usados], **opcoes}
    # Todo vídeo leva música; um vídeo pronto sem nenhuma ainda tem o áudio original: refaz.
    sem_musica = not anterior.get("video_info", {}).get("musicas")
    if (refazer or not video.exists() or not capa.exists() or sem_musica
            or anterior.get("pedido_video") != pedido):
        if len(midias_video) == 1 and midias_video[0]["tipo"] == "video":
            info = video_curto.adaptar_video(midias_video[0]["caminho"], video, musicas,
                                             opcoes["max_segundos"], pid)
        else:
            info = video_curto.montar_video(midias_video, video, musicas, opcoes["max_segundos"],
                                            opcoes["seg_por_foto"], pid)
        video_curto.extrair_capa(video, capa)
        info["musicas"] = [{**m, "arquivo": rel(Path(m["arquivo"]))} for m in info["musicas"]]
    else:
        info = anterior["video_info"]

    # fotos originais para carrossel no Instagram (só posts só de fotos; com vídeo, vai como reel)
    fotos = []
    for velha in pasta.glob(f"{pid}_[0-9][0-9].jpg"):
        velha.unlink()
    so_fotos = all(i["tipo"] == "foto" for i in usados)
    for n, i in enumerate((i for i in usados if so_fotos), start=1):
        origem = por_nome[i["arquivo"]]
        destino = pasta / f"{pid}_{n:02d}.jpg"
        if origem.suffix.lower() in (".jpg", ".jpeg"):
            shutil.copy2(origem, destino)
        else:
            _converter_jpg(origem, destino)
        fotos.append(destino)

    textos = textos_en.textos_do_post(pid, conta, resultado["plataformas"])
    for velho in pasta.glob("legenda_*.txt"):
        velho.unlink()
    for velho in pasta.glob("titulo_*.txt"):
        velho.unlink()
    for plataforma, t in textos.items():
        (pasta / f"legenda_{plataforma}.txt").write_text(t["legenda"] + "\n", encoding="utf-8")
        if "titulo" in t:
            (pasta / f"titulo_{plataforma}.txt").write_text(t["titulo"] + "\n", encoding="utf-8")

    # Info do post: o que acompanha o vídeo na publicação (o crédito vai aqui, não no vídeo).
    info_post = f"{pid}.json"
    gravar_json(pasta / info_post, {
        "id": pid,
        "conta": conta,
        "credito": f"@{conta}",
        "plataformas": resultado["plataformas"],
        "sensual": resultado["sensual"],
        "video": video.name,
        "capa": capa.name,
        "fotos": [f.name for f in fotos],
        "duracao": info["duracao"],
        "musicas": [{k: v for k, v in m.items() if k != "arquivo"} for m in info["musicas"]],
        "textos": textos,
    })

    gravar_json(pasta / "post.json", {
        "id": pid,
        "conta": conta,
        "credito": f"@{conta}",
        "data_original": post["data"],
        "origem": rel(post["pasta"]),
        "categoria": categoria,
        "plataformas": resultado["plataformas"],
        "sensual": resultado["sensual"],
        "revisao_manual": resultado["revisao_manual"],
        "motivos": resultado["motivos"],
        "video": video.name,
        "info": info_post,
        "capa": capa.name,
        "fotos": [f.name for f in fotos],
        "video_info": info,
        "textos": textos,
        "pedido_video": pedido,
        "preparado_em": anterior.get("preparado_em") if anterior.get("pedido_video") == pedido else agora(),
    })


def _converter_jpg(origem: Path, destino: Path) -> None:
    import cv2
    imagem = cv2.imread(str(origem), cv2.IMREAD_COLOR)
    if imagem is None:
        raise RuntimeError(f"não deu para converter {origem.name} para JPG")
    cv2.imwrite(str(destino), imagem, [cv2.IMWRITE_JPEG_QUALITY, 95])


# ------------------------------------------------------------------ fila de publicação

CAMPOS_DA_FILA = {"id", "post_id", "plataforma", "conta", "credito", "categoria",
                  "sensual", "pasta", "video", "info", "capa", "fotos", "titulo", "legenda", "musicas",
                  "data_original"}
CAMPOS_RETIRADOS = {"perfil_instagram"}  # versões antigas punham; não são do script de publicação


def montar_fila(saida: Path) -> dict:
    """Refaz a fila a partir dos post.json em disco, mantendo o status já gravado pelo
    script de publicação (status, publicado_em e qualquer outro campo que ele acrescentar)."""
    arquivo = saida / "fila.json"
    antiga = {e["id"]: e for e in ler_json(arquivo, {}).get("itens", [])}

    posts = []
    for categoria in CATEGORIAS_PUBLICAVEIS:
        for pj in sorted((saida / categoria).glob("*/*/post.json")):
            dados = ler_json(pj, None)
            if dados and (pj.parent / dados["video"]).exists():
                posts.append((pj.parent, dados))

    # Intercala as contas (uma de cada vez) para não publicar várias da mesma garota em
    # sequência; dentro de cada conta, do post mais recente para o mais antigo.
    por_conta = {}
    for pasta, dados in sorted(posts, key=lambda x: x[1]["data_original"], reverse=True):
        por_conta.setdefault(dados["conta"], []).append((pasta, dados))
    ordem_contas = sorted(por_conta, key=lambda c: hashlib.sha1(c.encode()).hexdigest())
    intercalados = []
    rodada = 0
    while any(rodada < len(por_conta[c]) for c in ordem_contas):
        intercalados += [por_conta[c][rodada] for c in ordem_contas if rodada < len(por_conta[c])]
        rodada += 1

    itens, vistos = [], set()
    for pasta, dados in intercalados:
        for plataforma in dados["plataformas"]:
            texto = dados["textos"][plataforma]
            entrada = {
                "id": f"{dados['id']}:{plataforma}",
                "post_id": dados["id"],
                "plataforma": plataforma,
                "conta": dados["conta"],
                "credito": dados["credito"],
                "categoria": dados["categoria"],
                "sensual": dados["sensual"],
                "data_original": dados["data_original"],
                "pasta": rel(pasta),
                "video": rel(pasta / dados["video"]),
                "info": rel(pasta / dados["info"]) if dados.get("info") else None,
                "capa": rel(pasta / dados["capa"]),
                "fotos": [rel(pasta / f) for f in dados["fotos"]] if plataforma == "instagram" else [],
                "titulo": texto.get("titulo"),
                "legenda": texto["legenda"],
                "musicas": [f"{m['titulo']} - {m['artista']}" if m.get("artista") else m.get("titulo")
                            for m in dados.get("video_info", {}).get("musicas", [])],
                "status": "pendente",
                "publicado_em": None,
            }
            velha = antiga.get(entrada["id"])
            if velha:
                for chave, valor in velha.items():
                    if chave not in CAMPOS_DA_FILA | CAMPOS_RETIRADOS:
                        entrada[chave] = valor
            itens.append(entrada)
            vistos.add(entrada["id"])

    # Já publicado numa rede que a nova classificação não permite: fica na fila com aviso.
    for chave, velha in antiga.items():
        if chave not in vistos and velha.get("status", "pendente") != "pendente":
            velha["atencao"] = ("já publicado, mas o post saiu desta rede na classificação atual "
                                "(ou foi apagado da pasta): confira se deve ser removido")
            itens.append(velha)

    fila = {
        "gerado_em": agora(),
        "observacao": ("Caminhos relativos à pasta do projeto. O script de publicação deve mudar "
                       "'status' para 'publicado' (e preencher 'publicado_em'); esses campos, e "
                       "qualquer outro que ele acrescentar, são mantidos quando a fila é refeita."),
        "resumo": {p: sum(1 for e in itens if e["plataforma"] == p and e.get("status") == "pendente")
                   for p in C.PLATAFORMAS[C.TODAS]},
        "itens": itens,
    }
    gravar_json(arquivo, fila)
    return fila


def retirar_contas_nao_autorizadas(saida: Path, autorizadas: set, relatorio: dict) -> None:
    """Conta que saiu de contas_autorizadas.txt: some da pasta de publicação e da fila
    (o que já foi publicado continua na fila, com aviso)."""
    for categoria in CATEGORIAS_PUBLICAVEIS + [PASTA_NAO_VAI]:
        pasta = saida / categoria
        if not pasta.is_dir():
            continue
        for pasta_conta in sorted(p for p in pasta.iterdir() if p.is_dir()):
            if pasta_conta.name.lower() not in autorizadas:
                print(f"@{pasta_conta.name} não está mais nas autorizadas: retirando de {rel(pasta)}/")
                shutil.rmtree(pasta_conta)
    for pid in [pid for pid, r in relatorio.items() if r["conta"].lower() not in autorizadas]:
        del relatorio[pid]


# ------------------------------------------------------------------ principal

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Classifica os posts baixados e prepara vídeos, legendas em inglês e a fila "
                    "de publicação para TikTok, Kwai, YouTube Shorts e Instagram.")
    ap.add_argument("--downloads", type=Path, default=RAIZ / "downloads", help="posts baixados (padrão: downloads)")
    ap.add_argument("--saida", type=Path, default=RAIZ / "publicar", help="pasta de saída (padrão: publicar)")
    ap.add_argument("--contas", help="só essas contas, separadas por vírgula")
    ap.add_argument("--autorizadas", type=Path, default=RAIZ / "contas_autorizadas.txt",
                    help="se o arquivo existir, só as contas listadas nele são organizadas "
                         "(padrão: contas_autorizadas.txt)")
    ap.add_argument("--maiores", type=Path, default=RAIZ / "maiores_verificadas.txt",
                    help="contas cuja maioridade você conferiu (padrão: maiores_verificadas.txt)")
    ap.add_argument("--revisao", type=Path, default=RAIZ / "revisao.json",
                    help="categorias definidas à mão por post (padrão: revisao.json)")
    ap.add_argument("--musicas", type=Path, default=RAIZ / "musicas", help="pasta de músicas (padrão: musicas)")
    ap.add_argument("--musicas-locais", action="store_true",
                    help="usa só os arquivos da pasta de músicas (ex.: livres de direitos), sem baixar "
                         "as mais tocadas no mundo")
    ap.add_argument("--atualizar-musicas", action="store_true",
                    help="baixa já a lista das mais tocadas, sem esperar os 7 dias")
    ap.add_argument("--max-segundos", type=float, default=60, help="duração máxima dos vídeos (padrão: 60)")
    ap.add_argument("--seg-por-foto", type=float, default=2.5, help="segundos de cada foto no vídeo (padrão: 2.5)")
    ap.add_argument("--resolucao", type=int, choices=[720, 1080], default=1080,
                    help="largura dos vídeos: 1080 (1080x1920, padrão) ou 720 (720x1280, ~2x mais rápido)")
    ap.add_argument("--codificador", choices=["auto", "vaapi", "x264"], default="auto",
                    help="vaapi usa a placa de vídeo (bem mais rápido); auto (padrão) usa se funcionar")
    ap.add_argument("--so-classificar", action="store_true",
                    help="só gera publicar/classificacao.json, sem vídeos nem fila (bom para conferir)")
    ap.add_argument("--limite", type=int, help="processa só os N primeiros posts (para testar)")
    ap.add_argument("--refazer", action="store_true", help="analisa e gera os vídeos de novo, ignorando o cache")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # mostra o progresso mesmo com a saída num arquivo

    if not args.so_classificar:
        video_curto.verificar_ffmpeg()
        codificador = video_curto.configurar(args.resolucao, args.codificador)
        print(f"Vídeos em {video_curto.W}x{video_curto.H}, codificador {codificador}"
              f"{' (placa de vídeo)' if codificador == 'vaapi' else ' (processador)'}.")

    posts = encontrar_posts(args.downloads)
    contas_baixadas = {p["conta"].lower() for p in posts}

    autorizadas = ler_lista(args.autorizadas)
    fora_da_lista = set()
    if autorizadas is None:
        print(f"Aviso: '{args.autorizadas.name}' não existe, então TODAS as {len(contas_baixadas)} contas "
              "baixadas serão organizadas. Para limitar às contas que combinaram a divulgação, "
              "crie o arquivo com uma conta por linha.\n")
    else:
        fora_da_lista = contas_baixadas - autorizadas
        faltando = autorizadas - contas_baixadas
        posts = [p for p in posts if p["conta"].lower() in autorizadas]
        print(f"{len(autorizadas)} contas autorizadas em '{args.autorizadas.name}'; "
              f"{len(fora_da_lista)} contas baixadas ficam de fora.")
        if faltando:
            print(f"Sem posts baixados: {', '.join(sorted(faltando))}")
    if args.contas:
        filtro = {c.strip().lstrip("@").lower() for c in args.contas.split(",") if c.strip()}
        posts = [p for p in posts if p["conta"].lower() in filtro]
    if args.limite:
        posts = posts[:args.limite]

    maiores = ler_lista(args.maiores) or set()
    revisao = ler_json(args.revisao, {})
    saida = args.saida
    saida.mkdir(parents=True, exist_ok=True)
    classificacao = Classificacao(saida / ".cache" / "deteccoes.json", args.refazer)
    relatorio_arquivo = saida / "classificacao.json"
    relatorio = ler_json(relatorio_arquivo, {}).get("posts", {})
    if autorizadas is not None and not args.so_classificar:
        retirar_contas_nao_autorizadas(saida, autorizadas, relatorio)
    if not posts:
        if not args.so_classificar and (saida / "fila.json").exists():
            montar_fila(saida)
        sys.exit("Nenhum post para processar.")

    musicas, trilha = [], None
    if not args.so_classificar:
        if not args.musicas_locais:
            musicas = musicas_top.carregar(args.musicas / video_curto.PASTA_TOP, args.atualizar_musicas)
            trilha = "top_mundo"
            if musicas:
                print(f"Trilha: {len(musicas)} músicas mais tocadas no mundo ({musicas_top.FONTE}).")
        if not musicas:
            if not args.musicas_locais:
                print("Usando as músicas da pasta local; rode de novo com internet para trocar "
                      "pelas mais tocadas (esses vídeos serão refeitos).")
            musicas = video_curto.garantir_musicas(args.musicas)
            trilha = "locais"
    # Mudar qualquer valor daqui faz o vídeo do post ser gerado de novo.
    opcoes = {"max_segundos": args.max_segundos, "seg_por_foto": args.seg_por_foto,
              "resolucao": args.resolucao,
              "trilha": f"{trilha}:trechos de até {video_curto.MAX_TRECHO:g}s"}

    print(f"{len(posts)} posts de {len({p['conta'] for p in posts})} contas.\n")
    falhas = []
    try:
        for n, post in enumerate(posts, start=1):
            bloqueio_nome = None
            if post["conta"].lower() not in maiores:
                bloqueio_nome = C.menor_no_nome(post["conta"])
            r = classificacao.classificar(post, revisao, bloqueio_nome)
            relatorio[post["id"]] = r
            motivo = f" ({r['motivos'][0]})" if r["motivos"] else ""
            print(f"[{n}/{len(posts)}] {post['id']}: {r['categoria']}{' · sensual' if r['sensual'] else ''}{motivo}")
            if args.so_classificar:
                continue
            arrumar_pasta(saida, post, r["categoria"])
            atualizar_nao_vai(saida, post, r)
            if r["categoria"] == C.NENHUMA:
                continue
            try:
                preparar_post(post, r, saida, musicas, opcoes, args.refazer)
            except (RuntimeError, OSError) as e:
                print(f"    erro ao preparar: {e}")
                falhas.append((post["id"], str(e)))
                shutil.rmtree(pasta_do_post(saida, r["categoria"], post), ignore_errors=True)
            if n % SALVAR_A_CADA == 0:
                gravar_json(relatorio_arquivo, {"gerado_em": agora(), "posts": relatorio})
    except KeyboardInterrupt:
        print("\nInterrompido. Rode o mesmo comando de novo para continuar de onde parou.")
    finally:
        classificacao.salvar()
        resumo = {c: sum(1 for r in relatorio.values() if r["categoria"] == c) for c in C.ORDEM}
        resumo["bloqueio_idade"] = sum(1 for r in relatorio.values() if r["bloqueio_idade"])
        gravar_json(relatorio_arquivo, {
            "gerado_em": agora(),
            "resumo": resumo,
            "contas_fora_da_lista_de_autorizadas": sorted(fora_da_lista),
            "posts": relatorio,
        })

    print(f"\nClassificação ({rel(relatorio_arquivo)}):")
    print(f"  todas as redes (TikTok, Kwai, Shorts, Instagram): {resumo[C.TODAS]}")
    print(f"  só Instagram: {resumo[C.SO_INSTA]}")
    print(f"  nenhuma: {resumo[C.NENHUMA]}  (das quais por possível menor de idade: {resumo['bloqueio_idade']})")
    if not args.so_classificar:
        print(f"Pastas: {rel(saida / C.TODAS)}/, {rel(saida / C.SO_INSTA)}/ e {rel(saida / PASTA_NAO_VAI)}/")
    if falhas:
        print(f"\n{len(falhas)} posts com erro ao gerar o vídeo:")
        for pid, erro in falhas:
            print(f"  {pid}: {erro.splitlines()[-1] if erro else ''}")
    if not args.so_classificar:
        fila = montar_fila(saida)
        print(f"\nFila de publicação ({rel(saida / 'fila.json')}), pendentes por rede:")
        for plataforma, qtd in fila["resumo"].items():
            print(f"  {plataforma}: {qtd}")


if __name__ == "__main__":
    main()
