"""Vídeos verticais (1080x1920, 9:16) para TikTok, Kwai, YouTube Shorts e Reels, com ffmpeg.

- Fotos (e carrosséis) viram um vídeo curto: cada foto com um zoom lento, transições entre
  elas, fundo desfocado da própria foto (nada é cortado) e música.
- Vídeos são adaptados ao formato vertical, e o áudio original é trocado pela música.
- Nada é escrito sobre a imagem: o crédito da conta vai no texto do post (veja textos_en.py).

Trilha: cada música entra com um trecho de menos de 30 s (MAX_TRECHO); se o vídeo for mais
longo, entra outra música, emendada com um cruzamento suave. As músicas vêm de
musicas_top.py (as mais tocadas no mundo) ou, com --musicas-locais, da pasta musicas/; se não
houver nenhuma, são geradas faixas instrumentais originais, sintetizadas aqui mesmo.
"""
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

W, H, FPS = 1080, 1920, 30  # resolução: mude com configurar()
TRANSICAO = 0.4             # segundos de transição entre fotos
SEG_FOTO_UNICA = 7.0        # um post de uma foto só vira um vídeo desta duração
MIN_TOTAL_FOTOS = 7.0       # poucas fotos: cada uma fica mais tempo, até somar isso
MAX_CLIPE_VIDEO = 8.0       # vídeo dentro de um carrossel: no máximo isso de cada um
MAX_ITENS = 10              # no máximo 10 mídias por vídeo montado
TRANSICOES = ["fade", "smoothleft", "smoothup", "circleopen", "dissolve", "slideleft", "fadeblack", "wipeleft"]
EXT_AUDIO = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac"}
MAX_TRECHO = 28.0           # cada música entra com um trecho de menos de 30 s
CRUZAMENTO = 1.0            # segundos em que uma música se mistura com a seguinte

DISPOSITIVO_VAAPI = "/dev/dri/renderD128"
AUDIO = ["-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart"]
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "8M", "-bufsize", "16M",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", str(FPS * 2)]
VAAPI = ["-c:v", "h264_vaapi", "-rc_mode", "VBR", "-b:v", "{bitrate}", "-maxrate", "8M",
         "-r", str(FPS), "-g", str(FPS * 2)]
_codificador = "x264"


def _vaapi_funciona() -> bool:
    if not os.path.exists(DISPOSITIVO_VAAPI):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-vaapi_device", DISPOSITIVO_VAAPI,
                        "-f", "lavfi", "-i", "color=c=black:s=320x240:d=0.2",
                        "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi", "-f", "null", "-"],
                       capture_output=True, text=True)
    return r.returncode == 0


def configurar(resolucao: int = 1080, codificador: str = "auto") -> str:
    """resolucao: largura do vídeo (1080 -> 1080x1920, 720 -> 720x1280).
    codificador: 'vaapi' (placa de vídeo Intel/AMD, bem mais rápido), 'x264' (processador)
    ou 'auto' (vaapi se funcionar). Devolve o codificador escolhido."""
    global W, H, _codificador
    W, H = resolucao, resolucao * 16 // 9
    if codificador == "auto":
        codificador = "vaapi" if _vaapi_funciona() else "x264"
    elif codificador == "vaapi" and not _vaapi_funciona():
        raise SystemExit("O codificador VAAPI não funcionou nesta máquina. Use --codificador x264.")
    _codificador = codificador
    return codificador


def _inicio_cmd() -> list:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if _codificador == "vaapi":
        cmd += ["-vaapi_device", DISPOSITIVO_VAAPI]
    return cmd


def _fim_video() -> str:
    """Último filtro da imagem: envia os quadros para a placa de vídeo, se for o caso."""
    return ",format=nv12,hwupload" if _codificador == "vaapi" else ""


def _codificacao() -> list:
    if _codificador == "vaapi":
        bitrate = "5M" if W >= 1080 else "3M"
        return [x.format(bitrate=bitrate) for x in VAAPI] + AUDIO
    return X264 + AUDIO


