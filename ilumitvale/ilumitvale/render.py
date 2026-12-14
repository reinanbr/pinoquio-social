"""Vídeos verticais (1080x1920) do ilumitvale, quadro a quadro com Pillow, codificados pelo ffmpeg
(VAAPI quando houver, senão libx264). Sem selo de "do dia": o vídeo é a citação ou a obra.

Visuais de impressão, sem a cara de vídeo feito por IA (fundo preto com brilho, ciano, roxo):
papel, linho, lousa, jornal, caderno, pergaminho (citação) e paredes de museu (arte)."""
from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
FONTES = RAIZ / "assets" / "fontes"
W, H, FPS = 1080, 1920, 30
MARGEM = 110
SANS = "/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf"


def fonte(tam: int, italico: bool = False, peso: str = "Regular") -> ImageFont.FreeTypeFont:
    arq = FONTES / ("EBGaramond-Italic[wght].ttf" if italico else "EBGaramond[wght].ttf")
    f = ImageFont.truetype(str(arq), tam)
    try:
        f.set_variation_by_name(peso)
    except Exception:
        pass
    return f


def fonte_sans(tam: int) -> ImageFont.FreeTypeFont:
    for arq in (SANS, "/usr/share/fonts/gnu-free/FreeSans.otf"):
        if Path(arq).exists():
            return ImageFont.truetype(arq, tam)
    return ImageFont.load_default(tam)


@dataclass(frozen=True)
class Estilo:
    nome: str
    fundo: str
    tinta: str
    suave: str
    destaque: str
    padrao: str = "papel"   # papel | linho | lousa | colunas | caderno | pergaminho | parede


CITACAO = {
    "papel": Estilo("papel", "#F2EDE3", "#1E1B16", "#6B6255", "#9B2C1F", "papel"),
    "linho": Estilo("linho", "#E6DFD0", "#272320", "#6A6157", "#3F5E4A", "linho"),
    "lousa": Estilo("lousa", "#2A3530", "#EEEADF", "#B3BCB4", "#E3B65B", "lousa"),
    "jornal": Estilo("jornal", "#EDEAE2", "#121212", "#555049", "#B3122B", "colunas"),
    "caderno": Estilo("caderno", "#FBF7EE", "#1E2430", "#5E6675", "#1D4ED8", "caderno"),
    "pergaminho": Estilo("pergaminho", "#E8D9BA", "#3A2817", "#76604A", "#7A3E12", "pergaminho"),
}
ARTE = {
    "verde": Estilo("verde", "#2F4A3A", "#F3EFE6", "#C9CFC4", "#D8B46A", "parede"),
    "bordo": Estilo("bordo", "#5A1F28", "#F6EEE8", "#D9C2C0", "#E2C27A", "parede"),
    "gesso": Estilo("gesso", "#E9E5DC", "#1F1D1A", "#6A655C", "#8A5A2B", "parede"),
    "grafite": Estilo("grafite", "#4A4E52", "#F1EFEA", "#C8C9C6", "#D9B26F", "parede"),
    "azul": Estilo("azul", "#2D3E55", "#F2EFE8", "#C3CAD4", "#D8B46A", "parede"),
    "ocre": Estilo("ocre", "#B7864A", "#231A10", "#4E3B25", "#5A1F28", "parede"),
}


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def fundo(e: Estilo, semente: int = 7) -> Image.Image:
    """Fundo fixo do estilo (desenho só nas bordas e no rodapé, que a interface dos apps cobre)."""
    rng = np.random.default_rng(semente)
    base = np.zeros((H, W, 3), np.float32) + np.array(_rgb(e.fundo), np.float32)
    if e.padrao in ("papel", "pergaminho", "linho", "parede"):
        grao = rng.normal(0, 3.2 if e.padrao != "parede" else 2.2, (H, W, 1))
        base += grao
    if e.padrao == "pergaminho":  # bordas mais escuras, como papel envelhecido
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.maximum(np.abs(xx - W / 2) / (W / 2), np.abs(yy - H / 2) / (H / 2))
        base *= (1 - 0.16 * np.clip((d - 0.72) / 0.28, 0, 1) ** 1.6)[..., None]
    if e.padrao == "parede":  # luz de museu: mais clara no alto, sem brilho colorido
        yy = np.linspace(0, 1, H)[:, None, None]
        base *= (1.06 - 0.12 * yy)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    tinta = _rgb(e.tinta)
    if e.padrao == "linho":  # trama fina
        for x in range(0, W, 6):
            d.line([(x, 0), (x, H)], fill=tuple(int(c * 0.97) for c in _rgb(e.fundo)), width=1)
        for y in range(0, H, 6):
            d.line([(0, y), (W, y)], fill=tuple(int(c * 0.975) for c in _rgb(e.fundo)), width=1)
    elif e.padrao == "lousa":  # manchas de giz apagado + moldura de madeira
        camada = Image.new("L", (W, H), 0)
        dc = ImageDraw.Draw(camada)
        for _ in range(9):
            cx, cy = rng.uniform(0, W), rng.uniform(0, H)
            rx, ry = rng.uniform(220, 420), rng.uniform(60, 140)
            dc.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=int(rng.uniform(8, 16)))
        camada = camada.filter(ImageFilter.GaussianBlur(40))
        img = Image.composite(Image.new("RGB", (W, H), tinta), img, camada)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W - 1, H - 1], outline="#6B4A2B", width=26)
    elif e.padrao == "colunas":  # jornal: fio duplo no topo, colunas de texto fingido no rodapé
        d.line([(40, 34), (W - 40, 34)], fill=tinta, width=5)
        d.line([(40, 48), (W - 40, 48)], fill=tinta, width=2)
        cor = tuple(int(c * 0.86) for c in _rgb(e.fundo))
        for col in range(3):
            x0 = 40 + col * (W - 80) // 3
            for k in range(14):
                y = H - 330 + k * 22
                comp = (W - 80) // 3 - 30 - (int(rng.uniform(0, 80)) if k % 5 == 4 else 0)
                d.line([(x0, y), (x0 + comp, y)], fill=cor, width=6)
    elif e.padrao == "caderno":  # pauta azul + margem vermelha dupla
        for y in range(52, H, 68):
            d.line([(0, y), (W, y)], fill="#D7E1F0", width=2)
        for x in (62, 74):
            d.line([(x, 0), (x, H)], fill="#E9A6A0", width=2)
    return img


