"""City forecast: current conditions hook, temperature curve, key stats, daily outlook."""
from __future__ import annotations

from ..render.anim import ease_in_out, prog
from ..render.charts import LineChart
from ..render.icons import is_night, weather_icon
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, hero_value, legend, stat_tile
from ..util import hour_label, num, slugify, strf, to_tz, tz_suffix
from .base import Caption, Ctx, Param, Template
from .common import (WEATHER_SOURCE, WEATHER_SOURCE_SHORT, city_dict, city_from, cond_pt, parse_t, resolve_city,
                     tag)

EMOJI = {"clear": "☀️", "partly_cloudy": "⛅", "cloudy": "☁️", "overcast": "☁️", "light_rain": "🌦️",
         "rain": "🌧️", "heavy_rain": "🌧️", "thunderstorm": "⛈️", "snow": "❄️", "freezing_rain": "🧊",
         "ice_pellets": "🧊"}


class CityForecast(Template):
    def __init__(self):
        super().__init__(
            id="city-forecast", name="Previsão da cidade", category="Previsão do tempo",
            description="Current conditions, temperature curve, wind/rain stats and daily outlook for one city.",
            params={"city": Param("São Paulo", "City name (curated list or any place), or 'lat,lon'")},
        )

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        city = resolve_city(ctx, p["city"])
        fc = ctx.apis.weather.forecast(city.lat, city.lon)
        return {"city": city_dict(city), "forecast": fc}

    def slug(self, data: dict, p: dict) -> str:
        return f"forecast-{slugify(data['city']['name'])}"

    # -- derived numbers -----------------------------------------------------------
    @staticmethod
    def summary(data: dict, U) -> dict:
        fc = data["forecast"]
        hourly = fc["hourly"]
        times = [parse_t(h["time"]) for h in hourly]
        step_h = (times[1] - times[0]).total_seconds() / 3600 if len(times) > 1 else 3
        temps = [h["temp"] for h in hourly]
        cur = fc["current"]
        gust = max(h["wind_gust"] or 0 for h in hourly)
        rain = sum((h["precip_rate"] or 0) * step_h for h in hourly)
        wet = sum(1 for h in hourly if (h["precip_rate"] or 0) >= 0.1)
        return dict(
            times=times, step_h=step_h, hours=int(round((times[-1] - times[0]).total_seconds() / 3600)),
            temps=[U.temp(v) for v in temps], feels=[U.temp(h["feels_like"]) for h in hourly],
            hi=U.temp(max(temps)), lo=U.temp(min(temps)), hi_i=temps.index(max(temps)),
            cur_t=U.temp(cur["temp"]), cur_f=U.temp(cur["feels_like"]), cond=cur["condition"],
            gust=U.wind(gust), beaufort=max(h["beaufort"] or 0 for h in hourly),
            rain=U.precip(rain), wet_hours=int(wet * step_h),
            hum=sum(h["humidity"] or 0 for h in hourly) / len(hourly),
            daily=fc["daily"],
        )

    # -- story ---------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        U = ctx.units
        city = city_from(data["city"])
        s = self.summary(data, U)
        th = ctx.theme
        u = lay.u
        tz = city.tz
        now_label = hour_label(s["times"][0], tz)
        now_night = is_night(s["times"][0], city.lon)

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            sub = " · ".join(v for v in (city.country, f"{now_label}" + (" hora local" if tz else "")) if v)
            yb = headline(cv, lay, t, a, f"Tempo · próximas {s['hours']} horas", city.name, sub,
                          size=(120 if lay.tall else 92) * u, max_lines=2)
            icon_s = (290 if lay.tall else 220) * u
            ch = (200 if lay.tall else 160) * u
            if lay.tall:
                cy = yb + 110 * u + icon_s / 2
            else:
                cy = (yb + (y + h - ch)) / 2
            ia, idy = enter(t, 0.25, a, 0.6, 30 * u)
            weather_icon(cv, s["cond"]["code"], x + icon_s * 0.5, cy + idy, icon_s, ia, t, night=now_night)
            v = s["cur_t"] * prog(t, 0.35, 1.1)
            ta, tdy = enter(t, 0.3, a, 0.5, 30 * u)
            tsize = (220 if lay.tall else 180) * u
            tx = x + icon_s + 40 * u
            tw = hero_value(cv, tx, cy + tsize * 0.36 + tdy, num(v), U.t, tsize, ta)
            # condition + feels-like: under the hero (tall) or beside it (square)
            ca, cdy = enter(t, 0.6, a)
            if lay.tall:
                lx, ly = x, cy + icon_s * 0.5 + 70 * u
            else:
                lx, ly = tx + tw + 60 * u, cy - 50 * u
            cv.text(lx, ly + cdy, cond_pt(s["cond"]), (56 if lay.tall else 40) * u, 760, "ink", ca,
                    anchor="lt", max_w=x + w - lx)
            diff = s["cur_f"] - s["cur_t"]
            feels = f"Sensação de {num(s['cur_f'])}{U.t}"
            fy = ly + (84 if lay.tall else 66) * u + cdy
            if abs(diff) >= (5 if U.imperial else 3):
                cv.pill(lx, fy, feels, (32 if lay.tall else 26) * u, fg="#ffffff", bg=th.hot if diff > 0 else th.cold, alpha=ca)
            else:
                cv.text(lx, fy + 8 * u, feels, (36 if lay.tall else 30) * u, 600, "ink2", ca, anchor="lt")
            # range card: where "now" sits between the coming low and high
            ra, rdy = enter(t, 0.85, a, 0.5, 30 * u)
            ry = y + h - ch + rdy
            cv.card(x, ry, w, ch, ra)
            pad = 34 * u
            cv.text(x + pad, ry + pad, f"Próximas {s['hours']} horas".upper(), 22 * u, 720, "ink2", ra, anchor="lt")
            by = ry + ch * 0.56
            bx0, bx1 = x + pad + 110 * u, x + w - pad - 110 * u
            cv.rrect(bx0, by - 8 * u, bx1 - bx0, 16 * u, 8 * u, fill="ink", alpha=0.08 * ra)
            lo_, hi_ = s["lo"], s["hi"]
            f = (s["cur_t"] - lo_) / ((hi_ - lo_) or 1)
            p = prog(t, 1.0, 0.9)
            cv.rrect(bx0, by - 8 * u, max(16 * u, (bx1 - bx0) * f * p), 16 * u, 8 * u, fill=th.series[0], alpha=ra)
            cv.circle(bx0 + (bx1 - bx0) * f * p, by, 15 * u, fill="ink", alpha=ra)
            cv.text(bx0 - 22 * u, by, f"{num(lo_)}°", 34 * u, 700, "ink2", ra, anchor="rm", tnum=True)
            cv.text(bx1 + 22 * u, by, f"{num(hi_)}°", 34 * u, 800, "ink", ra, anchor="lm", tnum=True)
            cv.text(bx0, by + 30 * u, "mínima", 21 * u, 600, "ink3", ra, anchor="lt")
            cv.text(bx1, by + 30 * u, "máxima", 21 * u, 600, "ink3", ra, anchor="rt")

        def chart(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Temperatura",
                          f"De {num(s['lo'])}° a {num(s['hi'])}° nas próximas {s['hours']} horas",
                          size=(66 if lay.tall else 50) * u, max_lines=2)
            la, _ = enter(t, 0.3, a)
            lh = legend(cv, x, yb + 34 * u, [("Temperatura", th.series[0]), ("Sensação térmica", th.series[1])],
                        26 * u, la, w)
            cy0 = yb + 34 * u + lh + 14 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, cy0, w, y + h - cy0, ca)
            pad = 28 * u
            n = len(s["times"])
            every = max(1, round(12 / s["step_h"])) if n > 6 else 1
            labels = [(i, strf(to_tz(s["times"][i], tz), "%a %Hh")) for i in range(0, n, every)]
            ch = LineChart(cv, (x + pad, cy0 + pad, w - 2 * pad, y + h - cy0 - 2 * pad),
                           [{"values": s["feels"], "color": th.series[1], "width": 4.5 * u},
                            {"values": s["temps"], "color": th.series[0], "area": True}],
                           labels, y_fmt=lambda v: f"{num(v)}°")
            ch.draw_frame(ca)
            ch.draw_series(a, prog(t, 0.5, 3.2, ease_in_out))
            pa = a * prog(t, 3.8, 0.4)
            if pa > 0:
                when = strf(to_tz(s["times"][s["hi_i"]], tz), "%a %H:%M")
                ch.callout(s["hi_i"], s["temps"][s["hi_i"]], f"Pico {num(s['hi'], 1)}° · {when}", pa)
            cv.text(x + w, cy0 - 12 * u, tz_suffix(tz), 21 * u, 600, "ink3", ca, anchor="rb")

        def stats(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Resumo", f"Próximas {s['hours']} horas em {city.name}",
                          size=(66 if lay.tall else 50) * u, max_lines=2)
            gy = yb + 44 * u
            gap = 22 * u
            tw = (w - gap) / 2
            th_ = min((y + h - gy - gap) / 2, 420 * u)
            tiles = [
                ("Máxima", num(s['hi'] * prog(t, 0.3, 0.9)), U.t, ""),
                ("Mínima", num(s['lo'] * prog(t, 0.4, 0.9)), U.t, ""),
                ("Rajada máxima", num(s["gust"] * prog(t, 0.5, 0.9)), U.w, f"Beaufort {s['beaufort']}"),
                ("Chuva", num(s["rain"] * prog(t, 0.6, 0.9), U.p_decimals), U.p,
                 f"{s['wet_hours']} horas com chuva" if s["wet_hours"] else "Tempo seco"),
            ]
            for k, (lab, val, unit, sub) in enumerate(tiles):
                r, c = divmod(k, 2)
                ta, tdy = enter(t, 0.15 + k * 0.1, a, 0.5, 40 * u)
                stat_tile(cv, x + c * (tw + gap), gy + r * (th_ + gap) + tdy, tw, th_, lab, val, unit, sub, ta)

        hourly = data["forecast"]["hourly"]
        if len(hourly) > 8:
            idx = [round(k * (len(hourly) - 1) / 7) for k in range(8)]
            hourly = [hourly[i] for i in idx]

        def hours(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, "Hora a hora", f"{city.name}, {tz_suffix(tz)}",
                          size=(66 if lay.tall else 50) * u, max_lines=1)
            cols = 2 if lay.tall else 4
            rows = (len(hourly) + cols - 1) // cols
            gap = 18 * u
            top = yb + 40 * u
            cta = 76 * u
            cw = (w - gap * (cols - 1)) / cols
            chh = min((y + h - top - cta - gap * (rows - 1)) / rows, 260 * u)
            for k, e in enumerate(hourly):
                r, c = divmod(k, cols)
                ea, edy = enter(t, 0.12 + k * 0.07, a, 0.45, 30 * u)
                cx, cy = x + c * (cw + gap), top + r * (chh + gap) + edy
                cv.card(cx, cy, cw, chh, ea, r=24 * u)
                pad = 24 * u
                when = strf(to_tz(parse_t(e["time"]), tz), "%a %H:%M")
                cv.text(cx + pad, cy + pad, when, 24 * u, 700, "ink2", ea, anchor="lt")
                isz = min(chh * 0.40, cw * 0.30, 92 * u)
                et = parse_t(e["time"])
                weather_icon(cv, e["condition"]["code"], cx + cw - pad - isz * 0.5, cy + chh * 0.56, isz, ea, t,
                             night=is_night(et, city.lon))
                hero_value(cv, cx + pad, cy + chh - pad - 34 * u, num(U.temp(e["temp"])), "°",
                           min(chh * 0.36, cw * 0.3, 78 * u), ea)
                rain = e["precip_rate"] or 0
                extra = f"{num(U.wind(e['wind_speed'] or 0))} {U.w}" + (f" · {num(U.precip(rain), U.p_decimals)} {U.p}/h" if rain >= 0.1 else "")
                cv.text(cx + pad, cy + chh - pad, extra, 22 * u, 600, "ink3", ea, anchor="lb", max_w=cw - 2 * pad)
            ca, cdy = enter(t, 0.9, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        return Story(
            [Scene(3.6, hook, "hook"), Scene(6.0, chart, "chart"), Scene(4.2, stats, "stats"), Scene(4.6, hours, "hours")],
            Chrome(ctx.brand.mark, self.category, WEATHER_SOURCE), cover_time=1.8)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        U = ctx.units
        city = city_from(data["city"])
        s = self.summary(data, U)
        run = data["forecast"]["run"]
        cond = s["cond"]
        facts = [
            f"Máxima {num(s['hi'])}{U.t} / mínima {num(s['lo'])}{U.t} nas próximas {s['hours']} horas",
            f"Rajada máxima: {num(s['gust'])} {U.w}",
            (f"Chuva prevista: {num(s['rain'], U.p_decimals)} {U.p}" if s["rain"] >= 0.1 else "Sem chuva relevante prevista"),
            f"Modelo: NOAA GFS, rodada {run['date']} {run['cycle']}Z",
        ]
        return Caption(
            title=f"Previsão do tempo em {city.name}: as próximas {s['hours']} horas",
            hook=f"{city.name} agora: {num(s['cur_t'])}{U.t} e {cond_pt(cond).lower()}, "
                 f"sensação de {num(s['cur_f'])}{U.t}.",
            facts=facts,
            hashtags=["previsaodotempo", tag(city.name), "clima", tag(city.country) if city.country else "tempo",
                      "meteorologia", "tempo", "dados"],
            source=WEATHER_SOURCE_SHORT, emoji=EMOJI.get(cond["code"], "🌍"))