def _numero(texto: str, sal: str = "") -> int:
    return int(hashlib.sha1((sal + texto).encode()).hexdigest(), 16)


def _rodar(cmd: list) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        fim = "\n".join(r.stderr.strip().splitlines()[-6:])
        raise RuntimeError(f"ffmpeg falhou:\n{fim}")


def verificar_ffmpeg() -> None:
    for prog in ("ffmpeg", "ffprobe"):
        if not shutil.which(prog):
            raise SystemExit(f"'{prog}' não encontrado. Instale o ffmpeg (ex.: sudo pacman -S ffmpeg).")


# ------------------------------------------------------------------ informações do arquivo

def sondar(caminho: str) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", caminho], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe não conseguiu ler {caminho}")
    d = json.loads(r.stdout)
    video = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError(f"{caminho} não tem imagem")
    largura, altura = int(video["width"]), int(video["height"])
    rotacao = int(video.get("tags", {}).get("rotate", 0) or 0)
    for lado in video.get("side_data_list", []):
        rotacao = int(lado.get("rotation", rotacao) or rotacao)
    if abs(rotacao) % 180 == 90:  # o ffmpeg gira sozinho: as medidas efetivas se invertem
        largura, altura = altura, largura
    duracao = float(d.get("format", {}).get("duration") or video.get("duration") or 0)
    return {
        "largura": largura,
        "altura": altura,
        "duracao": duracao,
        "tem_audio": any(s.get("codec_type") == "audio" for s in d.get("streams", [])),
    }


# ------------------------------------------------------------------ pedaços do filtro

def _compor(entrada: str, k: int, proporcao: float) -> str:
    """Encaixa a imagem em 1080x1920 sem cortar: fundo desfocado da própria imagem."""
    if abs(proporcao - W / H) < 0.01:
        return f"[{entrada}]scale={W}:{H},setsar=1"
    return (f"[{entrada}]split[a{k}][b{k}];"
            f"[a{k}]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
            f"boxblur=10:2,scale={W}:{H},eq=brightness=-0.06[f{k}];"
            f"[b{k}]scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2[p{k}];"
            f"[f{k}][p{k}]overlay=(W-w)/2:(H-h)/2,setsar=1")


def dividir_trilha(duracao: float) -> tuple:
    """(quantas músicas, duração de cada trecho) para cobrir `duracao` com trechos de no
    máximo MAX_TRECHO, todos do mesmo tamanho, emendados com CRUZAMENTO."""
    n = 1
    while (duracao + CRUZAMENTO * (n - 1)) / n > MAX_TRECHO:
        n += 1
    return n, (duracao + CRUZAMENTO * (n - 1)) / n


