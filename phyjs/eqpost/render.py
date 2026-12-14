"""Renderização (Manim) + pós-produção (ffmpeg): barra de progresso, trilha, capa."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from eqpost.config import CACHE, resolver
from eqpost.narracao import Narrador

QUALIDADES = {"baixa": (540, 960), "media": (720, 1280)}
EXT_AUDIO = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac"}


def resolucao(cfg: dict, qualidade: str) -> tuple[int, int, int]:
    v = cfg["video"]
    w, h = QUALIDADES.get(qualidade, (v["largura"], v["altura"]))
    return w, h, int(v["fps"])


def sondar(arq: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(arq)],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def duracao(arq: Path) -> float:
    return float(sondar(arq)["format"]["duration"])


def tem_audio(arq: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in sondar(arq).get("streams", []))


FAMOSA_PESO = 1.5   # uma faixa famosa precisa de 1,5× mais posts de intervalo que as outras


def _creditos(pasta: Path) -> dict:
    try:
        return json.loads((pasta / "creditos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def historico_trilhas(saida: Path, ate: str, exceto: Path | None = None, n: int = 16) -> list[str]:
    """Arquivos de trilha dos últimos pacotes gerados até a data `ate` (AAAA-MM-DD), do mais antigo
    ao mais novo (data da pasta, depois a hora em que foi gerado)."""
    regs = []
    for p in saida.glob("20??-??-??_*"):
        if p.name[:10] > ate or (exceto is not None and p.resolve() == exceto.resolve()):
            continue
        leg = p / "legendas.json"
        try:
            regs.append((p.name[:10], leg.stat().st_mtime, json.loads(leg.read_text(encoding="utf-8"))["trilha"]["arquivo"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return [a for *_, a in sorted(regs)][-n:]


def rodizio(faixas: list[Path], historico: list[str], semente: str, creditos: dict | None = None) -> Path:
    """Alterna as faixas (pedido do usuário em 13/12/2026: antes era sorteio fixo pela semente e
    Tick-Tock/Cornfield Chase se repetiam): vence a que está há mais posts sem tocar; as marcadas
    "famosa" em creditos.json precisam de FAMOSA_PESO× esse intervalo; "grupo" junta arquivos da
    mesma peça (outra gravação). Empate: sorteio estável pela semente."""
    cred = creditos or {}
    grupo = lambda nome: (cred.get(nome) or {}).get("grupo") or nome
    hist = [grupo(h) for h in historico]

    def nota(f: Path) -> float:
        g = grupo(f.name)
        idade = next((len(hist) - i for i in range(len(hist) - 1, -1, -1) if hist[i] == g), 1000 + len(hist))
        return idade / (FAMOSA_PESO if (cred.get(f.name) or {}).get("famosa") else 1.0)

    return max(faixas, key=lambda f: (nota(f), hashlib.sha1(f"{semente}:{f.name}".encode()).hexdigest()))


def escolher_musica(cfg: dict, semente: str, pasta_pacote: Path | None = None, data: str | None = None,
                    fixa: str | None = None) -> Path | None:
    pasta = resolver(cfg["audio"]["musica_dir"])
    if not pasta.is_dir():
        return None
    faixas = sorted(p for p in pasta.iterdir() if p.suffix.lower() in EXT_AUDIO)
    if not faixas:
        return None
    if fixa:   # `trilha:` do roteiro (14/12/2026: o Wien refeito pediu outra faixa da pasta)
        cred = _creditos(pasta)
        alvo = fixa.casefold().strip()
        for f in faixas:
            if alvo in (f.name.casefold(), f.stem.casefold(), str((cred.get(f.name) or {}).get("titulo", "")).casefold()):
                return f
        raise RuntimeError(f"trilha '{fixa}' do roteiro não está em {pasta}")
    hist = historico_trilhas(resolver(cfg["saida"]["pasta"]), data or "9999", pasta_pacote) if data else []
    return rodizio(faixas, hist, semente, _creditos(pasta))


def _sonoridade(musica: Path) -> list[float]:
    """Sonoridade momentânea (LUFS, janela de 0,4 s) a cada 0,1 s da faixa, em .cache/musica."""
    st = musica.stat()
    chave = hashlib.sha1(f"M:{musica.resolve()}:{st.st_size}:{st.st_mtime}".encode()).hexdigest()[:16]
    cache = CACHE / "musica" / f"{chave}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(musica), "-af", "ebur128",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    valores = [float(m.group(1)) for m in re.finditer(r"\bM:\s*(-?[\d.]+)", out.replace("-inf", "-120"))]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(valores))
    return valores


CAUDA_MUSICA = 1.5  # segundos de música depois do fim da frase (o acorde soando), antes do fim do vídeo


def inicio_trecho(musica: Path, dur: float) -> float:
    """Onde começa o trecho da faixa que vai no vídeo (a faixa é cortada no tamanho do vídeo).

    O fim do vídeo tem de cair num fim de frase da própria música, nunca no meio de um clímax:
    procura o instante r em que a música "solta" (sonoridade alta nos 4 s antes de r e bem mais
    baixa nos 3 s depois, ou o fim da faixa) e corta em r + CAUDA_MUSICA. Entre os candidatos,
    prefere trechos cheios, que crescem e sem começo mudo. Um "inicio" em creditos.json vence."""
    from eqpost.legendas import credito_musica  # import tardio: legendas não depende do render

    manual = (credito_musica({"audio": {"musica_dir": str(musica.parent)}}, musica) or {}).get("inicio")
    if manual is not None:
        return float(manual)
    bruto = [min(-8.0, max(-45.0, v)) for v in _sonoridade(musica)]
    n, total = int(round(dur * 10)), len(bruto)
    cauda = int(CAUDA_MUSICA * 10)
    if total <= n + cauda:
        return 0.0
    # média móvel de 1 s (a momentânea oscila a cada nota); depois do fim da faixa, silêncio
    acum = [0.0]
    for v in bruto:
        acum.append(acum[-1] + v)
    sil = -45.0

    def media(a: int, b: int) -> float:
        a2, b2 = max(0, a), min(total, b)
        dentro = (acum[b2] - acum[a2]) if b2 > a2 else 0.0
        fora = (b - a) - max(0, b2 - a2)
        return (dentro + fora * sil) / max(1, b - a)

    melhor, nota_melhor = None, float("-inf")
    for r in range(n - cauda, total - cauda + 1, 5):  # passos de 0,5 s
        fim = r + cauda
        inicio = fim - n
        soltura = media(r - 40, r) - media(r + 5, r + 35)
        if soltura < 6:  # a música não encerra a frase aqui
            continue
        corpo = media(inicio, r)
        cresce = media(r - n // 3, r) - media(inicio, inicio + n // 3)
        nota = corpo + 0.8 * min(soltura, 25) + 0.3 * cresce
        if media(inicio, inicio + 30) < -35:  # começo (3 s) quase mudo
            nota -= 20
        if nota > nota_melhor:
            melhor, nota_melhor = inicio, nota
    if melhor is None:  # nenhuma frase termina: o fim da própria faixa é um final natural
        melhor = total - n
    return round(melhor / 10, 1)


def renderizar_manim(item, cfg: dict, qualidade: str) -> tuple[Path, dict]:
    """Roda a cena Manim e devolve (arquivo bruto, informações)."""
    from manim import tempconfig

    from eqpost.cenas import classe_cena

    w, h, fps = resolucao(cfg, qualidade)
    narrador = Narrador(cfg)
    opcoes = {
        "pixel_width": w, "pixel_height": h, "frame_rate": fps,
        "frame_width": 9.0, "frame_height": 16.0,
        "media_dir": str(CACHE / "manim"), "output_file": item.id,
        "disable_caching": True, "verbosity": "WARNING", "write_to_movie": True,
        "format": "mp4", "preview": False, "save_last_frame": False, "progress_bar": "none",
    }
    with tempconfig(opcoes):
        cena = classe_cena(item.tipo)(item=item, cfg=cfg, narrador=narrador)
        cena.render()
        bruto = Path(cena.renderer.file_writer.movie_file_path)
    info = {"motor_formulas": cena.motor, "narracao": narrador.ativo, "aviso_narracao": narrador.erro,
            "instante_capa": getattr(cena, "instante_capa", None)}
    return bruto, info


def finalizar(bruto: Path, destino: Path, cfg: dict, qualidade: str, musica: Path | None,
              inicio_musica: float = 0.0) -> float:
    """Codifica o vídeo final (H.264 + AAC, faststart) com barra de progresso e trilha
    (o trecho da faixa que começa em `inicio_musica` segundos, cortado no tamanho do vídeo)."""
    w, h, fps = resolucao(cfg, qualidade)
    dur = duracao(bruto)
    cor = cfg["tema"]["primaria"].lstrip("#")
    entradas = ["-i", str(bruto)]
    filtros, prox = [], 1

    if cfg["video"].get("barra_progresso", True):
        altura_barra = max(6, round(h * 0.007))
        entradas += ["-f", "lavfi", "-i", f"color=c=0x{cor}:s={w}x{altura_barra}:r={fps}"]
        filtros.append(f"[0:v][{prox}:v]overlay=x='-w+W*t/{dur:.3f}':y=0:shortest=1[v]")
        prox += 1
        mapa_v = "[v]"
    else:
        mapa_v = "0:v"

    voz = tem_audio(bruto)
    if musica:
        entradas += ["-stream_loop", "-1", "-ss", f"{inicio_musica:.2f}", "-i", str(musica)]
        fim = max(0.0, dur - 2.0)
        # com voz, a música fica de fundo (volume_musica); sem voz ela é o único som:
        # normaliza para -16 LUFS, perto do que as redes usam (a 0.12 ficaria quase muda)
        nivel = (f"volume={cfg['audio'].get('volume_musica', 0.12)}" if voz
                 else "loudnorm=I=-16:TP=-1.5:LRA=11")
        filtros.append(f"[{prox}:a]{nivel},afade=t=in:st=0:d=1,afade=t=out:st={fim:.2f}:d=2[m]")
        if voz:
            filtros.append("[0:a][m]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            filtros.append("[m]anull[a]")
        mapa_a = "[a]"
    elif voz:
        mapa_a = "0:a"
    else:  # faixa silenciosa: algumas plataformas tratam mal vídeo sem áudio
        entradas += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        mapa_a = f"{prox}:a"

    destino.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *entradas]
    if filtros:
        cmd += ["-filter_complex", ";".join(filtros)]
    cmd += ["-map", mapa_v, "-map", mapa_a, "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", str(destino)]
    subprocess.run(cmd, check=True)
    return dur


def retrilhar(pasta: Path, cfg: dict, musica: Path) -> tuple[str, str]:
    """Troca a trilha de um pacote já gerado sem renderizar de novo: a imagem vem de
    video_sem_trilha.mp4 (copiada, sem recodificar) e o crédito da música é trocado nas legendas.
    Devolve (faixa antiga, faixa nova)."""
    from eqpost import legendas
    import json as _json
    leg_arq = pasta / "legendas.json"
    leg = _json.loads(leg_arq.read_text(encoding="utf-8"))
    antiga = (leg.get("trilha") or {}).get("arquivo")
    base = pasta / "video_sem_trilha.mp4"
    dur = duracao(base)
    inicio = inicio_trecho(musica, dur)
    tmp = pasta / "video.retrilha.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(base),
                    "-stream_loop", "-1", "-ss", f"{inicio:.2f}", "-i", str(musica),
                    "-filter_complex", f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:st=0:d=1,"
                                       f"afade=t=out:st={max(0.0, dur - 2.0):.2f}:d=2[a]",
                    "-map", "0:v", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(tmp)], check=True)
    if abs(duracao(tmp) - dur) > 0.3:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{pasta.name}: o vídeo com a trilha nova não ficou com {dur:.1f} s")
    tmp.replace(pasta / "video.mp4")
    velho = legendas.credito_musica(cfg, antiga) if antiga else None
    novo = legendas.credito_musica(cfg, musica)
    trocas = []
    if velho and novo:
        for link in (True, False):
            trocas.append((legendas.linha_credito(cfg, velho, link), legendas.linha_credito(cfg, novo, link)))

    def trocar(txt: str) -> str:
        for de, para in trocas:
            txt = txt.replace(de, para)
        return txt

    for arq in pasta.glob("*.txt"):
        arq.write_text(trocar(arq.read_text(encoding="utf-8")), encoding="utf-8")
    leg = _json.loads(trocar(_json.dumps(leg, ensure_ascii=False)))
    leg["trilha"] = {"titulo": novo["titulo"], "autor": novo["autor"], "arquivo": musica.name}
    leg_arq.write_text(_json.dumps(leg, ensure_ascii=False, indent=2), encoding="utf-8")
    return antiga or "—", musica.name


def sem_trilha(video: Path, destino: Path) -> Path:
    """Mesmo vídeo com áudio silencioso (sem recodificar a imagem)."""
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video),
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest",
                    "-movflags", "+faststart", str(destino)], check=True)
    return destino


def extrair_capa(video: Path, destino: Path, instante: float) -> Path:
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{max(0, instante):.2f}",
                    "-i", str(video), "-frames:v", "1", "-q:v", "2", str(destino)], check=True)
    return destino


def produzir(item, cfg: dict, pasta: Path, qualidade: str, semente_musica: str) -> dict:
    """Gera video.mp4 + capa.jpg em `pasta`. Devolve metadados."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg não encontrado no PATH")
    pasta.mkdir(parents=True, exist_ok=True)
    bruto, info = renderizar_manim(item, cfg, qualidade)
    # rodízio pelo que tocou nos pacotes anteriores (a data vem do nome da pasta AAAA-MM-DD_…)
    data = pasta.name[:10] if re.match(r"\d{4}-\d{2}-\d{2}_", pasta.name) else None
    musica = escolher_musica(cfg, semente_musica, pasta, data, getattr(item, "trilha", None))
    inicio = inicio_trecho(musica, duracao(bruto)) if musica else 0.0
    video = pasta / "video.mp4"
    dur = finalizar(bruto, video, cfg, qualidade, musica, inicio)
    if musica:  # cópia sem a trilha, para apps em que a trilha é escolhida na biblioteca deles (TikTok)
        sem_trilha(video, pasta / "video_sem_trilha.mp4")
    instante = info.pop("instante_capa", None)
    capa = extrair_capa(video, pasta / "capa.jpg", instante if instante is not None else dur - 3.5)
    return {**info, "video": str(video), "capa": str(capa), "duracao": round(dur, 2),
            "musica": str(musica) if musica else None, "inicio_musica": inicio, "qualidade": qualidade}
