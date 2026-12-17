"""Trilha Creative Commons nas redes que bloqueiam música protegida (YouTube) — desde 17/12/2026.

Em 15/12/2026 o YouTube bloqueou Shorts com a trilha do Zimmer acima de 60 s, e desde então eles
subiam mudos. O usuário pediu faixas Creative Commons: as 20 CC BY 3.0 da playlist "Space Music
(Royalty Free)" do BreakingCopyright, baixadas em MP3 com o downvid 0.5.0 para music/cc (phyjs e
gpcvsf). Nas redes com publicacao.redes.<rede>.trilha_cc (a pasta das faixas), o vídeo sobe com
uma delas no lugar da trilha do arquivo, em qualquer duração, e a descrição leva o crédito que a
licença exige (creditos.json → credito_exigido, copiado da descrição do vídeo de origem). As
outras redes seguem com a trilha de antes.

Escolha da faixa: a menos usada nos pacotes da marca (o trilha_cc.json de cada pasta); no empate,
um sorteio fixo pelo nome da pasta. Ela fica no trilha_cc.json do pacote, e as novas tentativas e
reenvios usam a mesma. Sem crédito completo em creditos.json, a faixa não é usada.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

ARQ = "trilha_cc.json"
VIDEO = "video_cc.mp4"
CAMPOS = ("titulo", "autor", "licenca", "url_licenca", "credito_exigido")


def creditos(pasta_cc: Path) -> dict:
    """Faixas de pasta_cc com crédito completo (a CC BY exige autor, título, licença e link)."""
    try:
        cred = json.loads((pasta_cc / "creditos.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in cred.items() if (pasta_cc / k).exists() and all(v.get(c) for c in CAMPOS)}


def _ler(arq: Path) -> dict:
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def escolher(pasta: Path, pasta_cc: Path) -> dict:
    """A faixa do pacote: a já escolhida (trilha_cc.json) ou a menos usada nos outros pacotes."""
    cred = creditos(pasta_cc)
    if not cred:
        raise RuntimeError(f"nenhuma faixa com crédito completo em {pasta_cc / 'creditos.json'}")
    ant = _ler(pasta / ARQ)
    if ant.get("arquivo") in cred:
        return ant
    usos = dict.fromkeys(cred, 0)
    for outro in pasta.parent.glob(f"*/{ARQ}"):
        if outro.parent != pasta and (a := _ler(outro).get("arquivo")) in usos:
            usos[a] += 1
    arquivo = min(usos, key=lambda k: (usos[k], hashlib.sha1(f"{pasta.name}:{k}".encode()).hexdigest()))
    dados = {"arquivo": arquivo, **cred[arquivo]}
    (pasta / ARQ).write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return dados


def _duracao(video: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def preparar(pasta: Path, pasta_cc: Path) -> tuple[Path, dict]:
    """video_cc.mp4: a imagem do pacote (sem recodificar) com um trecho da faixa CC. Refeito só se
    o vídeo do pacote ou a faixa mudarem. Devolve (vídeo, dados da faixa)."""
    from eqpost.render import inicio_trecho
    from eqpost.verificar import som_mudo

    dados = escolher(pasta, pasta_cc)
    musica = pasta_cc / dados["arquivo"]
    video = pasta / "video.mp4"
    destino = pasta / VIDEO
    st = video.stat()
    assinatura = f"{st.st_size}:{st.st_mtime_ns}:{dados['arquivo']}"
    if destino.exists() and dados.get("assinatura") == assinatura:
        return destino, dados
    # a imagem vem da cópia sem trilha (phyjs) ou do próprio vídeo (gpcvsf); o áudio dele não vai
    base = pasta / "video_sem_trilha.mp4" if (pasta / "video_sem_trilha.mp4").exists() else video
    dur = _duracao(video)
    inicio = inicio_trecho(musica, dur)
    tmp = pasta / "video_cc.tmp.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(base),
                    "-stream_loop", "-1", "-ss", f"{inicio:.2f}", "-i", str(musica),
                    "-filter_complex", f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:st=0:d=1,"
                                       f"afade=t=out:st={max(0.0, dur - 2.0):.2f}:d=2[a]",
                    "-map", "0:v", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(tmp)],
                   check=True)
    if abs(_duracao(tmp) - dur) > 0.3:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"o vídeo com a trilha CC não ficou com {dur:.1f} s")
    if som_mudo(tmp):
        tmp.unlink(missing_ok=True)
        raise RuntimeError("o vídeo com a trilha CC ficou mudo")
    tmp.replace(destino)
    dados.update(assinatura=assinatura, inicio=round(inicio, 2))
    (pasta / ARQ).write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return destino, dados


def bloco_credito(dados: dict) -> str:
    """O parágrafo da descrição: a linha "Música: …" e o crédito que a licença pede."""
    return (f'Música: "{dados["titulo"]}", de {dados["autor"]} ({dados["licenca"]})\n'
            f'{dados["credito_exigido"].strip()}')


BLOCO_MUSICA = re.compile(r"^\W*(Música|Trilha)\s*:", re.I)


def trocar_credito(legenda: str, bloco: str) -> str:
    """Troca o parágrafo "Música: …" da legenda pelo bloco da trilha CC (mantém um "🎵 " na frente,
    se houver). Sem parágrafo de música, o bloco entra antes das hashtags."""
    blocos = legenda.split("\n\n")
    for i, b in enumerate(blocos):
        m = BLOCO_MUSICA.match(b.strip())
        if m:
            prefixo = b.strip()[:m.start(1)]
            blocos[i] = prefixo + bloco
            return "\n\n".join(blocos)
    pos = len(blocos)
    if blocos and blocos[-1].lstrip().startswith("#"):
        pos -= 1
    blocos.insert(pos, bloco)
    return "\n\n".join(blocos)