def _trilha(musicas: list, duracao: float, semente: str, primeiro: int) -> tuple:
    """Entradas do ffmpeg, filtro (saída [aout]) e a lista das músicas usadas.

    Um trecho de menos de 30 s de cada música; vídeo longo leva mais de uma música.
    primeiro: índice da primeira entrada de áudio no comando do ffmpeg."""
    n, trecho = dividir_trilha(duracao)
    entradas, filtros, usadas = [], [], []
    for k, musica in enumerate(escolher_musicas(musicas, semente, n)):
        try:
            tamanho = sondar_audio(musica["arquivo"])
        except RuntimeError:
            tamanho = 0
        folga = max(0.0, tamanho - trecho - 0.3)
        inicio = (_numero(f"{semente}:{k}", "trecho") % 1000) / 1000 * folga
        entradas += ["-stream_loop", "-1", "-ss", f"{inicio:.2f}", "-t", f"{trecho + 0.2:.3f}",
                     "-i", musica["arquivo"]]
        filtros.append(f"[{primeiro + k}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                       f"atrim=duration={trecho:.3f},asetpts=PTS-STARTPTS[m{k}]")
        no_video = k * (trecho - CRUZAMENTO)
        usadas.append({"titulo": musica.get("titulo"), "artista": musica.get("artista"),
                       "link": musica.get("link"), "arquivo": musica["arquivo"],
                       "trecho_da_musica": [round(inicio, 2), round(inicio + trecho, 2)],
                       "no_video": [round(no_video, 2), round(min(duracao, no_video + trecho), 2)]})
    atual = "m0"
    for k in range(1, n):
        filtros.append(f"[{atual}][m{k}]acrossfade=d={CRUZAMENTO}:c1=tri:c2=tri[c{k}]")
        atual = f"c{k}"
    saida = max(0.0, duracao - 1.5)
    filtros.append(f"[{atual}]atrim=duration={duracao:.3f},afade=t=in:d=0.4,"
                   f"afade=t=out:st={saida:.3f}:d=1.5,volume=0.9[aout]")
    return entradas, ";".join(filtros), usadas


def sondar_audio(caminho: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", caminho], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"ffprobe não conseguiu ler {caminho}")
    return float(r.stdout.strip())


# ------------------------------------------------------------------ vídeos

def montar_video(itens: list, saida: Path, musicas: list, max_segundos: float,
                 seg_por_foto: float, semente: str) -> dict:
    """Junta fotos (e trechos de vídeo, mudos) num vídeo vertical com música.

    itens: [{"caminho": str, "tipo": "foto"|"video"}], na ordem do post.
    musicas: as músicas disponíveis; semente (o id do post) decide quais entram."""
    so_fotos = all(i["tipo"] == "foto" for i in itens)
    seg_foto = seg_por_foto
    if so_fotos:
        seg_foto = SEG_FOTO_UNICA if len(itens) == 1 else max(seg_por_foto, MIN_TOTAL_FOTOS / len(itens))

    plano, total = [], 0.0
    for item in itens[:MAX_ITENS]:
        info = sondar(item["caminho"])
        if item["tipo"] == "foto":
            dur = seg_foto
        else:
            dur = min(info["duracao"], MAX_CLIPE_VIDEO)
            if dur < 1.0:
                continue
        acrescimo = dur if not plano else dur - TRANSICAO
        if plano and total + acrescimo > max_segundos:
            break
        plano.append((item, info, dur))
        total += acrescimo
    if not plano:
        raise RuntimeError("nenhuma mídia aproveitável para o vídeo")

    cmd = _inicio_cmd()
    filtros = []
    for k, (item, info, dur) in enumerate(plano):
        proporcao = info["largura"] / info["altura"]
        if item["tipo"] == "foto":
            cmd += ["-i", item["caminho"]]
            quadros = round(dur * FPS)
            if k % 2 == 0:
                zoom = f"1+0.10*on/{quadros}"         # aproxima
            else:
                zoom = f"1.10-0.10*on/{quadros}"      # afasta
            filtros.append(
                _compor(f"{k}:v", k, proporcao)
                + f",scale={W * 3 // 2}:{H * 3 // 2},"
                f"zoompan=z='{zoom}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={quadros}:s={W}x{H}:fps={FPS},"
                f"setsar=1,format=yuv420p[v{k}]")
        else:
            cmd += ["-t", f"{dur:.3f}", "-i", item["caminho"]]
            filtros.append(
                f"[{k}:v]fps={FPS},null[r{k}];" + _compor(f"r{k}", k, proporcao)
                + f",trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=yuv420p[v{k}]")

    anterior, acumulado = "v0", plano[0][2]
    for k in range(1, len(plano)):
        transicao = TRANSICOES[_numero(f"{saida.name}{k}") % len(TRANSICOES)]
        offset = acumulado - TRANSICAO
        filtros.append(f"[{anterior}][v{k}]xfade=transition={transicao}:duration={TRANSICAO}:"
                       f"offset={offset:.3f}[x{k}]")
        anterior, acumulado = f"x{k}", offset + plano[k][2]
    filtros.append(f"[{anterior}]null{_fim_video()}[vout]")

    entradas, filtro_audio, usadas = _trilha(musicas, acumulado, semente, len(plano))
    cmd += entradas
    filtros.append(filtro_audio)

    parcial = saida.with_name(saida.stem + ".parcial.mp4")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[vout]", "-map", "[aout]",
            "-t", f"{acumulado:.3f}", *_codificacao(), str(parcial)]
    _rodar(cmd)
    os.replace(parcial, saida)
    return {"duracao": round(acumulado, 2), "musicas": usadas,
            "midias_usadas": [Path(i["caminho"]).name for i, _, _ in plano]}


def adaptar_video(entrada: str, saida: Path, musicas: list, max_segundos: float, semente: str) -> dict:
    """Deixa um vídeo em 1080x1920, com no máximo max_segundos. O áudio original é
    descartado: o vídeo leva a trilha de músicas, como os de foto."""
    info = sondar(entrada)
    duracao = min(info["duracao"], max_segundos) if info["duracao"] else max_segundos
    cmd = _inicio_cmd() + ["-i", entrada]
    filtros = [_compor("0:v", 0, info["largura"] / info["altura"])
               + f",fps={FPS},format=yuv420p{_fim_video()}[vout]"]
    entradas, filtro_audio, usadas = _trilha(musicas, duracao, semente, 1)
    cmd += entradas
    filtros.append(filtro_audio)
    parcial = saida.with_name(saida.stem + ".parcial.mp4")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[vout]", "-map", "[aout]",
            "-t", f"{duracao:.3f}", *_codificacao(), str(parcial)]
    _rodar(cmd)
    os.replace(parcial, saida)
    return {"duracao": round(duracao, 2), "musicas": usadas, "midias_usadas": [Path(entrada).name]}


