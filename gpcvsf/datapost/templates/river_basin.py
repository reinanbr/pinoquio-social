"""River basin: the land that drains to one river outlet, delineated from
elevation data. The map fades in, its stream network draws from the smallest
tributaries to the main stem, then the size of the basin in familiar terms."""
from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image

from ..places import RIO_PT, RIOS_BR, RIVERS
from ..render.anim import ease_in_out, prog
from ..render.canvas import MercatorFrame, fit_rect, pil_to_surface
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, hero_value, stat_tile
from ..util import num, slugify
from ..world import describe_location
from .base import Caption, Ctx, Param, Template
from .common import tag

SOURCE = "Relevo: Mapzen terrain tiles · Rios © colaboradores do OpenStreetMap · via OpenDataset Geo"
SOURCE_SHORT = "Dados: relevo Mapzen + © colaboradores do OpenStreetMap, via OpenDataset Geo"
MIN_AREA_KM2 = 2000  # smaller results mean the API snapped to a local creek, not the river

# Total area, km² (rounded; CIA World Factbook). Used for "about the size of …".
COUNTRY_AREAS = {
    "Belgium": 30_528, "Switzerland": 41_277, "the Netherlands": 41_543, "Denmark": 43_094, "Costa Rica": 51_100,
    "Croatia": 56_594, "Sri Lanka": 65_610, "Ireland": 70_273, "Portugal": 92_090, "Hungary": 93_028,
    "South Korea": 99_720, "Iceland": 103_000, "Cuba": 110_860, "Greece": 131_957, "Nepal": 147_181,
    "Uruguay": 176_215, "Syria": 185_180, "Senegal": 196_722, "Romania": 238_391, "the UK": 243_610,
    "Ecuador": 283_561, "Italy": 301_340, "Poland": 312_685, "Norway": 323_802, "Germany": 357_022,
    "Japan": 377_915, "Paraguay": 406_752, "Sweden": 450_295, "Spain": 505_370, "France": 551_500,
    "Ukraine": 603_550, "Chile": 756_102, "Türkiye": 783_562, "Pakistan": 796_095, "Venezuela": 912_050,
    "Egypt": 1_001_450, "Colombia": 1_138_910, "South Africa": 1_219_090, "Peru": 1_285_216,
    "Mongolia": 1_564_116, "Iran": 1_648_195, "Mexico": 1_964_375, "Saudi Arabia": 2_149_690,
    "Argentina": 2_780_400, "India": 3_287_263, "Australia": 7_741_220, "Brazil": 8_515_770,
}


# nome em português, com artigo (para "do tamanho da Alemanha", "maior que Portugal")
PAIS_ARTIGO = {
    "Belgium": "a Bélgica", "Switzerland": "a Suíça", "the Netherlands": "os Países Baixos", "Denmark": "a Dinamarca",
    "Costa Rica": "a Costa Rica", "Croatia": "a Croácia", "Sri Lanka": "o Sri Lanka", "Ireland": "a Irlanda",
    "Portugal": "Portugal", "Hungary": "a Hungria", "South Korea": "a Coreia do Sul", "Iceland": "a Islândia",
    "Cuba": "Cuba", "Greece": "a Grécia", "Nepal": "o Nepal", "Uruguay": "o Uruguai", "Syria": "a Síria",
    "Senegal": "o Senegal", "Romania": "a Romênia", "the UK": "o Reino Unido", "Ecuador": "o Equador",
    "Italy": "a Itália", "Poland": "a Polônia", "Norway": "a Noruega", "Germany": "a Alemanha", "Japan": "o Japão",
    "Paraguay": "o Paraguai", "Sweden": "a Suécia", "Spain": "a Espanha", "France": "a França",
    "Ukraine": "a Ucrânia", "Chile": "o Chile", "Türkiye": "a Turquia", "Pakistan": "o Paquistão",
    "Venezuela": "a Venezuela", "Egypt": "o Egito", "Colombia": "a Colômbia", "South Africa": "a África do Sul",
    "Peru": "o Peru", "Mongolia": "a Mongólia", "Iran": "o Irã", "Mexico": "o México",
    "Saudi Arabia": "a Arábia Saudita", "Argentina": "a Argentina", "India": "a Índia",
    "Australia": "a Austrália", "Brazil": "o Brasil",
}


