"""Compare cities at the same moment: ranked bars, a line race over the
forecast window, and the headline gap."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..places import PRESETS, preset
from ..render.anim import ease_in_out, prog
from ..render.charts import LineChart, end_labels, hbar_chart
from ..render.palettes import temperature
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, hero_value, legend
from ..util import num, strf, to_tz
from .base import Caption, Ctx, Param, Template
from .common import WEATHER_SOURCE, WEATHER_SOURCE_SHORT, city_dict, city_from, parse_t, resolve_city, tag

METRICS = {
    "temp": dict(label="Temperatura", key="temp", kind="temp", q="Qual cidade está mais quente agora?",
                 sup="mais quente", inf="mais fria"),
    "feels": dict(label="Sensação térmica", key="feels_like", kind="temp",
                  q="Onde a sensação é de mais calor agora?", sup="com maior sensação de calor",
                  inf="com maior sensação de frio"),
    "humidity": dict(label="Umidade relativa", key="humidity", kind="pct", q="Qual cidade está mais úmida?",
                     sup="mais úmida", inf="mais seca"),
    "wind": dict(label="Velocidade do vento", key="wind_speed", kind="wind", q="Qual cidade tem mais vento?",
                 sup="com mais vento", inf="mais calma"),
    "gust": dict(label="Rajadas de vento", key="wind_gust", kind="wind", q="Onde estão as rajadas mais fortes?",
                 sup="com rajadas mais fortes", inf="mais calma"),
    "cloud": dict(label="Nuvens", key="cloud_cover", kind="pct", q="Qual cidade tem o céu mais limpo?",
                  sup="mais nublada", inf="com céu mais limpo"),
    "rain": dict(label="Chuva nas próximas 24 h", key="precip_rate", kind="rain", q="Onde vai chover mais?",
                 sup="mais chuvosa", inf="mais seca"),
}
PRESET_NAMES = {"world": "Cidades do mundo", "brazil": "Capitais brasileiras", "brasil2": "Capitais do Brasil",
                "norte": "Região Norte", "nordeste": "Região Nordeste", "centro_oeste": "Centro-Oeste",
                "sudeste": "Região Sudeste", "sul": "Região Sul", "regioes": "Uma cidade por região",
                "norte_a_sul": "Brasil de norte a sul", "brasil_mundo": "Brasil e o mundo",
                "europe": "Capitais europeias", "usa": "Cidades dos EUA", "asia": "Megacidades da Ásia",
                "latam": "América Latina", "africa": "Cidades africanas", "extremes": "Lugares extremos",
                "capitals": "Capitais do mundo"}


class CityCompare(Template):
    def __init__(self):
        super().__init__(
            id="city-compare", name="Comparação de cidades", category="Comparação",
            description="Rank 3-8 cities on one weather metric right now, then race them over the forecast window.",
            params={
                "preset": Param("world", "City set", choices=list(PRESETS)),
                "cities": Param(None, "Custom list separated by ';' (overrides preset), e.g. 'Oslo;Dubai;Lima'"),
                "metric": Param("temp", "Metric", choices=list(METRICS)),
            })

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        if p["cities"]:
            cities = [resolve_city(ctx, n) for n in p["cities"].split(";") if n.strip()]
        else:
            cities = preset(p["preset"])
        if not 2 <= len(cities) <= 8:
            raise ValueError("city-compare precisa de 2 a 8 cidades")
        with ThreadPoolExecutor(4) as ex:
            fcs = list(ex.map(lambda c: ctx.apis.weather.forecast(c.lat, c.lon), cities))
        return {"cities": [city_dict(c) for c in cities], "forecasts": fcs, "metric": p["metric"],
                "set": "Seleção de cidades" if p["cities"] else PRESET_NAMES.get(p["preset"], p["preset"])}

    def slug(self, data: dict, p: dict) -> str:
        base = "custom" if p["cities"] else p["preset"]
        return f"compare-{base}-{p['metric']}"

    # -- numbers -----------------------------------------------------------------------
    def series(self, data: dict, U):
        m = METRICS[data["metric"]]
        conv = {"temp": U.temp, "wind": U.wind, "pct": lambda v: v, "rain": U.precip}[m["kind"]]
        out = []
        for c, fc in zip(data["cities"], data["forecasts"]):
            hs = fc["hourly"]
            times = [parse_t(h["time"]) for h in hs]
            step = (times[1] - times[0]).total_seconds() / 3600 if len(times) > 1 else 3
            raw = [h[m["key"]] if h[m["key"]] is not None else 0.0 for h in hs]
            if m["kind"] == "rain":
                acc, vals = 0.0, []
                for v in raw:
                    acc += v * step
                    vals.append(conv(acc))
                now = vals[-1]
            else:
                vals = [conv(v) for v in raw]
                cur = fc["current"][m["key"]]
                now = conv(cur if cur is not None else raw[0])
            out.append(dict(city=city_from(c), vals=vals, now=now, times=times, peak=max(vals), low=min(vals)))
        return out

    def fmt(self, data, U):
        k = METRICS[data["metric"]]["kind"]
        if k == "temp":
            return lambda v: f"{num(v)}{U.t}", U.t
        if k == "wind":
            return lambda v: f"{num(v)} {U.w}", U.w
        if k == "rain":
            return lambda v: f"{num(v, U.p_decimals)} {U.p}", U.p
        return lambda v: f"{num(v)}%", "%"

    # -- story ---------------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        U, th, u = ctx.units, ctx.theme, lay.u
        m = METRICS[data["metric"]]
        S = self.series(data, U)
        f, unit = self.fmt(data, U)
        ranked = sorted(S, key=lambda s: s["now"], reverse=True)
        top, bot = ranked[0], ranked[-1]
        t0 = S[0]["times"][0]
        temp_pal = temperature(imperial=U.imperial)

        def bar_color(s):
            if m["kind"] == "temp":
                c = temp_pal.rgba([s["now"] if not U.imperial else (s["now"] - 32) * 5 / 9])[0]
                return tuple(v / 255 for v in c[:3])
            return th.series[1] if s is top else th.series[0]

        # line race: extremes + middle, max 4 lines (direct labels stay readable)
        if len(ranked) <= 4:
            chosen = ranked
        else:
            mid = len(ranked) // 2
            chosen = [ranked[0], ranked[mid - 1], ranked[mid], ranked[-1]]
        chosen = sorted(chosen, key=lambda s: S.index(s))   # colour follows the city, in input order
        colors = {id(s): th.series[i] for i, s in enumerate(chosen)}

        def hook(cv, lay, t, a):
            x, y, w, h = lay.body
            sub = f"{data['set']} · {strf(t0, '%a %d %b, %H:%M')} UTC"
            yb = headline(cv, lay, t, a, f"Mesmo instante · {len(S)} cidades", m["q"], sub,
                          size=(96 if lay.tall else 70) * u, max_lines=3)
            # city chips
            cx, cy = x, yb + (80 if lay.tall else 44) * u
            size = (40 if lay.tall else 30) * u
            ph = size * 1.55
            for k, s in enumerate(S):
                label = s["city"].name
                wch = cv.measure(label, size, 700) + size * 1.2
                if cx + wch > x + w:
                    cx, cy = x, cy + ph + 16 * u
                ca, cdy = enter(t, 0.45 + k * 0.08, a, 0.4, 20 * u)
                cv.rrect(cx, cy + cdy, wch, ph, ph / 2, fill="surface", alpha=ca, stroke="ink", lw=2 * u,
                         stroke_alpha=0.22)
                cv.text(cx + wch / 2, cy + cdy + ph / 2, label, size, 700, "ink", ca, anchor="mm")
                cx += wch + 14 * u
            qa, _ = enter(t, 1.1, a, 0.6)
            qy = (cy + ph + y + h) / 2
            cv.text(x + w / 2, qy, "?", (420 if lay.tall else 220) * u, 900, "accent", qa * 0.22, anchor="mm")

        def bars(cv, lay, t, a):
            x, y, w, h = lay.body
            yb = headline(cv, lay, t, a, f"Ranking · {m['label']}",
                          f"{top['city'].name} lidera com {f(top['now'])}", size=(64 if lay.tall else 50) * u,
                          max_lines=2)
            items = [dict(label=s["city"].name, sub=s["city"].country, value=s["now"], text=f(s["now"]),
                          color=bar_color(s)) for s in ranked]
            top_y = yb + 44 * u
            hbar_chart(cv, (x, top_y, w, y + h - top_y), items, t, a, start=0.3, stagger=0.09)

        def race(cv, lay, t, a):
            x, y, w, h = lay.body
            hours = int(round((S[0]["times"][-1] - t0).total_seconds() / 3600))
            title = f"As próximas {hours} horas" if m["kind"] != "rain" else f"Chuva acumulada em {hours} horas"
            yb = headline(cv, lay, t, a, m["label"], title, size=(64 if lay.tall else 50) * u, max_lines=2)
            la, _ = enter(t, 0.25, a)
            lh = legend(cv, x, yb + 32 * u, [(s["city"].name, colors[id(s)]) for s in chosen], 26 * u, la, w)
            cy0 = yb + 32 * u + lh + 12 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, cy0, w, y + h - cy0, ca)
            pad = 26 * u
            # rótulos diretos no fim das linhas: reserva a largura do mais largo (antes era fixa em 200 px e
            # "Foz do Iguaçu 24°C" passava da borda do cartão, por baixo dos botões do app)
            larg = max(cv.measure(f"{s_['city'].name} {f(float(v))}", 24 * u, 700, tnum=True)
                       for s_ in chosen for v in (np.nanmin(s_["vals"]), np.nanmax(s_["vals"])))
            label_w = min(max(larg + 22 * u + 6 * u, (200 if lay.tall else 220) * u), w * 0.45)
            n = len(S[0]["times"])
            step_h = (S[0]["times"][1] - t0).total_seconds() / 3600 if n > 1 else 3
            every = max(1, round(12 / step_h))
            labels = [(i, strf(S[0]["times"][i], "%a %Hh")) for i in range(0, n, every)]
            box = (x + pad, cy0 + pad, w - 2 * pad - label_w, y + h - cy0 - 2 * pad)
            ch = LineChart(cv, box, [{"values": s["vals"], "color": colors[id(s)]} for s in chosen], labels,
                           y_fmt=lambda v: num(v, 0 if m["kind"] != "rain" else U.p_decimals),
                           min_step=1.0 if m["kind"] != "rain" else 0.0)
            ch.draw_frame(ca)
            p = prog(t, 0.5, 3.8, ease_in_out)
            heads = ch.draw_series(a, p)
            idx = p * (n - 1)
            labs = [f"{s['city'].name} {f(float(np.interp(idx, range(n), s['vals'])))}" for s in chosen]
            end_labels(cv, heads, labs, box[0] + box[2] + 22 * u, a, 24 * u, 34 * u, box[1], box[1] + box[3])
            cv.text(x + w, cy0 - 12 * u, "UTC", 21 * u, 600, "ink3", ca, anchor="rb")

        def outro(cv, lay, t, a):
            x, y, w, h = lay.body
            gap = top["now"] - bot["now"]
            kind = m["kind"]
            title = (f"{num(gap)}° de diferença no mesmo planeta" if kind == "temp"
                     else f"{top['city'].name} × {bot['city'].name}")
            yb = headline(cv, lay, t, a, "Resumo", title, size=(78 if lay.tall else 58) * u, max_lines=2)
            rows = [
                (top["city"].name, m["sup"].capitalize() + " agora", f(top["now"]), bar_color(top)),
                (bot["city"].name, m["inf"].capitalize() + " agora", f(bot["now"]), bar_color(bot)),
            ]
            pk = max(S, key=lambda s: s["peak"])
            if m["kind"] != "rain":
                rows.append((pk["city"].name, "Maior valor nas próximas horas", f(pk["peak"]), th.series[2]))
            cy = yb + 50 * u
            rh = (150 if lay.tall else 118) * u
            for k, (name, lab, val, col) in enumerate(rows):
                ra, rdy = enter(t, 0.3 + k * 0.15, a, 0.5, 30 * u)
                ry = cy + k * (rh + 18 * u) + rdy
                cv.card(x, ry, w, rh, ra)
                cv.rrect(x, ry, 12 * u, rh, 6 * u, fill=col, alpha=ra)
                cv.text(x + 40 * u, ry + rh * 0.36, name, (40 if lay.tall else 34) * u, 780, "ink", ra, anchor="lm")
                cv.text(x + 40 * u, ry + rh * 0.70, lab, 24 * u, 600, "ink2", ra, anchor="lm")
                cv.text(x + w - 34 * u, ry + rh / 2, val, (52 if lay.tall else 44) * u, 820, "ink", ra, anchor="rm", tnum=True)
            ca, cdy = enter(t, 0.9, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        return Story([Scene(3.0, hook, "hook"), Scene(5.6, bars, "bars"), Scene(6.4, race, "race"),
                      Scene(4.4, outro, "outro")],
                     Chrome(ctx.brand.mark, self.category, WEATHER_SOURCE), cover_time=1.9)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        U = ctx.units
        m = METRICS[data["metric"]]
        S = self.series(data, U)
        f, _ = self.fmt(data, U)
        ranked = sorted(S, key=lambda s: s["now"], reverse=True)
        top, bot = ranked[0], ranked[-1]
        hook = (f"{m['label']} agora: {top['city'].name} é a cidade {m['sup']} entre {len(S)}, com {f(top['now'])}; "
                f"{bot['city'].name} é a {m['inf']}, com {f(bot['now'])}.")
        facts = [" · ".join(f"{i + 1}. {s['city'].name} {f(s['now'])}" for i, s in enumerate(ranked[:3]))]
        if m["kind"] == "temp":
            facts.append(f"Diferença entre o primeiro e o último: {num(top['now'] - bot['now'])}°")
        pk = max(S, key=lambda s: s["peak"])
        facts.append(f"Maior valor na janela da previsão: {pk['city'].name}, {f(pk['peak'])}")
        return Caption(
            title=f"{m['q']} {len(S)} cidades comparadas",
            hook=hook, facts=facts,
            hashtags=["clima", "dados", "tempo", tag(top["city"].name), tag(bot["city"].name), "infografico"],
            source=WEATHER_SOURCE_SHORT, emoji={"temp": "🌡️", "feels": "🥵", "humidity": "💧", "wind": "💨",
                                                "gust": "💨", "cloud": "☁️", "rain": "🌧️"}[data["metric"]])
