"""Verificador de vídeos antes do envio (pedido de 13/12/2026: "crie um verificador de vídeos
incompletos para que eles sejam corrigidos antes de upados").

Reprova o pacote quando o vídeo:
- está incompleto ou danificado: sem imagem ou sem som, durações de imagem e som que não batem,
  menos quadros que a duração pede, erro ao decodificar (arquivo truncado), curto demais;
- terminou no meio (último quadro vazio) ou ficou mudo;
- tem conteúdo onde as redes cortam ou cobrem a tela (zona segura). No celular, Kwai, TikTok e
  Instagram aumentam o vídeo 9:16 para encher a tela (mais comprida) e cortam as laterais; a coluna
  de botões (curtir, comentar, compartilhar) cobre a direita. Medido no Kwai em 13/12/2026: aparece
  só de x≈65 a x≈1016 (de 1080) e os botões começam em x≈880, de ~40% a ~93% da altura. A fórmula
  da lei de Wien (x até 972) ficou com o "m·K" embaixo do "Comentar".

Uso: verificar_pacote(pasta, cfg) devolve a lista de problemas (vazia = aprovado); o resultado
fica em <pasta>/verificacao.json e só é refeito se o vídeo mudar. ./eq verificar <pastas> confere
à mão; ./eq publicar confere antes de pegar o celular e, se reprovar, refaz o pacote
(publicacao.verificacao.refazer) e confere de novo.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np

# Zona segura, em frações da largura/altura do vídeo (ver docstring)
LATERAL = 0.07                      # faixas cortadas pelo Kwai/TikTok ao encher a tela
BOTOES_X, BOTOES_Y = 0.81, (0.40, 0.93)   # coluna de botões à direita
TOPO_BAIXO = (0.03, 0.95)           # fora disso: barra de progresso no topo, interface embaixo
ANALISE = (270, 480)                # resolução da análise (1 px = 4 px do vídeo 1080x1920)
QPS = 2                             # quadros por segundo analisados
CONTRASTE = 45                      # diferença de luminância que conta como traço de texto/desenho
FIXO = 0.97                         # presente em ≥97% dos quadros: decoração do fundo (moldura, margem)
MIN_PIXELS = 14                     # manchas menores que isso na zona não contam (ruído)
MIN_SEGUNDOS = 1.0                  # o conteúdo tem de ficar na zona pelo menos isso


def _rodar(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def sondar(video: Path) -> dict:
    r = _rodar(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video)])
    if r.returncode != 0:
        raise ValueError((r.stderr or "ffprobe falhou").strip().splitlines()[-1])
    return json.loads(r.stdout)


def _fps(s: dict) -> float:
    n, _, d = (s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1").partition("/")
    return float(n) / float(d or 1) if float(d or 1) else 0.0


def integridade(video: Path, minimo_s: float = 5.0) -> tuple[list[str], dict]:
    """Problemas de arquivo (incompleto, truncado, sem som...) e um resumo (duração, tamanho)."""
    if not video.exists() or video.stat().st_size < 50_000:
        return [f"{video.name}: arquivo ausente ou vazio"], {}
    try:
        info = sondar(video)
    except ValueError as e:
        return [f"{video.name}: não abre ({e})"], {}
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    aus = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    probs = []
    if not vs:
        return [f"{video.name}: sem imagem"], {}
    v = vs[0]
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    dur_f = float(info.get("format", {}).get("duration") or 0)
    dur_v = float(v.get("duration") or dur_f)
    resumo = {"largura": w, "altura": h, "duracao": round(dur_v, 2)}
    if not aus:
        probs.append(f"{video.name}: sem som")
    else:
        dur_a = float(aus[0].get("duration") or dur_f)
        if abs(dur_a - dur_v) > 0.6:
            probs.append(f"{video.name}: imagem com {dur_v:.1f} s e som com {dur_a:.1f} s (um dos dois foi cortado)")
    if h <= w:
        probs.append(f"{video.name}: não está na vertical ({w}x{h})")
    if dur_v < minimo_s:
        probs.append(f"{video.name}: curto demais ({dur_v:.1f} s)")
    fps = _fps(v)
    quadros = int(v.get("nb_frames") or 0)
    if fps and quadros and quadros < dur_v * fps * 0.97:
        probs.append(f"{video.name}: {quadros} quadros, esperados ~{dur_v * fps:.0f} ({dur_v:.1f} s a {fps:.0f} qps)")
    # decodifica tudo: arquivo truncado ou corrompido dá erro aqui
    r = _rodar(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-map", "0", "-f", "null", "-"], timeout=600)
    erros = [l for l in (r.stderr or "").splitlines() if l.strip()]
    if r.returncode != 0 or erros:
        probs.append(f"{video.name}: erro ao decodificar ({(erros or ['código ' + str(r.returncode)])[0][:120]})")
    return probs, resumo


def som_mudo(video: Path) -> bool:
    r = _rodar(["ffmpeg", "-v", "info", "-nostdin", "-i", str(video), "-vn", "-af", "volumedetect", "-f", "null", "-"],
               timeout=300)
    for linha in (r.stderr or "").splitlines():
        if "mean_volume:" in linha:
            return float(linha.split("mean_volume:")[1].split("dB")[0]) < -50
    return False


def quadros(video: Path, qps: float = QPS, tamanho=ANALISE) -> np.ndarray:
    """Quadros (n, altura, largura) em luminância, reduzidos para a análise."""
    w, h = tamanho
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vf",
                        f"fps={qps},scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=600)
    dados = np.frombuffer(r.stdout, dtype=np.uint8)
    n = dados.size // (w * h)
    return dados[: n * w * h].reshape(n, h, w)


def ultimo_quadro_vazio(lum: np.ndarray) -> bool:
    return lum.shape[0] > 0 and float(lum[-1].std()) < 6


def _contraste(lum: np.ndarray) -> np.ndarray:
    """Contraste de cada pixel com o fundo local (traço escuro sobre claro ou claro sobre escuro)."""
    from scipy.ndimage import grey_closing, grey_opening
    f = lum.astype(np.int16)
    tam = (1, 9, 9)  # só no espaço, quadro a quadro
    escuro = grey_closing(f, size=tam) - f     # traço escuro sobre fundo claro
    claro = f - grey_opening(f, size=tam)       # traço claro sobre fundo escuro
    return np.maximum(escuro, claro)


def _tracos(lum: np.ndarray) -> np.ndarray:
    """Máscara dos traços finos de alto contraste (texto, fórmula, desenho) em cada quadro."""
    return _contraste(lum) > CONTRASTE


def zona_segura(lum: np.ndarray, qps: float = QPS) -> list[str]:
    """Conteúdo nas faixas cortadas ou embaixo dos botões, por pelo menos MIN_SEGUNDOS."""
    if lum.shape[0] == 0:
        return []
    c = _contraste(lum)
    m = c > CONTRASTE
    # moldura, margem do caderno... (decoração): presente em quase todos os quadros com imagem. Os
    # quadros vazios (fade para preto) ficam fora da conta; senão a moldura deixava de ser "fixa" e
    # virava conteúdo nas faixas (achado no teste com fim preto, 13/12/2026). A presença é medida
    # com metade do contraste: uma moldura fina com contraste no limite (Kepler, 14/12/2026: ~44
    # contra 45) piscava entre "traço" e "fundo" e virava conteúdo; e vale 1 px para cada lado.
    from scipy.ndimage import binary_dilation
    cheios = lum.reshape(lum.shape[0], -1).std(axis=1) >= 6
    fraco = c > CONTRASTE * 0.5
    fixo = (fraco[cheios] if cheios.any() else fraco).mean(axis=0) >= FIXO
    fixo = binary_dilation(fixo, structure=np.ones((3, 3), bool))
    m &= ~fixo
    n, h, w = m.shape
    y0, y1 = int(TOPO_BAIXO[0] * h), int(TOPO_BAIXO[1] * h)
    zonas = {
        "na faixa da esquerda que o celular corta": (slice(y0, y1), slice(0, int(LATERAL * w))),
        "na faixa da direita que o celular corta": (slice(y0, y1), slice(int((1 - LATERAL) * w), w)),
        "embaixo dos botões da direita": (slice(int(BOTOES_Y[0] * h), int(BOTOES_Y[1] * h)),
                                          slice(int(BOTOES_X * w), int((1 - LATERAL) * w))),
    }
    probs = []
    for nome, (ys, xs) in zonas.items():
        conta = m[:, ys, xs].reshape(n, -1).sum(axis=1)
        ativo = conta >= MIN_PIXELS
        trechos, i = [], 0
        while i < n:
            if ativo[i]:
                j = i
                while j + 1 < n and ativo[j + 1]:
                    j += 1
                if (j - i + 1) / qps >= MIN_SEGUNDOS:
                    trechos.append((i / qps, (j + 1) / qps))
                i = j + 1
            else:
                i += 1
        if trechos:
            tempos = ", ".join(f"{a:.1f}–{b:.1f} s" for a, b in trechos[:4]) + (" …" if len(trechos) > 4 else "")
            probs.append(f"conteúdo {nome} em {tempos}")
    return probs


IMAGENS = ("*.jpg", "*.jpeg", "*.png", "*.webp")


def imagem(arq: Path, transparente_max: float = 0.02, faixa_min: float = 0.3) -> list[str]:
    """Problemas de uma imagem do pacote (capa, foto do post): arquivo truncado ou ilegível,
    transparência (onde a imagem não tem dado, como o satélite da Amazônia cortado ao meio) ou uma
    faixa vazia encostada na borda, preta pura ou cinza 128 (o que fica onde um JPEG truncado acaba)."""
    from PIL import Image
    try:
        with Image.open(arq) as im:
            im.load()
            rgba = np.asarray(im.convert("RGBA"))
    except Exception as e:      # PIL acusa "image file is truncated" e afins
        return [f"{arq.name}: imagem com defeito ({str(e)[:80]})"]
    h, w = rgba.shape[:2]
    if w < 200 or h < 200:
        return [f"{arq.name}: imagem pequena demais ({w}×{h})"]
    probs = []
    vazio = float((rgba[..., 3] < 8).mean())
    if vazio > transparente_max:
        probs.append(f"{arq.name}: {vazio:.0%} da imagem é transparente (sem dado)")
    cinza = rgba[..., :3].astype(np.int16)

    def vazia(bloco) -> bool:
        lo, hi = bloco.min(axis=(0, 1)), bloco.max(axis=(0, 1))
        if (hi - lo).max() > 2:
            return False
        cor = bloco[0, 0]
        return bool(cor.max() <= 4 or (np.abs(cor - 128) <= 2).all())

    for nome, eixo, tam in (("de baixo", 0, h), ("de cima", 0, h), ("da direita", 1, w), ("da esquerda", 1, w)):
        n = int(tam * faixa_min)
        bloco = {"de baixo": cinza[-n:], "de cima": cinza[:n], "da direita": cinza[:, -n:], "da esquerda": cinza[:, :n]}[nome]
        if vazia(bloco):
            probs.append(f"{arq.name}: a parte {nome} ({faixa_min:.0%} ou mais) está vazia, de uma cor só")
    return probs


def imagens_do_pacote(pasta: Path) -> list[Path]:
    return sorted({a for padrao in IMAGENS for a in pasta.glob(padrao)})


def assinatura(arqs: list[Path]) -> list:
    return [[a.name, a.stat().st_size, int(a.stat().st_mtime)] for a in arqs if a.exists()]


def configuracao(cfg: dict | None) -> dict:
    """publicacao.verificacao do config. zona_segura: "bloquear" (padrão), "avisar" ou false."""
    return ((cfg or {}).get("publicacao") or {}).get("verificacao") or {}


def verificar_pacote(pasta: Path, cfg: dict | None = None, usar_cache: bool = True) -> tuple[list[str], list[str]]:
    """(problemas, avisos) do pacote: problemas reprovam (lista vazia = aprovado), avisos só vão
    para o log. Guarda o resultado em verificacao.json (refeito só se o vídeo mudar)."""
    conf = configuracao(cfg)
    modo_zona = conf.get("zona_segura", "bloquear")
    video = pasta / "video.mp4"
    extras = [pasta / "video_sem_trilha.mp4"]
    arqs = [video] + [e for e in extras if e.exists()]
    fotos = imagens_do_pacote(pasta)
    arq_res = pasta / "verificacao.json"
    assin = assinatura(arqs + fotos)
    if usar_cache and arq_res.exists():
        try:
            ant = json.loads(arq_res.read_text(encoding="utf-8"))
            if ant.get("assinatura") == assin and ant.get("versao") == VERSAO and ant.get("zona") == modo_zona:
                return ant.get("problemas", []), ant.get("avisos", [])
        except (json.JSONDecodeError, OSError):
            pass
    avisos: list[str] = []
    probs, resumo = integridade(video, float(conf.get("duracao_minima", 5)))
    for f in fotos:
        probs += imagem(f)
    for e in arqs[1:]:
        p2, r2 = integridade(e, float(conf.get("duracao_minima", 5)))
        probs += p2
        if resumo and r2 and abs(r2["duracao"] - resumo["duracao"]) > 0.3:
            probs.append(f"{e.name}: {r2['duracao']} s, mas video.mp4 tem {resumo['duracao']} s")
    if resumo:
        if conf.get("som", True) and som_mudo(video):
            probs.append("video.mp4: som mudo")
        lum = quadros(video)
        if lum.shape[0] < resumo["duracao"] * QPS * 0.9:
            probs.append(f"video.mp4: só deu para ler {lum.shape[0] / QPS:.1f} s de {resumo['duracao']} s")
        if ultimo_quadro_vazio(lum):
            probs.append("video.mp4: o último quadro está vazio (o vídeo parou no meio?)")
        if modo_zona:
            fora = zona_segura(lum)
            if modo_zona == "avisar":
                avisos += fora
            else:
                probs += fora
    _gravar(arq_res, {"versao": VERSAO, "assinatura": assin, "zona": modo_zona, "problemas": probs,
                      "avisos": avisos, "resumo": resumo})
    return probs, avisos


def _gravar(arq: Path, dados: dict) -> None:
    try:
        arq.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


REPROVADO = 4  # código de saída do ./eq publicar quando o vídeo não passa na verificação


MARCA_GERANDO = ".gerando"     # o render escreve o PID aqui enquanto produz o pacote (eq hoje)


def em_producao(pasta: Path) -> int | None:
    """PID do render que ainda está escrevendo neste pacote, ou None."""
    try:
        pid = int((pasta / MARCA_GERANDO).read_text().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def garantir(pasta: Path, data, slot: str | None, cfg: dict, log) -> Path | None:
    """Confere o pacote; se reprovar, refaz (uma vez) e confere de novo. Devolve a pasta aprovada
    ou None (nada deve ser publicado). O pacote reprovado vai para <pacotes>/.reprovados/."""
    import shutil
    import time
    from datetime import datetime

    # 14/12/2026: um ensaio conferiu o Wien enquanto o render ainda escrevia o video.mp4 ("não abre"),
    # reprovou, moveu a pasta e refez o vídeo em paralelo (dois renders: CPU a 103 °C). Agora espera.
    for _ in range(160):          # até 40 min
        pid = em_producao(pasta)
        if pid is None:
            break
        log(f"{pasta.name}: o pacote está sendo gerado agora (PID {pid}); esperando terminar")
        time.sleep(15)
    else:
        log(f"{pasta.name}: o render não terminou em 40 min; nada foi publicado")
        return None

    probs, avisos = verificar_pacote(pasta, cfg)
    for a in avisos:
        log(f"aviso da verificação ({pasta.name}): {a}")
    if not probs:
        return pasta
    log(f"✖ vídeo reprovado na verificação ({pasta.name}):")
    for p in probs:
        log(f"    - {p}")
    res = pasta / "verificacao.json"
    try:
        ja_refeito = json.loads(res.read_text(encoding="utf-8")).get("refeito", False)
    except (OSError, json.JSONDecodeError):
        ja_refeito = False
    conf = configuracao(cfg)
    marca = cfg.get("marca") or {}
    cmd = conf.get("refazer") or marca.get("gerar")
    if ja_refeito or not cmd or not slot:
        motivo = ("já foi refeito uma vez e continua reprovado" if ja_refeito else
                  "sem comando para refazer (publicacao.verificacao.refazer)" if not cmd else "post sem nome")
        log(f"    {motivo}: nada foi publicado; o vídeo precisa de correção no gerador")
        return None
    destino = pasta.parent / ".reprovados" / f"{pasta.name}_{datetime.now():%Y%m%d-%H%M%S}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(pasta), str(destino))
    comando = [str(x).replace("{data}", data.isoformat()).replace("{post}", slot) for x in cmd]
    log(f"    refazendo o pacote (o reprovado ficou em {destino}): {' '.join(comando)}")
    r = subprocess.run(comando, cwd=conf.get("raiz") or marca.get("raiz") or None)
    from eqpost.publicar import posts_gerados
    nova = next((p for s, p in posts_gerados(data, cfg) if s == slot), None)
    if r.returncode != 0 or nova is None or not (nova / "video.mp4").exists():
        log(f"    ✖ não deu para refazer (código {r.returncode}); nada foi publicado")
        return None
    probs, avisos = verificar_pacote(nova, cfg, usar_cache=False)
    for a in avisos:
        log(f"aviso da verificação ({nova.name}): {a}")
    if probs:
        dados = json.loads((nova / "verificacao.json").read_text(encoding="utf-8"))
        _gravar(nova / "verificacao.json", {**dados, "refeito": True})
        log(f"    ✖ o pacote refeito também foi reprovado: {'; '.join(probs)}")
        return None
    log(f"    ✔ pacote refeito e aprovado na verificação")
    return nova


VERSAO = 3  # muda quando os critérios mudam (invalida os resultados guardados)
