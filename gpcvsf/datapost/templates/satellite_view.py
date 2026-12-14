"""Earth from above: fly a globe to a spot, reveal the latest cloud-free
Sentinel-2 image, wipe to an infrared composite, then the numbers."""
from __future__ import annotations

import io
import math
import re
from datetime import datetime

import numpy as np
from PIL import Image

from ..api import ApiError
from ..api.geo import clamp_bbox, s2_crosses_edge, s2_safe_bbox, square_bbox
from ..places import SATELLITE_SPOTS
from ..render.anim import ease_in_out, prog
from ..render.canvas import auto_levels, crop_frac, pil_to_surface
from ..render.globe import Globe, base_texture, glide, view_lat
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, stat_tile
from ..util import MESES, bbox_area_km2, dms, fold, num, slugify
from .base import Caption, Ctx, Param, Template
from .common import tag

MAX_DEG = 0.2  # API limit for satellite composites
CROP = 0.10    # composites carry a scale bar and north arrow near the edges; trim them
# Imagem cortada (13/12/2026: Floresta Amazônica saiu com metade vazia): a cena do Sentinel-2 só cobre a
# faixa que o satélite imageou; fora dela a API devolve pixels transparentes. Cada composição é medida na
# área que aparece no vídeo antes de virar vídeo; abaixo disto, a caixa é deslocada ou a cena é trocada.
COBERTURA_MIN = 0.999   # 14/12/2026: o usuário viu corte com 97,6%; margem quase zero
NUVENS = (20, 10, 35)    # max_cloud_cover a tentar: outro limite costuma trazer outra cena (outra órbita)
MAX_TENTATIVAS = 9       # composições true-color pedidas à API antes de desistir (cada uma leva segundos)
# Uma camada por vídeo, deslizando sobre a cor real (pedido do usuário em 14/12/2026, "separadamente,
# como no Amazonas e em Brasília"): cidade → só a camada urbana; mata e natureza → só a camada viva.
# Qual é qual vem da agenda (agenda.py: GEO_SAT e FLORESTA). De 13 a 14/12 as duas iam lado a lado.
# Nessas duas a camada é obrigatória: sem ela (ou cortada) a caixa/cena é trocada, nunca sai sem a
# cortina; a agrícola, se faltar, sai sem a comparação.
OBRIGATORIA = ("false-color", "urban")
# dica: a frase curta do vídeo (a camada para na metade direita). Cores conferidas nas composições da API
# (Porto de Santos, Plano Piloto, Manaus, 13/12/2026): na viva a vegetação sai vermelha; na urbana a
# vegetação sai verde e o construído, claro.
MODES = {
    "false-color": dict(label="Camada viva", title="O infravermelho mostra o que está vivo",
                        note="Camada viva (falsa cor no infravermelho próximo): vegetação viva aparece em vermelho",
                        dica="À direita, vermelho: vegetação viva"),
    "agriculture": dict(label="Bandas agrícolas", title="O infravermelho de ondas curtas mapeia as lavouras",
                        note="SWIR/NIR/azul: lavoura em crescimento fica verde vivo, solo exposto marrom",
                        dica="À direita, verde vivo: lavoura crescendo"),
    "urban": dict(label="Camada urbana", title="O infravermelho de ondas curtas mapeia a cidade",
                  note="Camada urbana (infravermelho de ondas curtas): área construída em tons claros, vegetação em verde",
                  dica="À direita, tons claros: área construída"),
}


def _vazio(raw: bytes) -> np.ndarray:
    """Máscara dos pixels sem dado (fora da faixa imageada). A API os devolve transparentes; sem canal
    alfa, só manchas grandes de preto puro contam (pixels pretos soltos são floresta/água escura)."""
    a = np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA"))
    if (a[..., 3] < 255).any():
        return a[..., 3] < 8
    from scipy import ndimage
    preto = a[..., :3].max(-1) == 0
    rot, n = ndimage.label(preto)
    if not n:
        return preto
    tam = np.bincount(rot.ravel())
    grandes = tam >= 0.002 * preto.size
    grandes[0] = False
    return grandes[rot]