def quebrar(texto: str, f: ImageFont.FreeTypeFont, largura: int) -> list[str]:
    linhas = []
    for paragrafo in texto.split("\n"):
        atual = ""
        for palavra in paragrafo.split():
            teste = f"{atual} {palavra}".strip()
            if f.getlength(teste) <= largura or not atual:
                atual = teste
            else:
                linhas.append(atual)
                atual = palavra
        linhas.append(atual)
    return linhas


def _ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Codificador:
    """Recebe quadros RGB (Pillow) e grava o MP4 com a trilha (ffmpeg)."""

    def __init__(self, saida: Path, dur: float, audio: Path | None, inicio_audio: float = 0.0):
        self.saida = saida
        vaapi = Path("/dev/dri/renderD128").exists()
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        if vaapi:
            cmd += ["-vaapi_device", "/dev/dri/renderD128"]
        cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
        if audio:
            cmd += ["-ss", f"{inicio_audio:.2f}", "-i", str(audio)]
        if vaapi:
            cmd += ["-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi", "-qp", "20"]
        else:
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p"]
        if audio:
            cmd += ["-map", "0:v", "-map", "1:a", "-af",
                    f"afade=t=in:d=0.6,afade=t=out:st={max(0, dur - 2.0):.2f}:d=2.0,volume=0.9",
                    "-c:a", "aac", "-b:a", "160k", "-shortest"]
        cmd += ["-t", f"{dur:.2f}", "-movflags", "+faststart", str(saida)]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def quadro(self, img: Image.Image) -> None:
        self.p.stdin.write(img.convert("RGB").tobytes())

    def fechar(self) -> None:
        self.p.stdin.close()
        if self.p.wait() != 0:
            raise RuntimeError(f"ffmpeg falhou ao gravar {self.saida}")