def extrair_capa(video: Path, saida: Path) -> None:
    _rodar(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "0.5", "-i", str(video),
            "-frames:v", "1", "-q:v", "3", str(saida)])


# ------------------------------------------------------------------ músicas

PASTA_TOP = "top"  # musicas/top/: as mais tocadas (musicas_top.py), não entram aqui


def listar_musicas(pasta: Path) -> list:
    """Arquivos de áudio da pasta (menos musicas/top/), como [{"arquivo", "titulo", ...}]."""
    if not pasta.is_dir():
        return []
    arquivos = sorted(p for p in pasta.rglob("*") if p.suffix.lower() in EXT_AUDIO and p.is_file()
                      and PASTA_TOP not in p.relative_to(pasta).parts[:1])
    return [{"arquivo": str(p), "titulo": p.stem, "artista": None, "link": None} for p in arquivos]


def garantir_musicas(pasta: Path, quantidade: int = 6) -> list:
    """Músicas da pasta; se não houver nenhuma, gera faixas instrumentais originais."""
    musicas = listar_musicas(pasta)
    if musicas:
        return musicas
    destino = pasta / "geradas"
    destino.mkdir(parents=True, exist_ok=True)
    print(f"Nenhuma música em '{pasta}/': gerando {quantidade} faixas instrumentais em '{destino}/'.")
    for i in range(quantidade):
        gerar_musica(destino / f"faixa_{i + 1:02d}.wav", semente=1000 + i)
    return listar_musicas(pasta)


def escolher_musicas(musicas: list, post_id: str, quantidade: int) -> list:
    """`quantidade` músicas diferentes (repete só se faltar), sempre as mesmas para o mesmo
    post enquanto a lista de músicas não mudar."""
    ordem = random.Random(_numero(post_id, "musica")).sample(musicas, len(musicas))
    return [ordem[i % len(ordem)] for i in range(quantidade)]


_TAXA = 44100


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _pluck(freq: float, dur: float, decaimento: float, brilho: float = 0.35) -> np.ndarray:
    t = np.arange(int(dur * _TAXA)) / _TAXA
    sinal = np.sin(2 * np.pi * freq * t) + brilho * np.sin(4 * np.pi * freq * t)
    envelope = np.exp(-t / decaimento) * np.minimum(1.0, t / 0.005)
    return sinal * envelope


def _somar(trilha: np.ndarray, inicio: float, sinal: np.ndarray, ganho: float) -> None:
    i = int(inicio * _TAXA)
    if i >= len(trilha):
        return
    fim = min(len(trilha), i + len(sinal))
    trilha[i:fim] += ganho * sinal[:fim - i]