def _de(nome: str) -> str:
    """'a Alemanha' → 'da Alemanha'; 'Portugal' → 'de Portugal'."""
    art, _, resto = nome.partition(" ")
    return f"d{art} {resto}" if art in ("o", "a", "os", "as") else f"de {nome}"


# Área dos estados brasileiros, km² (IBGE, arredondada), com artigo — para bacias dentro do Brasil.
ESTADOS_AREA = {
    "o Amazonas": 1_559_000, "o Pará": 1_245_000, "Mato Grosso": 903_000, "Minas Gerais": 586_500,
    "a Bahia": 564_700, "Mato Grosso do Sul": 357_100, "Goiás": 340_200, "o Maranhão": 329_600,
    "o Rio Grande do Sul": 281_700, "o Tocantins": 277_400, "o Piauí": 251_600, "São Paulo": 248_200,
    "Rondônia": 237_800, "Roraima": 223_600, "o Paraná": 199_300, "o Acre": 164_100, "o Ceará": 148_900,
    "o Amapá": 142_800, "Pernambuco": 98_100, "Santa Catarina": 95_700, "a Paraíba": 56_500,
    "o Rio Grande do Norte": 52_800, "o Espírito Santo": 46_100, "o Rio de Janeiro": 43_700, "Alagoas": 27_800,
    "Sergipe": 21_900,
}


def compare_area(km2: float, brasil: bool = False) -> str:
    """'mais ou menos do tamanho da Alemanha' / 'maior que a Espanha' (ou estados, se brasil)."""
    tabela = ESTADOS_AREA if brasil else {PAIS_ARTIGO.get(k, k): v for k, v in COUNTRY_AREAS.items()}
    pt, area = min(tabela.items(), key=lambda kv: abs(math.log(km2 / kv[1])))
    r = km2 / area
    if 0.88 <= r <= 1.14:
        return f"mais ou menos do tamanho {_de(pt)}"
    if r > 1:
        return f"maior que {pt}"
    return f"um pouco menor que {pt}" if r > 0.75 else f"{num(r * 100)}% do tamanho {_de(pt)}"


def rio_pt(river: str) -> tuple[str, str]:
    """('Reno', 'rio Reno') — nome curto e nome com 'rio' na frente."""
    nome = RIO_PT.get(river, river.replace(" River", ""))
    if nome.startswith("Rio ") and "(" not in nome:   # "Rio Tietê" → ("Tietê", "rio Tietê")
        nome = nome[4:]
    return nome, (nome if nome.lower().startswith("rio ") else f"rio {nome}")