def _camada_texto(linhas: list[tuple[str, ImageFont.FreeTypeFont, str]], largura: int,
                  alinhar: str = "esquerda", entre: float = 1.28) -> tuple[Image.Image, list[tuple[int, int]]]:
    """Desenha as linhas numa camada transparente; devolve a camada e (y0, y1) de cada linha."""
    alturas = [int(f.size * entre) for _, f, _ in linhas]
    camada = Image.new("RGBA", (largura, sum(alturas) + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    y, faixas = 0, []
    for (txt, f, cor), h in zip(linhas, alturas):
        x = (largura - f.getlength(txt)) / 2 if alinhar == "centro" else 0
        d.text((x, y), txt, font=f, fill=cor)
        faixas.append((y, y + h))
        y += h
    return camada, faixas


def video_citacao(c: dict, estilo: Estilo, saida: Path, marca: str, audio: Path | None = None,
                  inicio_audio: float = 0.0) -> tuple[float, Path]:
    """Citação linha a linha; depois autor e obra. Devolve (duração, capa.jpg)."""
    texto = c["texto"].strip()
    larg = W - 2 * MARGEM
    for tam in (96, 88, 80, 72, 66, 60, 56, 52, 48, 44, 40):
        f = fonte(tam)
        linhas = quebrar(texto, f, larg)
        if len(linhas) * tam * 1.28 <= 980:
            break
    tinta, suave, dest = estilo.tinta, estilo.suave, estilo.destaque
    camada, faixas = _camada_texto([(l, f, tinta) for l in linhas], larg)
    aspas = fonte(int(tam * 3.2), peso="SemiBold")
    autor = c["autor"].upper()
    obra = c.get("obra", "")
    local = c.get("local", "")
    f_autor, f_obra = fonte(40, peso="SemiBold"), fonte(36, italico=True)
    rodape_linhas = [(f"— {autor}", f_autor, dest)]
    for l in quebrar(", ".join(x for x in (obra, local) if x), f_obra, larg):
        rodape_linhas.append((l, f_obra, suave))
    rodape, _ = _camada_texto(rodape_linhas, larg, entre=1.35)
    bloco_h = camada.height + 70 + rodape.height
    y0 = int(max(300, (H - bloco_h) / 2 - 60))
    base = fundo(estilo)
    marca_f = fonte_sans(30)
    dm = ImageDraw.Draw(base)
    dm.text((MARGEM - 30, H - 150), marca, font=marca_f, fill=suave)

    leitura = max(6.0, len(texto) / 16.0)  # ~16 caracteres por segundo
    t_linha = [0.7 + leitura * (faixas[k][0] / max(1, faixas[-1][1])) * 0.85 for k in range(len(linhas))]
    t_rodape = t_linha[-1] + 0.9
    dur = round(min(22.0, max(10.0, t_rodape + 3.5 + len(texto) / 40.0)), 2)
    cod = Codificador(saida, dur, audio, inicio_audio)
    capa = None
    n = int(dur * FPS)
    for i in range(n):
        t = i / FPS
        img = base.copy()
        a = _ease(t / 0.6)
        if a > 0:  # aspas grandes
            ca = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(ca).text((MARGEM - 26, y0 - aspas.size * 0.62 + (1 - a) * 18), "“", font=aspas,
                                    fill=_rgb(dest) + (int(255 * a * 0.9),))
            img.paste(ca, (0, 0), ca)
        for k, (ya, yb) in enumerate(faixas):
            a = _ease((t - t_linha[k]) / 0.45)
            if a <= 0:
                continue
            pedaco = camada.crop((0, ya, larg, yb))
            if a < 1:
                alfa = pedaco.getchannel("A").point(lambda v, a=a: int(v * a))
                pedaco.putalpha(alfa)
            img.paste(pedaco, (MARGEM, int(y0 + ya + (1 - a) * 14)), pedaco)
        a = _ease((t - t_rodape) / 0.6)
        if a > 0:
            yr = y0 + camada.height + 40
            d = ImageDraw.Draw(img)
            d.line([(MARGEM, yr), (MARGEM + int(120 * a), yr)], fill=dest, width=3)
            r = rodape.copy()
            if a < 1:
                r.putalpha(r.getchannel("A").point(lambda v, a=a: int(v * a)))
            img.paste(r, (MARGEM, yr + 30), r)
        cod.quadro(img)
        if capa is None and t >= t_rodape + 0.8:
            capa = img.copy()
    cod.fechar()
    arq_capa = saida.with_name("capa.jpg")
    (capa or img).save(arq_capa, quality=92)
    return dur, arq_capa


def _moldura(obra: Image.Image, larg: int, alt: int, estilo: Estilo) -> Image.Image:
    """Obra com passe-partout fino e filete, com sombra suave na parede."""
    o = obra.copy()
    o.thumbnail((larg, alt), Image.LANCZOS)
    pp = 18  # passe-partout
    fil = 6  # filete
    q = Image.new("RGBA", (o.width + 2 * (pp + fil), o.height + 2 * (pp + fil)), (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    d.rectangle([0, 0, q.width - 1, q.height - 1], fill=(28, 24, 20, 255))
    d.rectangle([fil, fil, q.width - fil - 1, q.height - fil - 1], fill=(246, 242, 233, 255))
    q.paste(o, (fil + pp, fil + pp))
    sombra = Image.new("RGBA", (q.width + 80, q.height + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rectangle([40, 52, q.width + 40, q.height + 52], fill=(0, 0, 0, 90))
    sombra = sombra.filter(ImageFilter.GaussianBlur(18))
    sombra.paste(q, (40, 40), q)
    return sombra


def video_arte(obra: dict, img_arq: Path, estilo: Estilo, saida: Path, marca: str, textos: dict,
               audio: Path | None = None, inicio_audio: float = 0.0, dur: float = 16.0) -> tuple[float, Path]:
    """Parte 1: a obra emoldurada na parede + etiqueta do museu. Parte 2: passeio por um detalhe."""
    original = Image.open(img_arq).convert("RGB")
    original.thumbnail((2400, 2400), Image.LANCZOS)
    base = fundo(estilo)
    quadro = _moldura(original, W - 2 * 90, 1060, estilo)
    qx = (W - quadro.width) // 2
    qy = max(170, 760 - quadro.height // 2)
    # etiqueta (cartão do museu)
    larg = W - 2 * MARGEM
    f_tit, f_txt, f_peq = fonte(54, peso="SemiBold"), fonte(38), fonte(32, italico=True)
    linhas = [(l, f_tit, estilo.tinta) for l in quebrar(textos["titulo"], f_tit, larg)[:3]]
    for l in textos["linhas"]:
        linhas += [(x, f_txt, estilo.suave) for x in quebrar(l, f_txt, larg)]
    linhas.append((textos["acervo"], f_peq, estilo.suave))
    etiqueta, _ = _camada_texto(linhas, larg, entre=1.3)
    ey = min(H - 260 - etiqueta.height, qy + quadro.height + 10)
    dm = ImageDraw.Draw(base)
    dm.text((MARGEM - 30, H - 150), marca, font=fonte_sans(30), fill=estilo.suave)
    # parte 2: recorte do detalhe (preenche a tela), passeio lento
    escala = max(W / original.width, H / original.height) * 1.55
    grande = original.resize((int(original.width * escala), int(original.height * escala)), Image.BILINEAR)
    gx = max(0, grande.width - W)
    gy = max(0, grande.height - H)
    t_troca = dur * 0.55
    cod = Codificador(saida, dur, audio, inicio_audio)
    capa = None
    for i in range(int(dur * FPS)):
        t = i / FPS
        if t < t_troca + 0.8:
            img = base.copy()
            z = 1 + 0.035 * _ease(t / t_troca)
            q = quadro if z == 1 else quadro.resize((int(quadro.width * z), int(quadro.height * z)), Image.BILINEAR)
            img.paste(q, (int(W / 2 - q.width / 2), int(qy + quadro.height / 2 - q.height / 2)), q)
            a = _ease((t - 1.2) / 0.8)
            if a > 0:
                e = etiqueta.copy()
                if a < 1:
                    e.putalpha(e.getchannel("A").point(lambda v, a=a: int(v * a)))
                img.paste(e, (MARGEM, int(ey + (1 - a) * 12)), e)
            if capa is None and t >= 2.4:
                capa = img.copy()
        if t >= t_troca:
            p = _ease((t - t_troca) / (dur - t_troca))
            x = int(gx * (0.25 + 0.5 * p))
            y = int(gy * (0.35 + 0.2 * math.sin(p * math.pi / 2)))
            det = grande.crop((x, y, x + W, y + H))
            a = _ease((t - t_troca) / 0.8)
            img = det if a >= 1 else Image.blend(img, det, a)
        cod.quadro(img)
    cod.fechar()
    arq_capa = saida.with_name("capa.jpg")
    (capa or img).save(arq_capa, quality=92)
    return dur, arq_capa