def gerar_musica(caminho: Path, semente: int, segundos: float = 32.0) -> None:
    """Faixa instrumental pop simples (bateria, baixo, acordes e arpejo), livre de direitos."""
    rng = np.random.default_rng(semente)
    bpm = int(rng.choice([96, 100, 104, 110, 116, 120]))
    tom = int(rng.integers(0, 12))
    progressao = [[(0, "M"), (7, "M"), (9, "m"), (5, "M")],    # I  V  vi IV
                  [(9, "m"), (5, "M"), (0, "M"), (7, "M")],    # vi IV I  V
                  [(0, "M"), (9, "m"), (5, "M"), (7, "M")],    # I  vi IV V
                  [(0, "M"), (5, "M"), (9, "m"), (7, "M")]][int(rng.integers(0, 4))]
    batida = 60.0 / bpm
    compasso = 4 * batida
    compassos = math.ceil(segundos / compasso)
    n = int(compassos * compasso * _TAXA) + _TAXA
    centro = np.zeros(n)
    acordes = np.zeros(n)
    ruido = np.random.default_rng(semente + 1)

    t_bumbo = np.arange(int(0.35 * _TAXA)) / _TAXA
    fase = 2 * np.pi * np.cumsum(45 + 90 * np.exp(-t_bumbo * 30)) / _TAXA
    bumbo = np.sin(fase) * np.exp(-t_bumbo * 8)
    t_curto = np.arange(int(0.2 * _TAXA)) / _TAXA
    caixa = np.diff(ruido.standard_normal(len(t_curto) + 1)) * np.exp(-t_curto * 18)
    t_chimbal = np.arange(int(0.06 * _TAXA)) / _TAXA
    chimbal = np.diff(ruido.standard_normal(len(t_chimbal) + 1)) * np.exp(-t_chimbal * 60)
    padrao_baixo = [1, 0, 1, 1, 0, 1, 1, 0]

    for c in range(compassos):
        raiz, qualidade = progressao[c % len(progressao)]
        notas = [0, 4, 7] if qualidade == "M" else [0, 3, 7]
        inicio = c * compasso
        # acordes sustentados (pad), levemente desafinados para soar mais cheio
        t = np.arange(int((compasso + 0.3) * _TAXA)) / _TAXA
        env = np.minimum(1.0, t / 0.25) * np.clip((compasso + 0.3 - t) / 0.3, 0, 1)
        pad = sum(np.sin(2 * np.pi * _hz(60 + tom + raiz + nota) * fator * t)
                  for nota in notas for fator in (1.0, 1.004))
        _somar(acordes, inicio, pad * env, 0.045)
        for b in range(4):
            _somar(centro, inicio + b * batida, bumbo, 0.75)
            if b in (1, 3):
                _somar(centro, inicio + b * batida, caixa, 0.10)
        for oitavo in range(8):
            t0 = inicio + oitavo * batida / 2
            if oitavo % 2 == 1:
                _somar(centro, t0, chimbal, 0.06)
            if padrao_baixo[oitavo]:
                _somar(centro, t0, _pluck(_hz(36 + tom + raiz), batida / 2, 0.18, 0.3), 0.32)
            arpejo = [0, 1, 2, 1][oitavo % 4]
            nota = 72 + tom + raiz + notas[arpejo] + (12 if oitavo >= 6 else 0)
            _somar(centro, t0, _pluck(_hz(nota), batida / 2 + 0.2, 0.12), 0.08)

    atraso = int(0.012 * _TAXA)  # acordes um pouco atrasados à direita: som mais aberto
    esquerda = centro + acordes
    direita = centro + np.concatenate([np.zeros(atraso), acordes[:-atraso]])
    estereo = np.stack([esquerda, direita], axis=1)[: int(segundos * _TAXA)]
    estereo = np.tanh(1.2 * estereo) / np.tanh(1.2)
    estereo *= 0.89 / max(1e-9, np.abs(estereo).max())
    dados = (estereo * 32767).astype("<i2").tobytes()
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(_TAXA)
        w.writeframes(dados)