def cobertura(raw: bytes) -> float:
    """Fração da área mostrada no vídeo (sem a margem CROP) que tem imagem de verdade."""
    v = _vazio(raw)
    h, w = v.shape
    v = v[int(h * CROP):int(h * (1 - CROP)), int(w * CROP):int(w * (1 - CROP))]
    return 1.0 - float(v.mean())


def lado_com_dado(raw: bytes, limite: float = 0.4) -> tuple[float, float] | None:
    """(dx leste, dy norte) em frações da caixa para deslizar na direção da parte com imagem."""
    v = ~_vazio(raw)
    if not v.any():
        return None
    h, w = v.shape
    ys, xs = np.nonzero(v)
    cx, cy = xs.mean() / w - 0.5, ys.mean() / h - 0.5   # linha 0 = norte
    n = math.hypot(cx, cy)
    if n < 1e-3:
        return None
    d = min(limite, (1.0 - float(v.mean())) + 0.12)
    return cx / n * d, -cy / n * d


def ndvi_words(v: float) -> str:
    if v < 0.1:
        return "quase só água, rocha, areia ou neve"
    if v < 0.2:
        return "quase só solo exposto ou construções"
    if v < 0.4:
        return "vegetação esparsa"
    if v < 0.6:
        return "vegetação moderada"
    return "vegetação densa e saudável"


def satellite_name(item_id: str | None) -> str:
    m = re.match(r"S2([ABCD])_", item_id or "")
    return f"Sentinel-2{m.group(1)}" if m else "Sentinel-2"


