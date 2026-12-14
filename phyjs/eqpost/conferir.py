"""Confere o vídeo PUBLICADO tocando no app (pedido do usuário em 13/12/2026: "crie mecanismo de
verificação de imagens e de duração").

O arquivo pode estar perfeito e o app cortar: o Wien (57 s) saiu no Instagram com ~16 s duas vezes.
Aqui o reel é assistido no celular: capturas da tela são comparadas com os quadros do vídeo local
(a parte central, longe das sobreposições do app) para saber em que segundo ele está; se o reel
recomeça antes do fim do vídeo, ele está cortado, e o ponto onde recomeçou é a duração publicada.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import numpy as np

QPS_REF = 4                    # quadros de referência por segundo
ASSINATURA = (24, 40)          # (largura, altura) da assinatura de cada quadro
FAIXA_X, FAIXA_Y = (0.06, 0.78), (0.20, 0.76)   # parte do vídeo comparada (sem botões, legenda, topo)
SCORE_MIN = 0.55               # correlação mínima para aceitar uma posição
SCORE_RECOMECO = 0.75          # correlação mínima das capturas que dizem "recomeçou"
VOLTA_DE, VOLTA_PARA = 6.0, 3.0  # recomeço: estava depois de 6 s e voltou para antes de 3 s
FOLGA = 3.0                    # o publicado pode terminar até 3 s antes do arquivo (fade, arredondamento)


def _normalizar(a: np.ndarray) -> np.ndarray:
    a = a.reshape(a.shape[0], -1).astype(np.float32)
    a -= a.mean(axis=1, keepdims=True)
    a /= a.std(axis=1, keepdims=True) + 1e-3
    return a


def referencia(video: Path) -> tuple[np.ndarray, float]:
    """Assinaturas (n, d) dos quadros do vídeo a QPS_REF e a duração dele."""
    w, h = ASSINATURA
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                        "-select_streams", "v:0", "-of", "default=nw=1", str(video)], capture_output=True, text=True)
    info = dict(l.split("=", 1) for l in r.stdout.split() if "=" in l)
    vw, vh, dur = int(info["width"]), int(info["height"]), float(info["duration"])
    cx0, cx1 = int(FAIXA_X[0] * vw), int(FAIXA_X[1] * vw)
    cy0, cy1 = int(FAIXA_Y[0] * vh), int(FAIXA_Y[1] * vh)
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vf",
                        f"fps={QPS_REF},crop={cx1 - cx0}:{cy1 - cy0}:{cx0}:{cy0},scale={w}:{h}:flags=area,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, timeout=600)
    q = np.frombuffer(r.stdout, np.uint8)
    n = q.size // (w * h)
    return _normalizar(q[: n * w * h].reshape(n, h, w)), dur


ESCALA = 0.5                   # capturas guardadas pela metade (memória); a geometria acompanha
AMOSTRAS_RECORTE = 12          # capturas usadas para achar onde o vídeo está na tela
EMPATE = 0.015                 # quadros quase iguais (cena parada): fica o mais perto do esperado


def candidatos(H: int, W: int) -> list[tuple]:
    """Posições possíveis do vídeo 9:16 na tela (x0, y0, largura, altura): largura inteira em várias
    alturas, ou altura (quase) cheia cortando os lados, abaixo de barras de topo de vários tamanhos.
    14/12/2026: o visualizador "Seus reels" põe o vídeo em y=80 com 1950 de altura (tela 1080×2340) e
    nenhuma posição antiga batia: a melhor ficava com correlação ~0,5 e o reel parecia cortado."""
    cands = [(0, y0, W, W * 16 / 9) for y0 in range(0, max(1, H - int(W * 16 / 9)) + 1, max(1, H // 117))]
    for y0 in (0, H * 0.017, H * 0.026, H * 0.034, H * 0.043, H * 0.051):
        alt = H * 0.75
        while alt <= H - y0 + 0.5:
            cands.append(((W - alt * 9 / 16) / 2, y0, alt * 9 / 16, alt))
            alt += H / 94
    return cands


def _recortes(img: np.ndarray, cands: list[tuple] | None = None) -> list[tuple[tuple, np.ndarray]]:
    """(posição, recorte comparável) para cada posição candidata do vídeo na captura."""
    from PIL import Image
    H, W = img.shape
    w, h = ASSINATURA
    saida = []
    pil = Image.fromarray(img)
    for x0, y0, vw, vh in (cands if cands is not None else candidatos(H, W)):
        box = (x0 + FAIXA_X[0] * vw, y0 + FAIXA_Y[0] * vh, x0 + FAIXA_X[1] * vw, y0 + FAIXA_Y[1] * vh)
        if box[0] < 0 or box[1] < 0 or box[2] > W or box[3] > H:
            continue
        rec = np.asarray(pil.crop(tuple(int(round(v)) for v in box)).resize((w, h), Image.BOX))
        saida.append(((x0, y0, vw, vh), rec))
    return saida


def _correlacoes(rec: np.ndarray, ref: np.ndarray) -> np.ndarray:
    s = _normalizar(rec[None])[0]
    return ref @ s / s.size


def melhor_recorte(imgs: list[np.ndarray], ref: np.ndarray) -> tuple | None:
    """A posição do vídeo na tela que melhor explica várias capturas (soma das melhores correlações)."""
    if not imgs:
        return None
    soma: dict[tuple, float] = {}
    for img in imgs:
        for r, rec in _recortes(img):
            soma[r] = soma.get(r, 0.0) + max(0.0, float(_correlacoes(rec, ref).max()))
    return max(soma, key=soma.get) if soma else None


def posicao(img: np.ndarray, ref: np.ndarray, rect=None, esperado: float | None = None) -> tuple[float, float, tuple]:
    """(segundo do vídeo, correlação, recorte usado) para uma captura em cinza (H, W). Numa cena
    parada vários quadros empatam: fica o mais perto de `esperado` (onde o vídeo deveria estar)."""
    melhor = (-1.0, 0.0, None)
    for r, rec in _recortes(img, [rect] if rect is not None else None):
        corr = _correlacoes(rec, ref)
        m = float(corr.max())
        if m > melhor[0]:
            idx = np.flatnonzero(corr >= m - EMPATE)
            i = int(idx.min()) if esperado is None else int(idx[np.argmin(np.abs(idx / QPS_REF - esperado))])
            melhor = (m, i / QPS_REF, r)
    return melhor[1], melhor[0], melhor[2]


def observar(caps: list[tuple[float, np.ndarray]], ref: np.ndarray) -> list[tuple[float, float, float]]:
    """[(instante, segundo do vídeo, correlação)] das capturas, com a posição do vídeo na tela fixa."""
    if not caps:
        return []
    passo = max(1, len(caps) // AMOSTRAS_RECORTE)
    rect = melhor_recorte([img for _, img in caps[::passo]], ref)
    obs, ultimo = [], None
    for t, img in caps:
        esperado = ultimo[1] + (t - ultimo[0]) if ultimo else None
        p, s, _ = posicao(img, ref, rect, esperado)
        obs.append((t, p, s))
        if s >= SCORE_MIN:
            ultimo = (t, p)
    return obs


def analisar(obs: list[tuple[float, float, float]], dur: float) -> dict:
    """obs = [(instante da captura, segundo do vídeo, correlação)]. Decide completo/cortado.

    Ninguém mexe no vídeo enquanto ele é assistido, então o segundo do vídeo só anda para a frente;
    se ele volta para perto do começo, o reel acabou e recomeçou. A duração publicada é estimada por
    onde ele estava + o tempo até a captura seguinte − onde ele já estava depois de recomeçar."""
    boas = [(t, p) for t, p, s in obs if s >= SCORE_MIN]
    res = {"duracao_arquivo": round(dur, 1), "capturas": len(obs), "reconhecidas": len(boas)}
    if len(boas) < 4:
        return {**res, "resultado": "inconclusivo", "motivo": "o vídeo na tela não foi reconhecido"}
    maximo = 0.0
    confiaveis = [(t, p) for t, p, s in obs if s >= SCORE_RECOMECO]
    for k, ((t0, p0), (t1, p1)) in enumerate(zip(boas, boas[1:])):
        maximo = max(maximo, p0)
        dt = t1 - t0
        if maximo >= VOLTA_DE and p1 <= dt + VOLTA_PARA and p1 < p0 - 4:
            # recomeço só vale com nota alta e confirmado pela captura seguinte (que segue do começo);
            # um quadro parecido com o começo no meio do vídeo não pode virar "cortado"
            if (t1, p1) not in confiaveis:
                continue
            seguinte = next(((t2, p2) for t2, p2 in confiaveis if t2 > t1), None)
            if seguinte and not (seguinte[1] <= p1 + (seguinte[0] - t1) + 2 and seguinte[1] < p0 - 4):
                continue
            publicado = max(p0, p0 + dt - p1)
            res.update(maximo_visto=round(maximo, 1), recomecou_em=round(t1, 1), duracao_publicada=round(publicado, 1))
            if publicado < dur - FOLGA:
                return {**res, "resultado": "cortado",
                        "motivo": f"o vídeo publicado recomeça depois de ~{publicado:.0f} s; o arquivo tem {dur:.0f} s"}
            return {**res, "resultado": "completo"}
    maximo = max(maximo, boas[-1][1])
    res["maximo_visto"] = round(maximo, 1)
    if maximo >= dur - FOLGA:
        return {**res, "resultado": "completo"}
    # reconheceu o vídeo e depois ele sumiu da tela de vez antes do fim: o app passou para outro
    # reel (acontece quando o vídeo acaba) ou fechou; nos dois casos não dá para dizer que está inteiro
    ultima = boas[-1][0]
    if obs[-1][0] - ultima >= 6:
        return {**res, "resultado": "cortado",
                "motivo": f"o vídeo saiu da tela em ~{maximo:.0f} s (o arquivo tem {dur:.0f} s)"}
    return {**res, "resultado": "inconclusivo", "motivo": f"só chegou a {maximo:.0f} s de {dur:.0f} s"}


# ─── reserva: a barra de progresso do app ───
# 14/12/2026: o reel do eq_onda (fundo de papel liso) não foi reconhecido quadro a quadro
# ("inconclusivo"), e a duração foi medida à mão pela barra de progresso do Instagram: a parte já
# tocada cresce da borda esquerda numa velocidade constante, então a duração publicada é a largura
# da tela dividida por essa velocidade (55,2 s medidos, 55,3 s no arquivo).
BARRA_DIF = 30                 # diferença mínima de cinza entre a parte tocada e a que falta
BARRA_LISO = 15                # desvio máximo de cinza dentro de cada parte da barra
BARRA_R2 = 0.98                # o avanço tem de ser uma reta (r² mínimo de cada trecho)
BARRA_PERCURSO = 0.10          # cada trecho tem de andar pelo menos 10% da largura


def _ponta_da_barra(linha: np.ndarray) -> int | None:
    """Onde termina a parte tocada de uma linha que pode ser a barra: um trecho liso desde a borda
    esquerda seguido de outro trecho liso de outra cor. None se a linha não tem essa cara."""
    W = linha.size
    c = float(np.median(linha[:4]))
    dif = (np.abs(linha - c) > BARRA_DIF).astype(np.int32)
    seguidos = np.convolve(dif, np.ones(4, np.int32), "valid") == 4
    if not seguidos.any():
        return None
    ponta = int(np.argmax(seguidos))
    if ponta < 2 or float(linha[:ponta].std()) > BARRA_LISO:
        return None
    resto = linha[ponta + 2: ponta + 2 + max(10, int(0.15 * W))]
    if resto.size < 10 or float(resto.std()) > BARRA_LISO or abs(float(resto.mean()) - c) < 40:
        return None
    return ponta


def _velocidade(serie: list[tuple[float, int]], W: int) -> float | None:
    """px/s da ponta da barra: trechos entre recomeços (a ponta volta para a esquerda), cada um uma
    reta; os trechos têm de concordar entre si."""
    trechos, atual = [], []
    for t, x in serie:
        if atual and x < atual[-1][1] - 0.25 * W:
            trechos.append(atual)
            atual = []
        atual.append((t, x))
    trechos.append(atual)
    vels, pesos = [], []
    for tr in trechos:
        if len(tr) < 4:
            continue
        t, x = np.array(tr, float).T
        if x.max() - x.min() < BARRA_PERCURSO * W:
            continue
        a, b = np.polyfit(t, x, 1)
        r2 = 1 - float(((x - (a * t + b)) ** 2).sum()) / (float(((x - x.mean()) ** 2).sum()) + 1e-9)
        if a <= 0 or r2 < BARRA_R2:
            return None        # um trecho torto: não é a barra (ou o vídeo travou); não arrisca
        vels.append(a)
        pesos.append(len(tr))
    if not vels or max(vels) > 1.1 * min(vels):
        return None
    return float(np.average(vels, weights=pesos))


def pela_barra(caps: list[tuple[float, np.ndarray]]) -> float | None:
    """Duração publicada (s) pela barra de progresso do app, procurada na metade de baixo da tela;
    None se nenhuma linha se comporta como barra. Só a metade de baixo: os vídeos do phyjs têm a
    própria barra de progresso no topo, que anda no ritmo do ARQUIVO e diria "inteiro" mesmo num
    reel cortado."""
    if len(caps) < 6:
        return None
    H, W = caps[0][1].shape
    achadas = []
    for y in range(int(H * 0.5), H):
        serie = [(t, p) for t, img in caps if (p := _ponta_da_barra(img[y].astype(np.int16))) is not None]
        if len(serie) < max(6, len(caps) // 3):
            continue
        v = _velocidade(serie, W)
        if v:
            achadas.append((len(serie), W / v))
    if not achadas:
        return None
    n_max = max(n for n, _ in achadas)
    return float(np.median([d for n, d in achadas if n >= 0.8 * n_max]))


def _reduzir(img) -> np.ndarray:
    from PIL import Image
    img = img.convert("L")
    return np.asarray(img.resize((int(img.width * ESCALA), int(img.height * ESCALA)), Image.BILINEAR))


def pela_barra_se_preciso(res: dict, caps: list[tuple[float, np.ndarray]], dur: float) -> dict:
    """Se os quadros não decidiram, a barra de progresso decide. Só diz "cortado" com folga grande
    (menos de 85% do arquivo): na dúvida fica inconclusivo, e o aviso pede para conferir no app.

    A barra também é o árbitro de um "cortado" dos quadros. 14/12/2026: o globo do tempo do gpcvsf
    (20,2 s) deu "recomeça depois de ~15 s", mas o reel estava inteiro (barra: 20,2 s; os quadros
    chegavam a 20,0 s). O globo quase igual em várias cenas fez um quadro do meio parecer o começo.
    Num corte de verdade (Wien, 13/12: ~16 s de 57 s) a barra anda mais rápido e confirma o corte."""
    if res["resultado"] not in ("inconclusivo", "cortado"):
        return res
    pub = pela_barra(caps)
    if pub is None:
        return res
    quadros = res.get("motivo", "") if res["resultado"] == "cortado" else ""
    res = {**res, "metodo": "barra de progresso", "duracao_publicada": round(pub, 1), "maximo_visto": round(pub, 1)}
    if abs(pub - dur) <= FOLGA:
        return {**res, "resultado": "completo", "motivo": f"pela barra de progresso: ~{pub:.1f} s de {dur:.1f} s"
                + (f" (os quadros diziam: {quadros})" if quadros else "")}
    if pub < 0.85 * dur:
        return {**res, "resultado": "cortado",
                "motivo": f"pela barra de progresso o reel tem ~{pub:.0f} s; o arquivo tem {dur:.0f} s"}
    return {**res, "motivo": f"{res.get('motivo', '')}; a barra de progresso indica ~{pub:.0f} s de {dur:.0f} s"}


def assistir(cel, video: Path, intervalo: float = 0.7, extra: float = 10.0, log=print) -> dict:
    """Assiste ao vídeo que está tocando na tela do celular e compara com `video`. As capturas são
    guardadas e analisadas no fim: primeiro acha onde o vídeo está na tela (várias capturas), depois
    em que segundo dele cada captura está."""
    ref, dur = referencia(video)
    caps = []
    t0 = time.monotonic()
    while (agora := time.monotonic() - t0) < dur * 1.2 + extra:
        caps.append((agora, _reduzir(cel.d.screenshot())))
        time.sleep(max(0.0, intervalo - (time.monotonic() - t0 - agora)))
    res = pela_barra_se_preciso(analisar(observar(caps, ref), dur), caps, dur)
    log(f"    conferência no app: {res['resultado']}"
        + (f" ({res['motivo']})" if res.get("motivo") else f" (até {res.get('maximo_visto')} s de {dur:.0f} s)"))
    return res


def de_capturas(arquivos: list[Path], video: Path) -> dict:
    """Mesma análise a partir de capturas já salvas. O nome dá o instante: "12.40.png" (segundos desde
    o início) ou "HH-MM-SS_….png"."""
    from PIL import Image
    ref, dur = referencia(video)
    caps, t_ini = [], None
    for a in sorted(arquivos):
        try:
            t = float(a.stem)
        except ValueError:
            hh, mm, ss = (int(x) for x in a.name[:8].split("-"))
            t = hh * 3600 + mm * 60 + ss
        t_ini = t if t_ini is None else t_ini
        caps.append((t - t_ini, _reduzir(Image.open(a))))
    obs = observar(caps, ref)
    return {**pela_barra_se_preciso(analisar(obs, dur), caps, dur),
            "obs": [(round(t, 1), round(p, 2), round(s, 2)) for t, p, s in obs]}