class RiverBasin(Template):
    def __init__(self):
        super().__init__(
            id="river-basin", name="Bacia hidrográfica", category="Geografia",
            description="The land that drains to a river, delineated from elevation data, with its stream network.",
            params={
                "river": Param("Rhine", "River name (English or local); curated: " + ", ".join(RIVERS)),
                "style": Param("physical", "Base map style", choices=["physical", "hypsometric", "grayscale"]),
            })

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        geo = ctx.apis.geo
        r = geo.basin(p["river"], style=p["style"])
        area = float(r.get("area_km2") or 0)
        if area < MIN_AREA_KM2:
            raise ValueError(f"a API delimitou só {num(area, 1)} km² para {p['river']!r} (pegou um córrego perto de "
                             f"{r.get('river', {}).get('display_name', '?')}); tente um destes: {', '.join(RIOS_BR + RIVERS)}")
        r, img = geo.basin_image(p["river"], r, style=p["style"])
        olon, olat = r["outlet"]
        streams = []
        for f in r.get("streams", {}).get("features", []):
            g = f.get("geometry") or {}
            if g.get("type") == "LineString" and len(g["coordinates"]) >= 2:
                streams.append((float(f.get("properties", {}).get("flow") or 1), g["coordinates"]))
        main = []
        for f in r.get("river_lines", {}).get("features", []):
            g = f.get("geometry") or {}
            if g.get("type") == "MultiLineString":
                main += [c for c in g["coordinates"] if len(c) >= 2]
            elif g.get("type") == "LineString":
                main.append(g["coordinates"])
        return {
            "river": p["river"], "local_name": r.get("river", {}).get("display_name", ""),
            "area_km2": area, "bbox": r["bbox"], "outlet": [olon, olat], "elevation": r.get("elevation", {}),
            "resolution_m": r.get("resolution_m"), "truncated": r.get("truncated", False),
            "outlet_place": describe_location(ctx.apis, olat, olon),
            "n_streams": len(streams), "_img": img, "_streams": streams, "_main": main,
        }

    def slug(self, data: dict, p: dict) -> str:
        return f"basin-{slugify(p['river'])}"

    # -- story ---------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        th, u, U = ctx.theme, lay.u, ctx.units
        x, y, w, h = lay.body
        name, rio = rio_pt(data["river"])
        im = Image.open(io.BytesIO(data["_img"])).convert("RGBA")
        surf = pil_to_surface(im)
        iw, ih = im.size
        area = data["area_km2"]
        el = data["elevation"]
        a_unit = "mi²" if U.imperial else "km²"

        streams = sorted(data["_streams"], key=lambda s: s[0])
        flows = np.array([s[0] for s in streams]) if streams else np.array([1.0])
        lf0, lf1 = math.log(flows.min()), math.log(max(flows.max(), flows.min() * 1.01))

        def map_box(yb):
            top = yb + 30 * u
            return fit_rect(iw, ih, x, top, w, y + h - top)

        def draw_map(cv, rect, a):
            cv.image(surf, *rect, a, fit="contain", radius=20 * u)
            cv.rrect(*rect, 20 * u, stroke="ink", lw=2 * u, stroke_alpha=0.15, alpha=a)

        def draw_outlet(cv, proj, t, a):
            ox, oy = proj(*data["outlet"])
            ph = (t % 1.4) / 1.4
            cv.circle(ox, oy, (12 + 34 * ph) * u, stroke="#0b3d91", lw=4 * u, alpha=a * (1 - ph))
            cv.circle(ox, oy, 11 * u, fill="#ffffff", alpha=a)
            cv.circle(ox, oy, 7 * u, fill="#0b3d91", alpha=a)

        def hook(cv, lay, t, a):
            yb = headline(cv, lay, t, a, "Bacias hidrográficas", f"De onde vem a água do {rio}?", None,
                          size=(80 if lay.tall else 56) * u, max_lines=2)
            rect = map_box(yb)
            draw_map(cv, rect, a * prog(t, 0.3, 1.2))
            proj = MercatorFrame(data["bbox"], rect)
            oa = a * prog(t, 1.6, 0.4)
            if oa > 0:
                draw_outlet(cv, proj, t, oa)
                ox, oy = proj(*data["outlet"])
                lab = "foz"
                lx = ox + 22 * u if ox < rect[0] + rect[2] * 0.7 else ox - 22 * u
                cv.pill(lx, oy - 22 * u, lab, 24 * u, fg="#ffffff", bg="#0b3d91", alpha=oa,
                        anchor="l" if lx > ox else "r")

        def network(cv, lay, t, a):
            yb = headline(cv, lay, t, a, f"{num(data['n_streams'])} cursos d'água mapeados · uma só saída",
                          "Cada gota dentro da linha termina aqui", None,
                          size=(64 if lay.tall else 48) * u, max_lines=2)
            rect = map_box(yb)
            draw_map(cv, rect, a)
            proj = MercatorFrame(data["bbox"], rect)
            c = cv.ctx
            # draw the network into a group, then mask it with the map's own alpha so
            # nothing (e.g. the river beyond its outlet) spills outside the basin
            c.push_group()
            p = prog(t, 0.4, 4.2, ease_in_out)
            n = len(streams)
            for k, (flow, coords) in enumerate(streams):
                q = min(1.0, max(0.0, p * n - k) / 4)
                if q <= 0:
                    break
                f = (math.log(flow) - lf0) / ((lf1 - lf0) or 1)
                pts = [proj(lo, la) for lo, la in coords]
                cv.line(pts, "#1d5fd1", (1.6 + 4.0 * f) * u, a * q * (0.65 + 0.35 * f))
            ma = a * prog(t, 4.4, 0.8)
            if ma > 0:
                segs = [[proj(lo, la) for lo, la in seg] for seg in data["_main"]]
                for pts in segs:  # all halos first, so segment joins don't show as white dots
                    cv.line(pts, "#ffffff", 9 * u, ma * 0.7)
                for pts in segs:
                    cv.line(pts, "#0b3d91", 5 * u, ma)
            pat = c.pop_group()
            c.save()
            c.set_source(pat)
            c.translate(rect[0], rect[1])
            c.scale(rect[2] / iw, rect[3] / ih)
            c.mask_surface(surf, 0, 0)
            c.restore()
            draw_outlet(cv, proj, t, a)

        def numbers(cv, lay, t, a):
            cmp_ = compare_area(area, data["outlet_place"].get("country") == "Brasil")
            yb = headline(cv, lay, t, a, f"Bacia do {rio}", cmp_[0].upper() + cmp_[1:], None,
                          size=(72 if lay.tall else 54) * u, max_lines=2)
            top = yb + 40 * u
            hsize = (170 if lay.tall else 130) * u
            ha, hdy = enter(t, 0.2, a, 0.5, 30 * u)
            vy = top + hsize * 0.74 + hdy
            hero_value(cv, x, vy, num(area * (0.386102 if U.imperial else 1) * prog(t, 0.3, 1.4)), a_unit, hsize, ha,
                       color="accent")
            near = data["outlet_place"].get("name") or ""
            cv.text_block(x, vy + 34 * u, f"de terra escoam por um único ponto{f', perto de {near}' if near else ''}",
                          (34 if lay.tall else 28) * u, 650, w, "ink", ha, max_lines=2)
            ty = vy + (150 if lay.tall else 110) * u
            gap = 22 * u
            tw = (w - gap) / 2
            cta = 70 * u
            rows = 2 if lay.tall else 1
            th_ = min((y + h - cta - ty - 10 * u - gap * (rows - 1)) / rows, (260 if lay.tall else 220) * u)
            tiles = [("Ponto mais alto", num((el.get("max") or 0) * (3.28084 if U.imperial else 1) * prog(t, 0.5, 1.0)),
                      "ft" if U.imperial else "m", "dentro da bacia"),
                     ("Altitude média", num((el.get("mean") or 0) * (3.28084 if U.imperial else 1) * prog(t, 0.6, 1.0)),
                      "ft" if U.imperial else "m", "acima do nível do mar")]
            if lay.tall:
                res = data.get("resolution_m") or 0
                tiles += [("Cursos d'água", num(data["n_streams"] * prog(t, 0.7, 1.0)), "", "tirados do relevo"),
                          ("Detalhe do relevo", num(res * (3.28084 if U.imperial else 1)), "ft" if U.imperial else "m",
                           "por pixel de altitude")]
            for k, (lab, val, unit, sub) in enumerate(tiles):
                ta, tdy = enter(t, 0.5 + 0.12 * k, a, 0.5, 30 * u)
                r_, c_ = divmod(k, 2)
                stat_tile(cv, x + c_ * (tw + gap), ty + r_ * (th_ + gap) + tdy, tw, th_, lab, val, unit, sub, ta,
                          value_size=min(th_ * 0.38, 100 * u))
            ca, cdy = enter(t, 1.0, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        return Story([Scene(3.6, hook, "hook"), Scene(7.0, network, "network"), Scene(5.2, numbers, "numbers")],
                     Chrome(ctx.brand.mark, self.category, SOURCE), cover_time=7.5)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        U = ctx.units
        name, rio = rio_pt(data["river"])
        area = data["area_km2"]
        el = data["elevation"]
        a_txt = f"{num(area * 0.386102)} mi²" if U.imperial else f"{num(area)} km²"
        near = data["outlet_place"].get("name") or ""
        res = data.get("resolution_m")
        facts = [
            f"É {compare_area(area, data['outlet_place'].get('country') == 'Brasil')}",
            f"Ponto mais alto da bacia: {num((el.get('max') or 0) * (3.28084 if U.imperial else 1))} "
            f"{'ft' if U.imperial else 'm'}; altitude média de {num((el.get('mean') or 0) * (3.28084 if U.imperial else 1))} "
            f"{'ft' if U.imperial else 'm'}",
            f"{num(data['n_streams'])} cursos d'água mapeados a partir do relevo",
        ]
        if res:
            facts.append(f"Delimitada com dados de altitude de ~{num(res)} m de resolução, medida na foz"
                         + (f", perto de {near}" if near else ""))
        return Caption(
            title=f"De onde vem a água do {rio}?",
            hook=f"Toda gota de chuva que cai em {a_txt} de terra acaba no {rio}.",
            facts=facts,
            hashtags=["geografia", "rios", tag(name), "baciahidrografica", "mapas", "dados", "terra"],
            source=SOURCE_SHORT, emoji="🏞️")
