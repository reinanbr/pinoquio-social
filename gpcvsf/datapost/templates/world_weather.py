"""World weather map: a spinning globe time-lapse of one GFS field over the next
24 hours, a fly-to of the peak value, and how much of the planet it covers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..render.anim import ease_in_out, prog
from ..render.charts import colorbar
from ..render.globe import BRASIL_CENTRO, FieldTexture, Globe, brasil_outline, glide, view_lat
from ..render.palettes import palette_for
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, hero_value, stat_tile
from ..util import dms, num, strf, to_tz
from ..world import BRASIL_BBOX, brasil_mask_for, describe_location, land_mask_for, nome_br, place_phrase
from .base import Caption, Ctx, Param, Template
from .common import WEATHER_SOURCE, WEATHER_SOURCE_SHORT, parse_t, tag

# ext: which extreme to fly to ("max" / "min" / None), on land only or anywhere.
# cov: (operator, threshold in API units, "land"/"all", phrase with {v}).
# bins: inner edges (API units) of the "how the planet splits" bands.
VARS: dict[str, dict] = {
    "temp": dict(bins=[-20.0, 0.0, 15.0, 30.0], q="A temperatura da Terra, hora a hora", ext="max", ext_land=True, ext_label="Ponto mais quente",
                 cov=(">=", 30.0, "land", "das terras estão acima de {v}"), tags=["temperatura", "calor"], emoji="🌡️"),
    "feels": dict(bins=[-20.0, 0.0, 15.0, 32.0], q="Qual a sensação térmica na Terra agora?", ext="max", ext_land=True, ext_label="Maior sensação térmica",
                  cov=(">=", 32.0, "land", "das terras têm sensação acima de {v}"), tags=["sensacaotermica", "calor"], emoji="🥵"),
    "wind": dict(bins=[5.56, 13.9, 25.0], q="Onde está ventando forte agora?", ext="max", ext_land=False, ext_label="Vento mais forte",
                 cov=(">=", 13.9, "all", "da superfície da Terra têm vento acima de {v}"), tags=["vento", "tempestade"], emoji="💨"),
    "gust": dict(bins=[8.33, 20.0, 30.0], q="Onde estão as rajadas mais fortes do planeta?", ext="max", ext_land=False, ext_label="Rajada mais forte",
                 cov=(">=", 20.0, "all", "da superfície da Terra têm rajadas acima de {v}"), tags=["vento", "tempestade"], emoji="💨"),
    "jet": dict(bins=[20.0, 40.0, 60.0, 80.0], q="Siga a corrente de jato", ext="max", ext_land=False, ext_label="Núcleo mais rápido",
                cov=(">=", 50.0, "all", "do planeta estão sob ventos de jato acima de {v}"), tags=["correntedejato", "vento"],
                emoji="✈️"),
    "precip": dict(bins=[0.1, 1.0, 5.0], q="Onde está chovendo no mundo agora?", ext="max", ext_land=False, ext_label="Chuva mais forte",
                   cov=(">=", 0.1, "all", "da superfície da Terra recebem chuva ou neve"), tags=["chuva", "tempestade"],
                   emoji="🌧️"),
    "cloud": dict(bins=[10.0, 50.0, 90.0], q="Quão nublado está o planeta agora?", ext=None, ext_land=False, ext_label="",
                  cov=(">=", 50.0, "all", "do planeta têm mais da metade do céu coberto"), tags=["nuvens", "ceu"],
                  emoji="☁️"),
    "storm": dict(bins=[100.0, 1000.0, 2500.0], q="Onde podem estourar tempestades?", ext="max", ext_land=False, ext_label="Mais energia para tempestade",
                  cov=(">=", 1000.0, "all", "do planeta têm energia para tempestades fortes (CAPE acima de {v})"),
                  tags=["tempestade", "raios"], emoji="⛈️"),
    "snow": dict(bins=[1.0, 10.0, 50.0], q="Onde está a neve no planeta agora?", ext=None, ext_land=True, ext_label="",
                 cov=(">=", 1.0, "land", "das terras estão cobertas de neve"), tags=["neve", "inverno"], emoji="❄️"),
    "pwat": dict(bins=[10.0, 25.0, 50.0], q="Rios voadores: por onde corre o vapor d'água", ext="max", ext_land=False,
                 ext_label="Mais vapor d'água", cov=(">=", 50.0, "all", "do céu carregam mais de {v} de vapor d'água"),
                 tags=["riosvoadores", "umidade"], emoji="💧"),
    "pressure": dict(bins=[1000.0, 1013.0, 1025.0], q="Altas e baixas: o mapa de pressão do planeta", ext="min", ext_land=False, ext_label="Baixa mais profunda",
                     cov=("<=", 1000.0, "all", "do planeta estão sob baixa pressão (abaixo de {v})"),
                     tags=["pressaoatmosferica", "tempestade"], emoji="🌀"),
    "humidity": dict(bins=[30.0, 60.0, 80.0], q="Quão úmido está o ar no planeta?", ext=None, ext_land=False, ext_label="",
                     cov=(">=", 80.0, "all", "do planeta têm umidade relativa acima de {v}"), tags=["umidade"],
                     emoji="💧"),
    "dewpoint": dict(bins=[-10.0, 0.0, 10.0, 20.0], q="Onde o ar está mais abafado?", ext="max", ext_land=True, ext_label="Ar mais abafado",
                     cov=(">=", 20.0, "land", "das terras têm ponto de orvalho acima de {v}"), tags=["umidade", "calor"],
                     emoji="💦"),
}

# Modo Brasil: pergunta, limiar de cobertura (unidades da API) e faixas próprias para o território.
BR: dict[str, dict] = {
    "temp": dict(q="A temperatura no Brasil, hora a hora", cov=(">=", 30.0, "do território está acima de {v}"),
                 bins=[20.0, 25.0, 30.0, 35.0], ext_label="Ponto mais quente do Brasil"),
    "feels": dict(q="Qual a sensação térmica no Brasil agora?", cov=(">=", 32.0, "do território tem sensação acima de {v}"),
                  bins=[20.0, 26.0, 32.0, 38.0], ext_label="Maior sensação térmica do Brasil"),
    "precip": dict(q="Onde está chovendo no Brasil agora?", cov=(">=", 0.1, "do território está recebendo chuva"),
                   bins=[0.1, 1.0, 5.0], ext_label="Chuva mais forte no Brasil"),
    "storm": dict(q="Onde podem estourar tempestades no Brasil?",
                  cov=(">=", 1000.0, "do território tem energia para tempestades fortes (CAPE acima de {v})"),
                  bins=[100.0, 1000.0, 2500.0], ext_label="Mais energia para tempestade"),
    "cloud": dict(q="Quão nublado está o Brasil agora?", cov=(">=", 50.0, "do território tem mais da metade do céu coberto"),
                  bins=[10.0, 50.0, 90.0], ext_label=""),
    "pwat": dict(q="Rios voadores: o vapor d'água sobre o Brasil",
                 cov=(">=", 50.0, "do céu brasileiro carrega mais de {v} de vapor d'água"),
                 bins=[25.0, 40.0, 55.0], ext_label="Mais vapor d'água"),
    "humidity": dict(q="Quão úmido está o ar no Brasil?", cov=("<=", 40.0, "do território tem umidade relativa abaixo de {v}"),
                     bins=[30.0, 60.0, 80.0], ext_label=""),
    "dewpoint": dict(q="Onde o ar está mais abafado no Brasil?",
                     cov=(">=", 20.0, "do território tem ponto de orvalho acima de {v}"),
                     bins=[10.0, 15.0, 20.0, 23.0], ext_label="Ar mais abafado do Brasil"),
    "wind": dict(q="Onde está ventando mais no Brasil?", cov=(">=", 8.33, "do território tem vento acima de {v}"),
                 bins=[2.78, 5.56, 8.33], ext_label="Vento mais forte no Brasil"),
    "gust": dict(q="Onde estão as rajadas mais fortes do Brasil?", cov=(">=", 13.9, "do território tem rajadas acima de {v}"),
                 bins=[5.56, 13.9, 20.0], ext_label="Rajada mais forte no Brasil"),
}
BR_TZ = "America/Sao_Paulo"


class WorldWeather(Template):
    def __init__(self):
        super().__init__(
            id="world-weather", name="Globo do tempo", category="Mapa do tempo",
            description="Spinning-globe time-lapse of one global GFS field over the next 24 hours, its peak and its coverage.",
            params={
                "var": Param("wind", "Field to map", choices=list(VARS)),
                "hours": Param(24, "Time-lapse length in hours (3-hour steps)", type=int),
                "regiao": Param("mundo", "Whole planet or Brazil focus", choices=["mundo", "brasil"]),
            })

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        w = ctx.apis.weather
        meta = w.map_meta()
        if not meta.get("ready"):
            raise RuntimeError("o cache de mapas do tempo ainda não está pronto; tente de novo em alguns minutos")
        cur = w.current_hour(meta)
        hours = [h for h in meta["hours"] if h >= cur]
        hours = [h for h in hours if h - hours[0] <= max(3, p["hours"])] or meta["hours"][-1:]
        var = p["var"]
        if p["regiao"] == "brasil":
            if var not in BR:
                raise ValueError(f"modo Brasil não tem a variável {var!r}; use uma de: {', '.join(BR)}")
            return self._fetch_brasil(ctx, meta, hours, var)
        with ThreadPoolExecutor(4) as ex:
            grids = list(ex.map(lambda h: w.grid(var, h, step=4), hours))
        cfg = VARS[var]
        g0 = grids[0]
        land = land_mask_for(g0.lat, g0.lon)
        op, thr, within, _ = cfg["cov"]
        mask = (g0.values >= thr) if op == ">=" else (g0.values <= thr)
        base = land if within == "land" else None
        edges = [-np.inf] + list(cfg["bins"]) + [np.inf]
        dist = [(float(lo), float(hi), g0.area_fraction((g0.values >= lo) & (g0.values < hi), base))
                for lo, hi in zip(edges[:-1], edges[1:])]
        out = {"var": var, "hours": hours, "times": [g.time.isoformat() for g in grids], "run": meta["run"],
               "units": g0.units, "long_name": g0.long_name, "_grids": grids,
               "mean": g0.area_mean(), "coverage": g0.area_fraction(mask, base), "dist": dist,
               "dist_scope": within}
        if cfg["ext"]:
            best = None
            for k, g in enumerate(grids):
                la, lo, v = g.extreme(cfg["ext"], land if cfg["ext_land"] else None)
                if best is None or (v > best[3] if cfg["ext"] == "max" else v < best[3]):
                    best = (k, la, lo, v)
            k, la, lo, v = best
            out["peak"] = {**describe_location(ctx.apis, la, lo), "value": v, "index": k, "time": out["times"][k]}
        return out

    def _fetch_brasil(self, ctx: Ctx, meta: dict, hours: list[int], var: str) -> dict:
        """Globo com grade global de 1°; números (cobertura, média, pico) numa grade de 0,5° só do Brasil."""
        w = ctx.apis.weather
        bbox = ",".join(str(v) for v in BRASIL_BBOX)
        with ThreadPoolExecutor(4) as ex:
            grids = list(ex.map(lambda h: w.grid(var, h, step=2), hours))
            gbs = list(ex.map(lambda h: w.grid(var, h, step=2, bbox=bbox), hours))
        cfg, br = VARS[var], BR[var]
        g0 = gbs[0]
        mask = brasil_mask_for(g0.lat, g0.lon) & np.isfinite(g0.values)
        op, thr, _ = br["cov"]
        hit = (g0.values >= thr) if op == ">=" else (g0.values <= thr)
        edges = [-np.inf] + list(br["bins"]) + [np.inf]
        dist = [(float(lo), float(hi), g0.area_fraction((g0.values >= lo) & (g0.values < hi), mask))
                for lo, hi in zip(edges[:-1], edges[1:])]
        wts = g0.weights()
        mean = float(np.nansum(np.where(mask, g0.values, 0) * wts) / np.sum(np.where(mask, wts, 0)))
        out = {"var": var, "regiao": "brasil", "hours": hours, "times": [g.time.isoformat() for g in grids],
               "run": meta["run"], "units": g0.units, "long_name": g0.long_name, "_grids": grids,
               "mean": mean, "coverage": g0.area_fraction(hit, mask), "dist": dist, "dist_scope": "brasil"}
        if cfg["ext"] and br["ext_label"]:
            best = None
            for k, g in enumerate(gbs):
                m = brasil_mask_for(g.lat, g.lon) & np.isfinite(g.values)
                la, lo, v = g.extreme(cfg["ext"], m)
                if best is None or (v > best[3] if cfg["ext"] == "max" else v < best[3]):
                    best = (k, la, lo, v)
            k, la, lo, v = best
            out["peak"] = {**describe_location(ctx.apis, la, lo), "value": v, "index": k, "time": out["times"][k]}
        return out

    def slug(self, data: dict, p: dict) -> str:
        return ("brasil-" if data.get("regiao") == "brasil" else "world-") + data["var"]

    # -- story ---------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        U, th, u = ctx.units, ctx.theme, lay.u
        br = data.get("regiao") == "brasil"
        cfg = dict(VARS[data["var"]])
        if br:   # mesmas chaves, textos e limiares do modo Brasil
            b = BR[data["var"]]
            cfg.update(q=b["q"], ext_label=b["ext_label"], cov=(b["cov"][0], b["cov"][1], "brasil", b["cov"][2]))
        contorno = (brasil_outline(), "#ffffff", 0.9) if br else None

        def relogio(tm):
            """('qua 14:00', 'Brasília') no modo Brasil; ('qua 17:00', 'UTC') no global."""
            return (strf(to_tz(tm, BR_TZ), "%a %H:%M"), "Brasília") if br else (strf(tm, "%a %H:%M"), "UTC")

        pal = palette_for(data["var"], U.imperial)
        grids = data["_grids"]
        texs = [FieldTexture.from_values(g.lat, g.lon, g.values, pal) for g in grids]
        times = [parse_t(s) for s in data["times"]]
        nh = len(texs)
        peak = data.get("peak")
        x, y, w, h = lay.body

        def fv(v: float) -> str:
            unit = pal.disp_unit
            return pal.fmt(v) + ("" if unit.startswith("°") or unit == "%" else " ") + unit

        if lay.tall:
            R = min(w * 0.42, 360 * u)
            gx, gy = x + w / 2, y + h - R - 6 * u
            col_w = w
        else:
            R = min(h * 0.36, w * 0.30)
            gx, gy = x + w - R - 6 * u, y + h / 2 + 30 * u
            col_w = w - 2 * R - 44 * u
        globe = Globe(2 * R)

        D = [3.2, 7.2] + ([5.0] if peak else []) + [4.8]
        s1, s2 = D[0], D[0] + D[1]
        lat_tilt = 22.0 if data["var"] not in ("snow",) else 38.0
        if br:
            lat_tilt = view_lat(BRASIL_CENTRO[1])
        # start so the time-lapse ends roughly facing the peak
        target = (peak["lon"], view_lat(peak["lat"])) if peak else ((BRASIL_CENTRO[0], lat_tilt) if br else (0.0, lat_tilt))
        spin_hook, spin_lapse = (10.0, 110.0) if not br else (2.0, 10.0)
        start_lon = target[0] - spin_hook * D[0] - spin_lapse - (40 if not br else 4)

        def orient(T: float) -> tuple[float, float]:
            if T < s1:
                return (start_lon + spin_hook * T + 180) % 360 - 180, lat_tilt
            if T < s2:
                p = ease_in_out((T - s1) / D[1])
                return (start_lon + spin_hook * s1 + spin_lapse * p + 180) % 360 - 180, lat_tilt
            end = ((start_lon + spin_hook * s1 + spin_lapse + 180) % 360 - 180, lat_tilt)
            return glide(end, target, prog(T - s2, 0.1, 2.2, ease_in_out))

        def frame_at(T: float) -> tuple[int, int, float]:
            """Texture indices + mix for story time T (time-lapse runs during scene 2)."""
            if T < s1 or nh == 1:
                return 0, 0, 0.0
            if T < s2:
                f = min(1.0, max(0.0, (T - s1 - 0.4) / (D[1] - 1.0))) * (nh - 1)
                i = min(int(f), nh - 2)
                return i, i + 1, f - i
            k = peak["index"] if peak else nh - 1
            m = prog(T - s2, 0.0, 0.7)
            return nh - 1, k, m

        def draw_globe(cv, T, ga, show_peak=0.0):
            lon0, lat0 = orient(T)
            i, j, m = frame_at(T)
            globe.draw(cv, gx, gy, R, texs[i], lon0, lat0, ga, tex2=texs[j] if m > 0 else None, mix=m,
                       coast=pal.coast, outline=contorno)
            if peak and show_peak > 0:
                sx, sy, vis = globe.screen(peak["lat"], peak["lon"], lon0, lat0, gx, gy, R)
                if vis:
                    globe.marker(cv, sx, sy, th.accent, T, show_peak * ga)

        def bar(cv, t, a, yb):
            ca, cdy = enter(t, 0.6, a)
            if lay.tall:
                by = (yb + gy - R) / 2 - 6 * u
                bx, bw = x + 40 * u, w - 80 * u
            else:
                by, bx, bw = y + h - 70 * u, x, col_w
            colorbar(cv, bx, by + cdy, bw, 16 * u, pal, ca, ticks=pal.ticks,
                     fmt=lambda v: pal.fmt(v) + ("°" if pal.disp_unit.startswith("°") else ""), unit=pal.disp_unit)

        def hook(cv, lay, t, a):
            yb = headline(cv, lay, t, a, f"{pal.label} · agora", cfg["q"], None,
                          size=(84 if lay.tall else 50) * u, max_lines=3 if lay.tall else 4, width=col_w)
            draw_globe(cv, t, min(1.0, prog(t, 0.1, 0.8)))
            if not lay.tall:
                ca, _ = enter(t, 0.5, a)
                quando = (f"{strf(to_tz(times[0], BR_TZ), '%a %d %b, %H:%M')} (Brasília)" if br
                          else f"{strf(times[0], '%a %d %b, %H:%M')} UTC")
                cv.text_block(x, yb + 34 * u, f"{quando} · modelo NOAA GFS", 26 * u, 550,
                              col_w, "ink2", ca, max_lines=3)
            bar(cv, t, a, yb)

        def lapse(cv, lay, t, a):
            hours = int(round((times[-1] - times[0]).total_seconds() / 3600))
            yb = headline(cv, lay, t, a, pal.label, f"As próximas {hours} horas", None,
                          size=(84 if lay.tall else 56) * u, max_lines=2, width=col_w)
            # keep the globe solid into the peak scene (it continues there); fade it if stats come next
            draw_globe(cv, s1 + t, 1.0 if (peak or t < D[1] / 2) else a)
            # clock + timeline
            i, j, m = frame_at(s1 + t)
            k = j if m >= 0.5 else i
            ca, cdy = enter(t, 0.3, a)
            size = (44 if lay.tall else 38) * u
            ty = yb + (40 if lay.tall else 36) * u + cdy
            hora, fuso = relogio(times[k])
            cv.text(x, ty, hora, size, 800, "ink", ca, anchor="lt", tnum=True)
            cv.text(x + cv.measure(hora, size, 800, tnum=True) + 14 * u, ty + size * 0.72 * 0.9,
                    fuso, 24 * u, 650, "ink2", ca, anchor="lb")
            ly = ty + size * 0.72 + 30 * u
            lw = col_w if not lay.tall else w * 0.6
            cv.rrect(x, ly, lw, 8 * u, 4 * u, fill="ink", alpha=0.12 * ca)
            f = (i + m) / max(1, nh - 1)
            cv.rrect(x, ly, max(8 * u, lw * f), 8 * u, 4 * u, fill="accent", alpha=ca)
            cv.circle(x + lw * f, ly + 4 * u, 11 * u, fill="ink", alpha=ca)
            if not lay.tall:
                bar(cv, t, a, yb)

        def peak_scene(cv, lay, t, a):
            pt = parse_t(peak["time"])
            draw_globe(cv, s2 + t, 1.0 if t < D[2] / 2 else a, show_peak=prog(t, 1.9, 0.4))
            name = (nome_br(peak) if br else peak["name"]) or "Mar aberto"
            yb = headline(cv, lay, t, a, f"{cfg['ext_label']} · próximas 24 h", name, None,
                          size=(76 if lay.tall else (52 if len(name) < 16 else 44)) * u,
                          max_lines=2 if lay.tall else 3, width=col_w, start=0.1)
            va, vdy = enter(t, 0.4, a, 0.5, 30 * u)
            vsize = (150 if lay.tall else 110) * u
            v = peak["value"]
            disp = pal.disp(v) * prog(t, 0.45, 1.3)
            vy = yb + vsize * 0.95 + 20 * u + vdy
            unit = pal.disp_unit
            hero_value(cv, x, vy, num(disp, pal.decimals), unit, vsize, va, color="ink")
            ia, idy = enter(t, 0.8, a)
            hora, fuso = relogio(pt)
            line = f"{hora} {fuso} · {dms(peak['lat'], peak['lon'])}"
            if lay.tall:
                cv.text(x, vy + 50 * u + idy, line, 28 * u, 600, "ink2", ia, anchor="lt", max_w=col_w)
            else:
                cv.text_block(x, vy + 40 * u + idy, line, 26 * u, 600, col_w, "ink2", ia, max_lines=3)

        def stats(cv, lay, t, a):
            op, thr, within, phrase = cfg["cov"]
            yb = headline(cv, lay, t, a, "Em números", f"{pal.label} {'no Brasil' if br else 'no planeta'}",
                          size=(72 if lay.tall else 54) * u, max_lines=2)
            top = yb + 44 * u
            cta = 70 * u
            # hero coverage
            ha, hdy = enter(t, 0.2, a, 0.5, 30 * u)
            hsize = (190 if lay.tall else 150) * u
            hv = 100 * data["coverage"] * prog(t, 0.3, 1.2)
            vy = top + hsize * 0.74 + hdy
            vw = hero_value(cv, x, vy, num(hv, 1 if 0 < 100 * data["coverage"] < 10 else 0), "%", hsize, ha,
                            color="accent")
            text = phrase.format(v=fv(thr))
            if lay.tall:
                cv.text_block(x, vy + 34 * u, text, 38 * u, 650, w, "ink", ha, max_lines=2)
                ty = vy + 34 * u + cv.block_height(text, 38 * u, 650, w, max_lines=2) + 50 * u
            else:
                tx = x + vw + 40 * u
                bh_ = cv.block_height(text, 34 * u, 650, x + w - tx, max_lines=3)
                cv.text_block(tx, vy - hsize * 0.36 - bh_ / 2, text, 34 * u, 650, x + w - tx, "ink", ha, max_lines=3)
                ty = vy + 50 * u
            # tiles (+ distribution bar on tall layouts)
            gap = 22 * u
            tw = (w - gap) / 2
            dist_h = 300 * u if lay.tall else 0
            th_ = min(y + h - cta - ty - 10 * u - dist_h, (280 if lay.tall else 230) * u)
            if lay.tall:
                self._dist(cv, data, pal, fv, x, ty + th_ + 56 * u, w, t, a, u)
            mean = pal.disp(data["mean"])
            tiles = [("Média no Brasil" if br else "Média global",
                      num(mean * prog(t, 0.5, 1.0), pal.decimals if pal.decimals else 0),
                      pal.disp_unit, "ponderada pela área, agora")]
            if peak:
                tiles.append((cfg["ext_label"], num(pal.disp(peak["value"]) * prog(t, 0.6, 1.0), pal.decimals),
                              pal.disp_unit, peak["short"] or peak["name"]))
            else:
                hours = int(round((times[-1] - times[0]).total_seconds() / 3600))
                tiles.append(("Quadros do modelo", str(nh), "", f"a cada 3 h, em {hours} h"))
            for k, (lab, val, unit, sub) in enumerate(tiles):
                ta, tdy = enter(t, 0.5 + 0.12 * k, a, 0.5, 30 * u)
                stat_tile(cv, x + k * (tw + gap), ty + tdy, tw, th_, lab, val, unit, sub, ta,
                          value_size=min(th_ * 0.36, 96 * u))
            ca, cdy = enter(t, 1.1, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        scenes = [Scene(D[0], hook, "hook"), Scene(D[1], lapse, "timelapse")]
        if peak:
            scenes.append(Scene(D[2], peak_scene, "peak"))
        scenes.append(Scene(D[-1], stats, "stats"))
        return Story(scenes, Chrome(ctx.brand.mark, self.category, WEATHER_SOURCE), cover_time=2.0)

    @staticmethod
    def _dist(cv, data, pal, fv, x, y, w, t, a, u) -> None:
        """Stacked bar: share of the planet (or land) in each colour band, with a legend."""
        ea, edy = enter(t, 0.8, a)
        y += edy
        scope = {"land": "as terras se dividem", "brasil": "o Brasil se divide"}.get(data["dist_scope"],
                                                                                   "o planeta se divide")
        cv.text(x, y, f"Como {scope} agora".upper(), 22 * u, 720, "ink2", ea, anchor="lt")
        by, bh = y + 44 * u, 34 * u
        bins = data["dist"]
        p = prog(t, 0.9, 1.0, ease_in_out)
        cx = x
        cols = []
        inner = [b[1] for b in bins[:-1]]
        step = (inner[-1] - inner[0]) / max(1, len(inner) - 1) if len(inner) > 1 else 1.0
        for lo, hi, f in bins:
            mid = (hi - step / 2) if lo == -np.inf else (lo + step / 2) if hi == np.inf else (lo + hi) / 2
            r, g, b, al = (pal.rgba(np.array([mid]))[0] / 255.0)
            if al < 0.3:
                r, g, b = (0.55, 0.6, 0.7)
            cols.append((r, g, b))
            sw = w * f * p
            if sw > 2.5 * u:
                cv.rrect(cx, by, sw - 2 * u, bh, 6 * u, fill=(r, g, b), alpha=ea)
            cx += sw
        ly = by + bh + 30 * u
        colw = w / 2
        for k, ((lo, hi, f), col) in enumerate(zip(bins, cols)):
            r_, c_ = divmod(k, 2)
            lx, yy = x + c_ * colw, ly + r_ * 44 * u
            if lo == -np.inf:
                lab = f"abaixo de {fv(hi)}"
            elif hi == np.inf:
                lab = f"acima de {fv(lo)}"
            else:
                lab = f"{pal.fmt(lo)}–{fv(hi)}"
            cv.rrect(lx, yy + 4 * u, 22 * u, 22 * u, 5 * u, fill=col, alpha=ea)
            cv.text(lx + 34 * u, yy + 15 * u, lab, 24 * u, 600, "ink2", ea, anchor="lm", max_w=colw - 140 * u)
            cv.text(lx + colw - 24 * u, yy + 15 * u, f"{num(100 * f, 1 if 0 < 100 * f < 1 else 0)}%", 24 * u, 760,
                    "ink", ea, anchor="rm", tnum=True)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        U = ctx.units
        br = data.get("regiao") == "brasil"
        cfg = dict(VARS[data["var"]])
        if br:
            b = BR[data["var"]]
            cfg.update(q=b["q"], ext_label=b["ext_label"], cov=(b["cov"][0], b["cov"][1], "brasil", b["cov"][2]))
        pal = palette_for(data["var"], U.imperial)

        def fv(v: float) -> str:
            unit = pal.disp_unit
            return pal.fmt(v) + ("" if unit.startswith("°") or unit == "%" else " ") + unit

        op, thr, within, phrase = cfg["cov"]
        cov = 100 * data["coverage"]
        covs = f"{num(cov, 1 if 0 < cov < 10 else 0)}%"
        hook = f"{pal.label} agora: {covs} {phrase.format(v=fv(thr))}."
        facts = []
        peak = data.get("peak")
        if peak:
            pt = parse_t(peak["time"])
            if br:
                facts.append(f"{cfg['ext_label']} nas próximas 24 h: {fv(peak['value'])} em {nome_br(peak)} "
                             f"({strf(to_tz(pt, BR_TZ), '%a %H:%M')}, horário de Brasília)")
            else:
                facts.append(f"{cfg['ext_label']} nas próximas 24 h: {fv(peak['value'])} {place_phrase(peak)} "
                             f"({strf(pt, '%a %H:%M')} UTC)")
        facts.append(f"Média {'no Brasil' if br else 'global'} ponderada pela área: {fv(data['mean'])}")
        run = data["run"]
        facts.append(f"Modelo: NOAA GFS, rodada {run['date']} {run['cycle']}Z, {len(data['hours'])} quadros a cada 3 h")
        tags = ["clima", *cfg["tags"], "brasil" if br else "terra", "dados", "meteorologia"]
        if peak and peak.get("country"):
            tags.insert(3, tag(peak["country"]))
        return Caption(title=cfg["q"], hook=hook, facts=facts, hashtags=tags, source=WEATHER_SOURCE_SHORT,
                       emoji=cfg["emoji"])