class SatelliteView(Template):
    def __init__(self):
        super().__init__(
            id="satellite-view", name="A Terra vista do alto", category="Vista do satélite",
            description="Latest cloud-free Sentinel-2 image of a place, a true-colour/infrared wipe and vegetation stats.",
            params={
                "spot": Param("0", "Curated spot (index or name, see `list`), 'lat,lon', or any place name"),
                "size": Param(None, f"Box height in degrees (max {MAX_DEG}); default per spot or 0.12"),
                "mode": Param("false-color", "Second composite for the wipe", choices=list(MODES)),
            })

    # -- data ------------------------------------------------------------------------
    @staticmethod
    def resolve_spot(ctx: Ctx, spot: str) -> tuple[str, str, float, float, float]:
        s = spot.strip()
        if re.fullmatch(r"\d+", s):
            return SATELLITE_SPOTS[int(s) % len(SATELLITE_SPOTS)]
        for sp in SATELLITE_SPOTS:
            if fold(sp[0]) == fold(s):
                return sp
        m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", s)
        if m:
            lat, lon = float(m.group(1)), float(m.group(2))
            return (dms(lat, lon), "", lat, lon, 0.12)
        g = ctx.apis.geo.geocode(s)
        parts = [p.strip() for p in g["name"].split(",")]
        return (parts[0], parts[-1] if len(parts) > 1 else "", float(g["lat"]), float(g["lon"]), 0.12)

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        name, sub, lat, lon, size = self.resolve_spot(ctx, p["spot"])
        if p["size"]:
            size = float(p["size"])
        size = min(size, MAX_DEG)
        geo = ctx.apis.geo
        modos = [p["mode"]]
        sx = 1 / max(0.2, math.cos(math.radians(lat)))
        # The composite endpoint answers 502 for a box that contains a Sentinel-2 tile edge (see
        # api/geo.py), e.g. Lençóis, São Paulo, Belo Horizonte. Slide the box off the edges first,
        # keeping the spot in frame (visible area = central 80%) when possible; then fall back to
        # plain retries in case the API fails for another reason (large boxes, upstream outage).
        fila: list[tuple[list[float], int, str, int]] = []   # (caixa, nuvens, nota, profundidade)
        for k, lim in ((1.0, 0.35), (0.6, 0.35), (1.0, 0.75), (0.6, 0.75), (1.0, 1.0)):
            hit = s2_safe_bbox(lat, lon, size * k, lim, MAX_DEG)
            if hit:
                fila.append((hit[0], NUVENS[0], f"{size * k:.3f}° slid {hit[1]:.2f}× off a tile edge" if hit[1] else "", 0))
        for k, dy, dx in ((1.0, 0, 0), (0.6, 0, 0), (0.6, 0, 0.3), (0.6, 0.3, 0)):
            fila.append((clamp_bbox(square_bbox(lat + dy * size * k, lon + dx * size * k * sx, size * k), MAX_DEG),
                         NUVENS[0], f"fallback {size * k:.3f}°", 0))

        def deslizada(bbox, raw):
            """Mesma caixa deslocada para o lado com imagem (sem cruzar borda de tile)."""
            lado = lado_com_dado(raw)
            if not lado:
                return None
            s_ = bbox[3] - bbox[1]
            cla, clo = (bbox[1] + bbox[3]) / 2, (bbox[0] + bbox[2]) / 2
            # novo centro, sem afastar o lugar escolhido mais que 0,38 da caixa (continua na área visível)
            oy, ox = (cla + lado[1] * s_ - lat) / s_, (clo + lado[0] * s_ * sx - lon) / (s_ * sx)
            r = math.hypot(ox, oy)
            if r > 0.38:
                ox, oy = ox * 0.38 / r, oy * 0.38 / r
            for k in (1.0, 0.7):
                b = clamp_bbox(square_bbox(lat + oy * s_, lon + ox * s_ * sx, s_ * k), MAX_DEG)
                if not s2_crosses_edge(b):
                    return b
            return None

        visto, last = set(), None
        escolha = None
        pedidos = 0
        while fila and pedidos < MAX_TENTATIVAS:
            bbox, nuvens, note, prof = fila.pop(0)
            key = (tuple(round(v, 4) for v in bbox), nuvens)
            if key in visto:
                continue
            visto.add(key)
            pedidos += 1
            try:
                tc = geo.satellite(bbox, "true-color", max_cloud_cover=nuvens)
                img_tc = geo.image(tc["image_url"])
            except ApiError as e:
                last = e
                ctx.log(f"  satellite composite failed ({note or 'centred'}): {e.code}")
                continue
            item = tc.get("source_item_id")
            cob = cobertura(img_tc)
            if cob < COBERTURA_MIN:
                last = RuntimeError(f"imagem cortada ({cob:.0%} com dado)")
                ctx.log(f"  imagem cortada: só {cob:.1%} da área tem dado na cena {item} ({note or 'centred'})")
                # 1º: a mesma cena com a caixa deslocada para o lado com imagem (até 2 vezes); depois outras
                # cenas (outro limite de nuvens costuma trazer outra passagem do satélite), cada uma também
                # com um deslocamento se vier cortada
                outras = []
                b2 = deslizada(bbox, img_tc) if prof < 2 else None
                if b2:
                    outras.append((b2, nuvens, "deslocada para o lado com imagem", prof + 1))
                if prof == 0:
                    outras += [(bbox, n, f"outra cena (nuvens ≤ {n}%)", 1) for n in NUVENS if n != nuvens]
                fila[:0] = outras
                continue
            camadas, falta = [], None
            for m in modos:
                try:
                    r = geo.satellite(bbox, m, max_cloud_cover=nuvens)
                    raw = geo.image(r["image_url"])
                except ApiError as e:
                    falta = f"{m} indisponível ({e.code})"
                    break
                if r.get("source_item_id") != item:
                    falta = f"{m} veio de outra cena ({r.get('source_item_id')})"
                    break
                c2 = cobertura(raw)
                if c2 < COBERTURA_MIN:
                    falta = f"{m} cortada ({c2:.1%} com dado)"
                    break
                camadas.append((m, r, raw))
            if falta and p["mode"] not in OBRIGATORIA:   # agrícola: sem a camada, o vídeo sai sem a comparação
                ctx.log(f"  {falta}; skipping the wipe")
                camadas, falta = [], None
            if falta:
                last = RuntimeError(falta)
                ctx.log(f"  camada recusada: {falta}; tentando outra caixa/cena")
                continue
            if note:
                ctx.log(f"  satellite box: {note}")
            escolha = (bbox, tc, img_tc, camadas)
            break
        if escolha is None:
            raise RuntimeError(f"nenhuma imagem Sentinel-2 completa para {name}: {last}")
        bbox, tc, img_tc, camadas = escolha
        b = tc.get("bbox") or bbox
        ndvi = next((r.get("ndvi") for m, r, _ in camadas if (r.get("ndvi") or {}).get("available")), None) \
            or tc.get("ndvi")
        return {
            "name": name, "sub": sub, "lat": lat, "lon": lon, "bbox": b, "mode": camadas[0][0] if camadas else None,
            "modes": [m for m, _, _ in camadas],
            "date": tc.get("acquisition_date"), "cloud": tc.get("cloud_cover"), "item": tc.get("source_item_id"),
            "ndvi": ndvi if (ndvi or {}).get("available") else None,
            # dimensions of what is shown after trimming CROP from each side
            "area_km2": bbox_area_km2(b) * (1 - 2 * CROP) ** 2,
            "w_km": (b[2] - b[0]) * 111.32 * math.cos(math.radians(lat)) * (1 - 2 * CROP),
            "h_km": (b[3] - b[1]) * 110.57 * (1 - 2 * CROP),
            "_img_tc": img_tc, "_camadas": [(m, raw) for m, _, raw in camadas],
        }

    def slug(self, data: dict, p: dict) -> str:
        return f"satellite-{slugify(data['name'])}"

    # -- story ---------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        th, u = ctx.theme, lay.u
        x, y, w, h = lay.body
        sat = satellite_name(data["item"])
        year = (data["date"] or "")[:4]
        def load(raw):
            return pil_to_surface(crop_frac(auto_levels(Image.open(io.BytesIO(raw))), CROP))

        surf_tc = load(data["_img_tc"])
        surfs = [(m, load(raw)) for m, raw in data.get("_camadas", [])]
        surf_m2 = surfs[0][1] if surfs else None
        when = datetime.strptime(data["date"], "%Y-%m-%d") if data["date"] else None
        mode = MODES.get(data["mode"] or "", None)
        size_txt = f"≈ {num(data['w_km'], 1 if data['w_km'] < 10 else 0)} × {num(data['h_km'], 1 if data['h_km'] < 10 else 0)} km"

        if lay.tall:
            R = min(w * 0.42, 360 * u)
            gx, gy = x + w / 2, y + h - R - 6 * u
            col_w = w
        else:
            R = min(h * 0.36, w * 0.30)
            gx, gy = x + w - R - 6 * u, y + h / 2 + 30 * u
            col_w = w - 2 * R - 44 * u
        globe = Globe(2 * R)
        tex = base_texture(1.0)
        target = (data["lon"], view_lat(data["lat"]))
        start = (target[0] - 80, 15.0)

        def hook(cv, lay, t, a):
            yb = headline(cv, lay, t, a, "A Terra vista do alto", data["name"], data["sub"] or None,
                          size=(96 if lay.tall else 60) * u, max_lines=2 if lay.tall else 3, width=col_w)
            lon0, lat0 = glide(start, target, prog(t, 0.2, 2.2, ease_in_out))
            zoom = 1 + 0.25 * prog(t, 2.6, 1.2, ease_in_out)
            ga = min(1.0, prog(t, 0.0, 0.6)) * a  # next scene has no globe: fade it with the scene
            globe.draw(cv, gx, gy, R * zoom, tex, lon0, lat0, ga, coast=("#ffffff", 0.5))
            sx, sy, vis = globe.screen(data["lat"], data["lon"], lon0, lat0, gx, gy, R * zoom)
            if vis:
                globe.marker(cv, sx, sy, th.accent, t, ga * prog(t, 2.0, 0.4))
            ca, cdy = enter(t, 0.6, a)
            cv.text(x, yb + 40 * u + cdy, dms(data["lat"], data["lon"]), (32 if lay.tall else 26) * u, 650, "ink2",
                    ca, anchor="lt", max_w=col_w)

        def img_box(yb):
            top = yb + 34 * u
            return x, top, w, y + h - top

        def reveal(cv, lay, t, a):
            yb = headline(cv, lay, t, a, f"{sat} · {when.day:02d} {MESES[when.month - 1]} {when.year}" if when else sat,
                          data["name"], None,
                          size=(70 if lay.tall else 52) * u, max_lines=1)
            bx, by, bw, bh = img_box(yb)
            ia = a  # crossfades straight from the globe; no empty gap between scenes
            z = 1.0 + 0.16 * prog(t, 0.0, 6.0, ease_in_out)
            cv.image(surf_tc, bx, by, bw, bh, ia, zoom=z, radius=24 * u)
            cv.rrect(bx, by, bw, bh, 24 * u, stroke="ink", lw=2 * u, stroke_alpha=0.15, alpha=ia)
            pa, _ = enter(t, 0.8, a)
            pw, ph = cv.pill(bx + 20 * u, by + bh - 70 * u, size_txt, 26 * u, fg="#ffffff", bg="#000000", alpha=pa,
                             bg_alpha=0.55)
            cv.pill(bx + bw - 20 * u, by + 20 * u, "Cor real", 24 * u, fg="#ffffff", bg="#000000", alpha=pa,
                    bg_alpha=0.55, anchor="r")

        def compare(cv, lay, t, a):
            yb = headline(cv, lay, t, a, mode["label"], mode["title"], None,
                          size=(70 if lay.tall else 52) * u, max_lines=2 if lay.tall else 1)
            bx, by, bw, bh = img_box(yb)
            z = 1.16
            cv.image(surf_tc, bx, by, bw, bh, a, zoom=z, radius=24 * u)
            # wipe: the infrared layer slides in from the right, then settles at 50 %
            p1 = prog(t, 0.4, 2.2, ease_in_out)
            p2 = prog(t, 3.0, 1.2, ease_in_out)
            f = 1 - p1 * 0.92 + p2 * 0.42
            sx = bx + bw * f
            c = cv.ctx
            c.save()
            c.rectangle(sx, by, bx + bw - sx, bh)
            c.clip()
            cv.image(surf_m2, bx, by, bw, bh, a, zoom=z, radius=24 * u)
            c.restore()
            cv.rrect(bx, by, bw, bh, 24 * u, stroke="ink", lw=2 * u, stroke_alpha=0.15, alpha=a)
            if bx + 2 * u < sx < bx + bw - 2 * u:
                cv.line([(sx, by), (sx, by + bh)], "#ffffff", 4 * u, a)
                my = by + bh / 2
                cv.circle(sx, my, 24 * u, fill="#ffffff", alpha=a)
                for d in (-1, 1):
                    cv.line([(sx + d * 6 * u, my - 8 * u), (sx + d * 14 * u, my), (sx + d * 6 * u, my + 8 * u)],
                            "#000000", 3.5 * u, a)
            la = a * prog(t, 0.6, 0.4)
            cv.pill(bx + 20 * u, by + 20 * u, "Cor real", 24 * u, fg="#ffffff", bg="#000000", alpha=la, bg_alpha=0.55)
            cv.pill(bx + bw - 20 * u, by + 20 * u, mode["label"], 24 * u, fg="#ffffff", bg="#000000", alpha=la,
                    bg_alpha=0.55, anchor="r")
            na, _ = enter(t, 3.4, a)   # quando a cortina já parou na metade
            if cv.measure(mode["dica"], 23 * u, 700) < bw - 80 * u:
                cv.pill(bx + 20 * u, by + bh - 70 * u, mode["dica"], 23 * u, fg="#ffffff", bg="#000000", alpha=na,
                        bg_alpha=0.6)

        def facts(cv, lay, t, a):
            yb = headline(cv, lay, t, a, "Em números", f"{data['name']} a 786 km de altura",
                          size=(70 if lay.tall else 52) * u, max_lines=2)
            top = yb + 44 * u
            cta = 70 * u
            gap = 22 * u
            tw = (w - gap) / 2
            th_ = min((y + h - cta - top - gap) / 2, (300 if lay.tall else 240) * u)
            nd = data["ndvi"]
            tiles = []
            if nd:
                tiles.append(("Índice de vegetação", num(nd["mean"] * prog(t, 0.3, 1.0), 2), "NDVI", ndvi_words(nd["mean"])))
            tiles.append(("Área mostrada", num(data["area_km2"] * prog(t, 0.4, 1.0)), "km²", size_txt))
            if data["cloud"] is not None:
                tiles.append(("Nuvens", num(data["cloud"] * prog(t, 0.5, 1.0), 1 if data["cloud"] < 10 else 0),
                              "%", "na cena original"))
            tiles.append(("Capturada em", f"{when.day} {MESES[when.month - 1]}" if when else "–", "", f"{sat}, {year}"))
            for k, (lab, val, unit, sub) in enumerate(tiles[:4]):
                r, c = divmod(k, 2)
                ta, tdy = enter(t, 0.15 + k * 0.1, a, 0.5, 40 * u)
                stat_tile(cv, x + c * (tw + gap), top + r * (th_ + gap) + tdy, tw, th_, lab, val, unit, sub, ta,
                          value_size=min(th_ * 0.38, 100 * u))
            ca, cdy = enter(t, 0.9, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        scenes = [Scene(3.8, hook, "hook"), Scene(5.6, reveal, "reveal")]
        if surf_m2 is not None and mode:
            scenes.append(Scene(6.8, compare, "compare"))
        scenes.append(Scene(4.6, facts, "facts"))
        src = f"Contém dados Copernicus Sentinel modificados ({year}) · via OpenDataset Geo" if year else \
            "Copernicus Sentinel-2 via OpenDataset Geo"
        return Story(scenes, Chrome(ctx.brand.mark, self.category, src), cover_time=5.0)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        sat = satellite_name(data["item"])
        where = data["name"] + (f", {data['sub']}" if data["sub"] else "")
        facts = []
        if data["ndvi"]:
            facts.append(f"Índice de vegetação médio (NDVI) {num(data['ndvi']['mean'], 2)}: "
                         f"{ndvi_words(data['ndvi']['mean'])}")
        facts.append(f"Área mostrada: {num(data['area_km2'])} km² (≈ {num(data['w_km'], 1)} × {num(data['h_km'], 1)} km)")
        for m in data.get("modes") or ([data["mode"]] if data["mode"] else []):
            facts.append(MODES[m]["note"])
        if data["cloud"] is not None:
            facts.append(f"Nuvens na cena: {num(data['cloud'], 1)}%")
        year = (data["date"] or "")[:4]
        return Caption(
            title=f"Do espaço: {data['name']} pelas lentes do {sat}",
            hook=f"{where}: imagem do satélite {sat}, a 786 km de altura"
                 + (f" em {'/'.join(reversed(data['date'].split('-')))}." if data["date"] else "."),
            facts=facts,
            hashtags=["terravistadoalto", "satelite", "sentinel2", tag(data["name"]), "sensoriamentoremoto", "geografia",
                      "dados"],
            source=f"Contém dados Copernicus Sentinel modificados ({year}), via OpenDataset Geo" if year
            else "Imagens: Copernicus Sentinel-2 via OpenDataset Geo",
            emoji="🛰️")
