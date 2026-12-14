"""Hottest vs coldest place on Earth right now: a temperature globe that flies
to each extreme on the global GFS grid, then the gap between them."""
from __future__ import annotations

import numpy as np

from ..render.anim import ease_in_out, prog
from ..render.charts import colorbar
from ..render.globe import BRASIL_CENTRO, FieldTexture, Globe, brasil_outline, glide, view_lat
from ..render.palettes import palette_for
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, hero_value
from ..util import dms, num, strf, to_tz
from ..world import BRASIL_BBOX, brasil_mask_for, describe_location, land_mask_for, nome_br, place_phrase
from .base import Caption, Ctx, Param, Template
from .common import WEATHER_SOURCE, WEATHER_SOURCE_SHORT, parse_t, tag


def solar_clock(time_utc, lon: float) -> str:
    h = (time_utc.hour + time_utc.minute / 60 + lon / 15) % 24
    hh, mm = int(h), int(round((h % 1) * 60 / 15) * 15) % 60
    return f"{hh:02d}:{mm:02d}"


def pct(f: float) -> str:
    v = 100 * f
    return f"{num(v, 1 if 0 < v < 10 else 0)}%"


class HotVsCold(Template):
    def __init__(self):
        super().__init__(
            id="hot-vs-cold", name="Mais quente × mais frio", category="Extremos",
            description="The hottest and coldest spots on Earth at this hour, found on the global 0.5° GFS grid.",
            params={
                "var": Param("temp", "Field: air temperature or feels-like", choices=["temp", "feels"]),
                "where": Param("land", "Search land only, the whole planet, or Brazil only",
                               choices=["land", "anywhere", "brasil"]),
            })

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        w = ctx.apis.weather
        meta = w.map_meta()
        hour = w.current_hour(meta)
        g = w.grid(p["var"], hour, step=2)
        land = land_mask_for(g.lat, g.lon)
        search = land if p["where"] == "land" else None
        out = {"var": p["var"], "where": p["where"], "time": g.time.isoformat(), "hour": hour, "run": meta["run"],
               "points": int(np.isfinite(g.values).sum() if search is None else (np.isfinite(g.values) & land).sum()),
               "_grid": g}
        if p["where"] == "brasil":
            # o globo usa a grade global; a busca usa uma grade fina (0,25°) só do Brasil
            gb = w.grid(p["var"], hour, step=1, bbox=",".join(str(v) for v in BRASIL_BBOX))
            br = brasil_mask_for(gb.lat, gb.lon) & np.isfinite(gb.values)
            out["points"] = int(br.sum())
            for key, kind in (("hot", "max"), ("cold", "min")):
                la, lo, v = gb.extreme(kind, br)
                out[key] = {**describe_location(ctx.apis, la, lo), "value": v}
            wts = gb.weights()
            out["stats"] = {
                "mean": float(np.nansum(np.where(br, gb.values, 0) * wts) / np.sum(np.where(br, wts, 0))),
                "br_hot": gb.area_fraction(gb.values >= 30, br),
                "br_cool": gb.area_fraction(gb.values <= 20, br),
            }
            return out
        for key, kind in (("hot", "max"), ("cold", "min")):
            la, lo, v = g.extreme(kind, search)
            out[key] = {**describe_location(ctx.apis, la, lo), "value": v}
        out["stats"] = {
            "mean": g.area_mean(),
            "land_mean": float(np.nansum(np.where(land, g.values, 0) * g.weights()) /
                               np.sum(np.where(land & np.isfinite(g.values), g.weights(), 0))),
            "land_freeze": g.area_fraction(g.values <= 0, land),
            "land_hot": g.area_fraction(g.values >= 30, land),
        }
        return out

    def slug(self, data: dict, p: dict) -> str:
        return "hot-vs-cold" + ("" if p["var"] == "temp" else "-feels") + ("-brasil" if p["where"] == "brasil" else "")

    # -- story ---------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        U, th, u = ctx.units, ctx.theme, lay.u
        g = data["_grid"]
        pal = palette_for(data["var"], U.imperial)
        tex = FieldTexture.from_values(g.lat, g.lon, g.values, pal)
        hot, cold = data["hot"], data["cold"]
        when = parse_t(data["time"])
        gap = U.temp_delta(hot["value"] - cold["value"])
        feels = data["var"] == "feels"
        br = data["where"] == "brasil"
        contorno = (brasil_outline(), "#ffffff", 0.9) if br else None
        x, y, w, h = lay.body

        # one globe, fixed in place across the first three scenes
        if lay.tall:
            R = min(w * 0.42, 360 * u)
            gx, gy = x + w / 2, y + h - R - 6 * u
            col_w = w
        else:
            R = min(h * 0.36, w * 0.30)
            gx, gy = x + w - R - 6 * u, y + h / 2 + 30 * u
            col_w = w - 2 * R - 44 * u
        globe = Globe(2 * R)

        D = [3.4, 5.0, 5.0, 5.4]
        s1, s2 = D[0], D[0] + D[1]
        hot_c = (hot["lon"], view_lat(hot["lat"]))
        cold_c = (cold["lon"], view_lat(cold["lat"]))
        spin = 16.0 if not br else 4.0
        start = (hot_c[0] - spin * D[0] - 70, 18.0) if not br else \
            (BRASIL_CENTRO[0] - spin * D[0], view_lat(BRASIL_CENTRO[1]))
        hook_end = ((start[0] + spin * D[0] + 180) % 360 - 180, start[1])

        def orient(T: float) -> tuple[float, float]:
            if T < s1:
                return (start[0] + spin * T + 180) % 360 - 180, start[1]
            if T < s2:
                return glide(hook_end, hot_c, prog(T - s1, 0.15, 2.2, ease_in_out))
            return glide(hot_c, cold_c, prog(T - s2, 0.15, 2.4, ease_in_out))

        def draw_globe(cv, T, ga, show=()):
            lon0, lat0 = orient(T)
            globe.draw(cv, gx, gy, R, tex, lon0, lat0, ga, coast=pal.coast, outline=contorno)
            for key, col, ma in show:
                p = data[key]
                sx, sy, vis = globe.screen(p["lat"], p["lon"], lon0, lat0, gx, gy, R)
                if vis and ma > 0:
                    globe.marker(cv, sx, sy, col, T, ma * ga)

        what = "sensação térmica" if feels else "temperatura"

        def hook(cv, lay, t, a):
            onde = "no Brasil" if br else "na Terra"
            title = (f"Onde a sensação é mais quente e mais fria {onde}" if feels
                     else f"Os lugares mais quentes e mais frios {'do Brasil' if br else 'da Terra'}")
            quando = (f"{strf(to_tz(when, 'America/Sao_Paulo'), '%a %d %b, %H:%M')} (Brasília)" if br
                      else f"{strf(when, '%a %d %b, %H:%M')} UTC")
            yb = headline(cv, lay, t, a, f"Agora · {quando}", title, None,
                          size=(84 if lay.tall else 50) * u, max_lines=3 if lay.tall else 4, width=col_w)
            draw_globe(cv, t, min(1.0, prog(t, 0.1, 0.8)))
            ca, cdy = enter(t, 0.7, a)
            if lay.tall:
                by = (yb + gy - R) / 2 - 10 * u
                bx, bw = x + 40 * u, w - 80 * u
            else:
                by, bx, bw = y + h - 70 * u, x, col_w
            if not lay.tall:
                onde_txt = {"land": "em terra ", "brasil": "do território brasileiro "}.get(data["where"], "")
                cv.text_block(x, yb + 34 * u, f"{num(data['points'])} pontos {onde_txt}"
                              "de um modelo global do tempo, vasculhados", 28 * u, 550, col_w, "ink2", ca, max_lines=3)
            colorbar(cv, bx, by + cdy, bw, 16 * u, pal, ca, ticks=pal.ticks,
                     fmt=lambda v: pal.fmt(v) + "°", unit=pal.disp_unit)

        def extreme_scene(key: str, label: str, color, prev: tuple):
            p = data[key]

            def draw(cv, lay, t, a):
                T0 = s1 if key == "hot" else s2
                ga = 1.0 if (key == "hot" or t < D[2] / 2) else a
                show = [(key, color, prog(t, 1.9, 0.4))] + ([prev] if prev else [])
                draw_globe(cv, T0 + t, ga, show)
                yb = headline(cv, lay, t, a, label, (nome_br(p) if br else p["name"]) or "Um lugar remoto", None,
                              size=(76 if lay.tall else 52) * u, max_lines=2 if lay.tall else 3, width=col_w,
                              start=0.1)
                va, vdy = enter(t, 0.4, a, 0.5, 30 * u)
                vsize = (170 if lay.tall else 124) * u
                if lay.tall:  # a two-line place name must not push the coordinates into the globe
                    vsize = max(110 * u, min(vsize, (gy - R - 116 * u - yb) / 0.95))
                v = U.temp(p["value"]) * prog(t, 0.45, 1.3)
                vy = yb + vsize * 0.95 + 20 * u + vdy
                hero_value(cv, x, vy, num(v), U.t, vsize, va, color=color)
                ia, idy = enter(t, 0.8, a)
                line = f"{dms(p['lat'], p['lon'])} · {solar_clock(when, p['lon'])} hora solar local"
                if lay.tall:
                    cv.text(x, vy + 50 * u + idy, line, 28 * u, 600, "ink2", ia, anchor="lt", max_w=col_w)
                else:
                    cv.text_block(x, vy + 40 * u + idy, line, 26 * u, 600, col_w, "ink2", ia, max_lines=3)
            return draw

        def gap_scene(cv, lay, t, a):
            yb = headline(cv, lay, t, a, "A diferença", f"{num(gap)}° de diferença no mesmo {'país' if br else 'planeta'}",
                          size=(80 if lay.tall else 58) * u, max_lines=2)
            top = yb + 50 * u
            cta_h = 70 * u
            if lay.tall:
                bx, bw, bh = x, w, (y + h - cta_h - top) * 0.62
                fx, fy, fw = x, top + bh + 30 * u, w
            else:
                bx, bw, bh = x, w * 0.52, y + h - cta_h - top
                fx, fy, fw = x + w * 0.58, top + 10 * u, w * 0.42
            hv, cvv = U.temp(hot["value"]), U.temp(cold["value"])
            zero = U.temp(0)
            lo, hi = min(cvv, zero), max(hv, zero)
            pad = (hi - lo) * 0.08
            lo, hi = lo - pad, hi + pad
            label_h = 80 * u
            py0, py1 = top + 30 * u, top + bh - label_h

            def Y(v):
                return py1 - (v - lo) / (hi - lo) * (py1 - py0)

            bar_w = min(bw * 0.24, 150 * u)
            p = prog(t, 0.3, 1.2, ease_in_out)
            for k, (v, col, place) in enumerate(((hv, th.hot, hot), (cvv, th.cold, cold))):
                cx = bx + bw * (0.22 + 0.44 * k)
                ea, _ = enter(t, 0.2 + 0.1 * k, a)
                cv.rrect(cx - bar_w / 2, py0, bar_w, py1 - py0, 14 * u, fill="ink", alpha=0.05 * ea)
                yv = Y(zero + (v - zero) * p)
                y_a, y_b = sorted((Y(zero), yv))
                cv.rrect(cx - bar_w / 2, y_a, bar_w, max(2.0, y_b - y_a), 10 * u, fill=col, alpha=ea)
                cv.text(cx + bar_w / 2 + 16 * u, yv, f"{num(v * 1.0)}{U.t}", 40 * u, 820, "ink",
                        ea * min(1.0, p * 2), anchor="lm", tnum=True)
                cv.text(cx, py1 + 30 * u, place["short"] or place["name"], 26 * u, 700, "ink2", ea,
                        anchor="mt", max_w=bw * 0.46)
            cv.line([(bx, Y(zero)), (bx + bw, Y(zero))], "axis", 2 * u, a)
            cv.text(bx, Y(zero) - 10 * u, f"0{U.t}" if not U.imperial else "32°F", 22 * u, 650, "ink3", a, anchor="lb")
            st = data["stats"]
            facts = [
                (pct(st["land_freeze"]), "das terras do mundo estão abaixo de zero"),
                (pct(st["land_hot"]), f"das terras estão acima de {'86°F' if U.imperial else '30°C'}"),
            ] if not br else [
                (pct(st["br_hot"]), f"do território brasileiro está acima de {'86°F' if U.imperial else '30°C'}"),
                (pct(st["br_cool"]), f"do território está abaixo de {'68°F' if U.imperial else '20°C'}"),
            ]
            rh = (128 if lay.tall else 150) * u
            for k, (big, small) in enumerate(facts):
                ra, rdy = enter(t, 0.9 + k * 0.15, a, 0.5, 30 * u)
                ry = fy + k * (rh + 16 * u) + rdy
                cv.card(fx, ry, fw, rh, ra)
                cv.text(fx + 30 * u, ry + (rh / 2 if lay.tall else rh * 0.36), big, (52 if lay.tall else 46) * u,
                        820, "ink", ra, anchor="lm", tnum=True)
                if lay.tall:
                    bwid = cv.measure(big, 52 * u, 820)
                    tw_ = fw - bwid - 84 * u
                    bh_ = cv.block_height(small, 27 * u, 600, tw_, max_lines=2)
                    cv.text_block(fx + 30 * u + bwid + 24 * u, ry + (rh - bh_) / 2, small, 27 * u, 600,
                                  tw_, "ink2", ra, max_lines=2)
                else:
                    cv.text_block(fx + 30 * u, ry + rh * 0.62, small, 22 * u, 600, fw - 60 * u, "ink2", ra,
                                  max_lines=2)
            ca, cdy = enter(t, 1.3, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        scenes = [
            Scene(D[0], hook, "hook"),
            Scene(D[1], extreme_scene("hot", f"{'Maior sensação' if feels else 'Lugar mais quente'}"
                                             f"{' do Brasil' if br else ''} agora", th.hot, None), "hot"),
            Scene(D[2], extreme_scene("cold", f"{'Menor sensação' if feels else 'Lugar mais frio'}"
                                              f"{' do Brasil' if br else ''} agora", th.cold,
                                      ("hot", th.hot, 0.55)), "cold"),
            Scene(D[3], gap_scene, "gap"),
        ]
        return Story(scenes, Chrome(ctx.brand.mark, self.category, WEATHER_SOURCE), cover_time=2.2)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        U = ctx.units
        hot, cold, st = data["hot"], data["cold"], data["stats"]
        gap = U.temp_delta(hot["value"] - cold["value"])
        run = data["run"]
        feels = data["var"] == "feels"
        o_que = "a sensação térmica" if feels else "a temperatura"
        if data["where"] == "brasil":
            hook = (f"Agora, {o_que} mais alta do Brasil está em {nome_br(hot)}: {num(U.temp(hot['value']))}{U.t}. "
                    f"A mais baixa está em {nome_br(cold)}: {num(U.temp(cold['value']))}{U.t}.")
            facts = [
                f"Uma diferença de {num(gap)}° dentro do mesmo país, no mesmo instante",
                f"{pct(st['br_hot'])} do território está acima de {'86°F' if U.imperial else '30°C'}",
                f"{pct(st['br_cool'])} do território está abaixo de {'68°F' if U.imperial else '20°C'}",
                f"{'Sensação térmica' if feels else 'Temperatura'} média no Brasil: {num(U.temp(st['mean']), 1)}{U.t}",
                f"Modelo: NOAA GFS, rodada {run['date']} {run['cycle']}Z, grade de 0,25° "
                f"({num(data['points'])} pontos no território)",
            ]
            return Caption(
                title=f"O lugar mais quente e o mais frio do Brasil agora: {num(gap)}° de diferença",
                hook=hook, facts=facts,
                hashtags=["brasil", "clima", "tempo", "calor", tag(hot["short"] or "brasil"), tag(cold["short"] or "frio"),
                          "meteorologia"],
                source=WEATHER_SOURCE_SHORT, emoji="🌡️")
        hook = (f"Agora, {o_que} mais alta da Terra está {place_phrase(hot, 'em')}: {num(U.temp(hot['value']))}{U.t}. "
                f"A mais baixa está {place_phrase(cold, 'em')}: {num(U.temp(cold['value']))}{U.t}.")
        facts = [
            f"Uma diferença de {num(gap)}° no mesmo planeta, no mesmo instante",
            f"{pct(st['land_freeze'])} das terras do mundo estão abaixo de zero",
            f"{pct(st['land_hot'])} das terras estão acima de {'86°F' if U.imperial else '30°C'}",
            f"{'Sensação térmica' if feels else 'Temperatura'} média global: {num(U.temp(st['mean']), 1)}{U.t}",
            f"Modelo: NOAA GFS, rodada {run['date']} {run['cycle']}Z, grade global de 0,5° ({num(data['points'])} pontos vasculhados)",
        ]
        return Caption(
            title=f"O lugar mais quente e o mais frio da Terra agora: {num(gap)}° de diferença",
            hook=hook, facts=facts,
            hashtags=["clima", "tempo", "extremos", "dados", tag(hot["short"] or "terra"),
                      tag(cold["short"] or "antartida"), "meteorologia"],
            source=WEATHER_SOURCE_SHORT, emoji="🌡️")
