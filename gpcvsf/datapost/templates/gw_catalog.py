"""Gravitational waves: every confident black-hole / neutron-star merger heard by
LIGO, Virgo and KAGRA (GWOSC catalog), how detections grew, mass vs look-back
time, one featured merger and the records."""
from __future__ import annotations

import math
from datetime import datetime

import numpy as np

from ..render.anim import ease_in_out, ease_out, prog
from ..render.charts import column_chart, nice_ticks
from ..render.story import Chrome, Layout, Scene, Story, enter
from ..render.widgets import headline, hero_value, legend
from ..util import MESES, num
from .base import Caption, Ctx, Param, Template
from .common import parse_t

SOURCE = "Dados: portal de eventos GWOSC (LIGO · Virgo · KAGRA) via OpenDataset"
SOURCE_SHORT = "Dados: GWOSC (LIGO/Virgo/KAGRA) via OpenDataset"
TYPES = {"BBH": "Dois buracos negros", "NSBH": "Estrela de nêutrons + buraco negro", "BNS": "Duas estrelas de nêutrons"}
FOCUS = {
    "heaviest": ("A fusão mais pesada já registrada", lambda e: _v(e, "totalMass"), max),
    "loudest": ("O sinal mais nítido já registrado", lambda e: _v(e, "snr"), max),
    "nearest": ("A fusão mais próxima já registrada", lambda e: _v(e, "distance"), min),
    "farthest": ("A fusão mais distante registrada", lambda e: _v(e, "distance"), max),
    "energetic": ("A fusão mais energética registrada",
                  lambda e: (e.get("radiatedEnergy") or {}).get("solarMasses"), max),
    "latest": ("A detecção confirmada mais recente", lambda e: e["time"], max),
}
RECORD_ROWS = ["nearest", "farthest", "loudest", "heaviest", "energetic"]

# -- cosmology (Planck 2018, flat ΛCDM): luminosity distance -> look-back time ------
_H0, _OM = 67.66, 0.3097
_Z = np.linspace(0, 4, 4001)
_E = np.sqrt(_OM * (1 + _Z) ** 3 + (1 - _OM))
_DC = 299792.458 / _H0 * np.concatenate([[0], np.cumsum((1 / _E[1:] + 1 / _E[:-1]) / 2 * np.diff(_Z))])  # Mpc
_DL = (1 + _Z) * _DC
_TL = 977.79 / _H0 * np.concatenate([[0], np.cumsum(((1 / ((1 + _Z) * _E))[1:] + (1 / ((1 + _Z) * _E))[:-1])
                                                    / 2 * np.diff(_Z))])  # Gyr


def lookback_gyr(dl_mpc: float) -> float:
    return float(np.interp(dl_mpc, _DL, _TL))


def anos(gyr: float) -> str:
    """'780 milhões de anos' / '1,4 bilhão de anos' / '3,2 bilhões de anos'."""
    if gyr < 1:
        return f"{num(gyr * 1000)} milhões de anos"
    return f"{num(gyr, 1)} {'bilhão' if gyr < 2 else 'bilhões'} de anos"


def anos_curto(gyr: float) -> str:
    return f"{num(gyr * 1000)} mi anos" if gyr < 1 else f"{num(gyr, 1)} bi anos"


def ago(gyr: float) -> str:
    return "há " + anos(gyr)


def _v(e: dict, k: str):
    x = e.get(k)
    return x.get("value") if isinstance(x, dict) else None


def _run(e: dict) -> str:
    if e.get("run"):
        return e["run"]
    t = e["time"]
    return "O4a" if t < "2024-04-10" else "O4b"


class GWCatalog(Template):
    def __init__(self):
        super().__init__(
            id="gw-catalog", name="Ondas gravitacionais", category="Espaço", audio_mood="space",
            description="Every confident gravitational-wave detection: growth per year, mass vs look-back time, "
                        "one featured merger and the records.",
            params={"focus": Param("heaviest", "Featured merger: a record (" + ", ".join(FOCUS) +
                                   ") or an event name such as GW150914")})

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        raw = ctx.apis.gw.all_events()
        ev = [e for e in raw["data"] if e.get("confidence") == "confident"]
        if not ev:
            raise RuntimeError("o catálogo de ondas gravitacionais não devolveu eventos confirmados")
        for e in ev:
            d = _v(e, "distance")
            e["_lookback"] = lookback_gyr(d) if d else None
            e["_run"] = _run(e)
        focus = p["focus"]
        if focus in FOCUS:
            label, key, pick = FOCUS[focus]
            cands = [e for e in ev if key(e) is not None and _v(e, "totalMass")]
            fe = pick(cands, key=key)
        else:
            hits = [e for e in raw["data"] if e["name"].lower().startswith(focus.lower())]
            if not hits:
                raise ValueError(f"nenhum evento chamado {focus!r} no catálogo")
            fe = hits[0]
            d = _v(fe, "distance")
            fe["_lookback"] = lookback_gyr(d) if d else None
            label = f"Fusão em destaque · {fe.get('type', '')}".rstrip(" ·")
        years: dict[int, int] = {}
        for e in ev:
            y = int(e["time"][:4])
            years[y] = years.get(y, 0) + 1
        records = {}
        for k in RECORD_ROWS:
            _, key, pick = FOCUS[k]
            cands = [e for e in ev if key(e) is not None]
            records[k] = pick(cands, key=key)["name"]
        return {
            "focus": focus, "focus_label": label, "featured": fe["name"],
            "total": len(ev), "candidates": len(raw["data"]) - len(ev),
            "years": years, "radiated": sum((e.get("radiatedEnergy") or {}).get("solarMasses") or 0 for e in ev),
            "types": {t: sum(1 for e in ev if e["type"] == t) for t in ("BBH", "NSBH", "BNS", "unknown")},
            "records": records, "fetched_at": raw.get("fetchedAt"),
            "_events": ev, "_featured": fe,
        }

    def slug(self, data: dict, p: dict) -> str:
        return f"gw-{p['focus'].lower()}"

    # -- story ---------------------------------------------------------------------
    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        th, u = ctx.theme, lay.u
        x, y, w, h = lay.body
        ev = data["_events"]
        fe = data["_featured"]
        by_name = {e["name"]: e for e in ev}
        tcol = {"BBH": th.series[0], "NSBH": th.series[1], "BNS": th.series[2]}

        # chirp waveform (inspiral -> merger -> ringdown), shape only
        xs = np.linspace(0, 1, 1400)
        xm = 0.80
        tau = np.clip(xm - xs, 0, None)
        phase = -60 * (tau + 0.0015) ** (5 / 8)
        amp = (tau + 0.012) ** (-1 / 4)
        amp /= amp.max()
        ring = xs > xm
        f_m = 60 * (5 / 8) * 0.0015 ** (-3 / 8)
        phase[ring] = phase[~ring][-1] + f_m * (xs[ring] - xm)
        amp[ring] = amp[~ring][-1] * np.exp(-(xs[ring] - xm) / 0.018)
        wave = amp * np.sin(phase)

        def draw_wave(cv, bx, by, bw, bh, p, a, color="accent"):
            n = max(2, int(len(xs) * p))
            pts = [(bx + bw * xs[i], by + bh / 2 - bh / 2 * 0.92 * wave[i]) for i in range(0, n)]
            cv.line(pts, color, 10 * u, a * 0.18)
            cv.line(pts, color, 3.5 * u, a)

        def hook(cv, lay, t, a):
            yb = headline(cv, lay, t, a, "Ondas gravitacionais · 2015 → hoje",
                          "Cada vez que o espaço-tempo tremeu e nós ouvimos", None,
                          size=(84 if lay.tall else 60) * u, max_lines=3)
            hsize = (230 if lay.tall else 170) * u
            ha, hdy = enter(t, 0.3, a, 0.5, 30 * u)
            vy = yb + hsize * 0.78 + 40 * u + hdy
            hero_value(cv, x, vy, num(data["total"] * prog(t, 0.35, 1.6)), "", hsize, ha, color="accent")
            cv.text_block(x, vy + 36 * u, "colisões confirmadas de buracos negros e estrelas de nêutrons",
                          (36 if lay.tall else 30) * u, 650, w, "ink", ha, max_lines=2)
            wy = vy + (190 if lay.tall else 120) * u
            wh = min(y + h - wy - 20 * u, (420 if lay.tall else 220) * u)
            if wh > 60 * u:
                draw_wave(cv, x, wy, w, wh, prog(t, 0.6, 2.4, ease_in_out), a)

        def growth(cv, lay, t, a):
            ys = data["years"]
            y0, y1 = min(ys), max(max(ys), datetime.now().year - 1)
            best = max(ys, key=ys.get)
            yb = headline(cv, lay, t, a, "Detecções por ano",
                          f"{num(ys[best])} só em {best}", "Anos vazios: detectores desligados para melhorias",
                          size=(72 if lay.tall else 54) * u, max_lines=2)
            items = [dict(label=f"’{yr % 100:02d}", value=ys.get(yr, 0), text=num(ys[yr]) if yr in ys else "",
                          color=th.series[0] if yr != best else th.series[1]) for yr in range(y0, y1 + 1)]
            top = yb + 40 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 30 * u
            column_chart(cv, (x + pad, top + pad, w - 2 * pad, y + h - top - 2 * pad), items, t, a, start=0.3,
                         stagger=0.06)

        pts = [e for e in ev if _v(e, "totalMass") and e["_lookback"] is not None and e["type"] in tcol]
        pts.sort(key=lambda e: e["time"])

        def scatter(cv, lay, t, a):
            yb = headline(cv, lay, t, a, f"{len(pts)} fusões com massas medidas",
                          "As fusões mais pesadas são ouvidas de mais longe no tempo", None,
                          size=(64 if lay.tall else 48) * u, max_lines=2)
            la, _ = enter(t, 0.2, a)
            present = [k for k in TYPES if any(e["type"] == k for e in pts)]
            lh = legend(cv, x, yb + 30 * u, [(TYPES[k], tcol[k]) for k in present], 25 * u, la, w, line=False)
            top = yb + 30 * u + lh + 16 * u
            ca = a * prog(t, 0.1, 0.4)
            cv.card(x, top, w, y + h - top, ca)
            pad = 26 * u
            gx0, gy0 = x + pad + 70 * u, top + pad + 34 * u
            gx1, gy1 = x + w - pad - 10 * u, y + h - pad - 60 * u
            tmax = max(e["_lookback"] for e in pts)
            xt = nice_ticks(0, tmax, 4)
            mlo, mhi = math.log10(2), math.log10(max(_v(e, "totalMass") for e in pts) * 1.3)

            def X(v):
                return gx0 + (gx1 - gx0) * v / xt[-1]

            def Y(m):
                return gy1 - (gy1 - gy0) * (math.log10(m) - mlo) / (mhi - mlo)

            for m in (2, 5, 10, 20, 50, 100, 200):
                if 10 ** mlo <= m <= 10 ** mhi:
                    cv.line([(gx0, Y(m)), (gx1, Y(m))], "grid", 2 * u, ca)
                    cv.text(gx0 - 14 * u, Y(m), str(m), 22 * u, 600, "ink2", ca, anchor="rm", tnum=True)
            for v in xt:
                cv.text(X(v), gy1 + 16 * u, num(v, 0 if float(v).is_integer() else 1), 22 * u, 600, "ink2", ca,
                        anchor="mt")
            cv.text((gx0 + gx1) / 2, gy1 + 46 * u, "bilhões de anos atrás (tempo de viagem do sinal)", 22 * u, 600, "ink3", ca,
                    anchor="mt")
            cv.text(gx0 - 14 * u, gy0 - 20 * u, "mass, suns", 22 * u, 600, "ink3", ca, anchor="lb")
            p = prog(t, 0.6, 3.0, ease_in_out)
            n = len(pts)
            r = (7.5 if lay.tall else 6.5) * u
            for k, e in enumerate(pts):
                q = min(1.0, max(0.0, p * n - k) / 3)
                if q <= 0:
                    continue
                px, py = X(e["_lookback"]), Y(_v(e, "totalMass"))
                rr = r * (0.4 + 0.6 * ease_out(q))
                cv.circle(px, py, rr + 2 * u, fill="surface", alpha=a * q)
                cv.circle(px, py, rr, fill=tcol[e["type"]], alpha=a * q * 0.9)
            if fe in pts and fe["_lookback"] is not None:
                fa = a * prog(t, 3.8, 0.4)
                px, py = X(fe["_lookback"]), Y(_v(fe, "totalMass"))
                cv.circle(px, py, r * 2.2, stroke="ink", lw=3 * u, alpha=fa)
                label = fe["name"].split("_")[0]
                lx = px - 24 * u if px > (gx0 + gx1) / 2 else px + 24 * u
                cv.text(lx, py - 8 * u, label, 26 * u, 760, "ink", fa, anchor="rm" if px > (gx0 + gx1) / 2 else "lm")

        m1, m2, mf = _v(fe, "mass1"), _v(fe, "mass2"), _v(fe, "finalMass")
        erad = (fe.get("radiatedEnergy") or {}).get("solarMasses")

        def merger_anim(cv, cx, cy, size, t, a):
            """Two black holes spiral in, merge at tm, ring down with ripples."""
            tm = 2.6
            ma, mb = (m1 or 30), (m2 or 25)
            mfin = mf or (ma + mb) * 0.95
            k = size * 0.16 / math.sqrt(max(ma, mb, mfin))
            ra, rb, rf = k * math.sqrt(ma), k * math.sqrt(mb), k * math.sqrt(mfin)
            # ripples
            for j in range(4):
                ph = (t - tm - j * 0.35)
                if ph > 0:
                    rr = rf + ph * size * 0.28
                    al = max(0.0, 1 - rr / (size * 0.6))
                    cv.circle(cx, cy, rr, stroke="accent", lw=3 * u, alpha=a * al * 0.8)
            if t < tm:
                s = (1 - (t / tm)) ** 0.25
                sep = (ra + rb) * 0.9 + s * size * 0.34
                theta = -8.0 * ((1 - t / tm) ** (5 / 8)) * 6
                da = sep * mb / (ma + mb)
                db = sep * ma / (ma + mb)
                for (r_, d_, ang, col) in ((ra, da, theta, th.series[0]), (rb, db, theta + math.pi, th.series[1])):
                    bx, by = cx + d_ * math.cos(ang), cy + d_ * math.sin(ang) * 0.55
                    cv.circle(bx, by, r_ * 1.35, fill=col, alpha=a * 0.18)
                    cv.circle(bx, by, r_, fill="#000000", alpha=a, stroke=col, lw=3 * u)
            else:
                q = prog(t, tm, 0.35, ease_out)
                cv.circle(cx, cy, rf * 1.4, fill="accent", alpha=a * 0.2 * q)
                cv.circle(cx, cy, rf * (0.8 + 0.2 * q), fill="#000000", alpha=a, stroke="accent", lw=3 * u)

        def featured(cv, lay, t, a):
            name = fe["name"].split("_")[0] if fe["name"].count("_") else fe["name"]
            yb = headline(cv, lay, t, a, data["focus_label"], name, None,
                          size=(92 if lay.tall else 64) * u, max_lines=1)
            facts = []
            if m1 and m2:
                facts.append((f"{num(m1)} + {num(m2)}", "massas solares colidiram" + (f", deixando um buraco negro de "
                                                                                 f"{num(mf)} sóis" if mf else "")))
            if erad:
                facts.append((f"{num(erad, 1 if erad < 10 else 0)} sóis", "de massa viraram pura energia de ondas "
                                                                      "gravitacionais"))
            if fe.get("_lookback") is not None:
                facts.append((anos(fe["_lookback"]), "viajando à velocidade da luz até nos alcançar"))
            _t = parse_t(fe["time"])
            facts.append((f"{_t.day:02d} {MESES[_t.month - 1]} {_t.year}", "quando chegou à Terra"))
            if lay.tall:
                ah = min(620 * u, h * 0.5)
                merger_anim(cv, x + w / 2, yb + 10 * u + ah / 2, ah, t - 0.3, a)
                fy = yb + 20 * u + ah
                fx, fw = x, w
            else:
                ah = min(h - (yb - y) - 30 * u, w * 0.46)
                merger_anim(cv, x + ah / 2, yb + 20 * u + ah / 2, ah, t - 0.3, a)
                fx, fw = x + ah + 30 * u, w - ah - 30 * u
                fy = yb + 30 * u
            big = (44 if lay.tall else 36) * u
            small = (26 if lay.tall else 23) * u
            for k, (b, s) in enumerate(facts[:4]):
                fa, fdy = enter(t, 0.5 + k * 0.22, a, 0.5, 24 * u)
                cv.text(fx, fy + fdy, b, big, 820, "ink", fa, anchor="lt", tnum=True, max_w=fw)
                hh = cv.text_block(fx, fy + big * 0.72 + 14 * u + fdy, s, small, 600, fw, "ink2", fa, max_lines=2)
                fy += big * 0.72 + 14 * u + hh + (30 if lay.tall else 22) * u

        rows = [k for k in RECORD_ROWS if k != data["focus"] and data["records"].get(k) != fe["name"]][:3]

        def record_value(k: str, e: dict) -> tuple[str, str]:
            if k in ("nearest", "farthest"):
                return anos_curto(e["_lookback"]), "tempo de viagem do sinal"
            if k == "loudest":
                return f"SNR {num(_v(e, 'snr'), 1)}", "sinal/ruído"
            if k == "heaviest":
                return f"{num(_v(e, 'totalMass'))} sóis", "massa total"
            return f"{num(e['radiatedEnergy']['solarMasses'], 1)} sóis", "irradiados como ondas"

        def records(cv, lay, t, a):
            yb = headline(cv, lay, t, a, "Recordistas", "Os extremos do catálogo",
                          f"{num(data['radiated'])} sóis de massa irradiados como ondas gravitacionais, no total",
                          size=(72 if lay.tall else 54) * u, max_lines=2)
            cy = yb + 44 * u
            rh = (150 if lay.tall else 112) * u
            labels = {"nearest": "Mais próxima", "farthest": "Mais distante", "loudest": "Mais nítida",
                      "heaviest": "Mais pesada", "energetic": "Mais energética"}
            for k, key in enumerate(rows):
                e = by_name.get(data["records"][key])
                if not e:
                    continue
                ra, rdy = enter(t, 0.3 + k * 0.15, a, 0.5, 30 * u)
                ry = cy + k * (rh + 16 * u) + rdy
                cv.card(x, ry, w, rh, ra)
                cv.rrect(x, ry, 12 * u, rh, 6 * u, fill=tcol.get(e["type"], th.accent), alpha=ra)
                val, unit = record_value(key, e)
                cv.text(x + 40 * u, ry + rh * 0.36, labels[key], (40 if lay.tall else 34) * u, 780, "ink", ra,
                        anchor="lm")
                cv.text(x + 40 * u, ry + rh * 0.70, f"{e['name'].split('_')[0]} · {TYPES.get(e['type'], e['type'])}",
                        23 * u, 600, "ink2", ra, anchor="lm", max_w=w * 0.5)
                cv.text(x + w - 34 * u, ry + rh * 0.40, val, (44 if lay.tall else 36) * u, 820, "ink", ra,
                        anchor="rm", tnum=True)
                cv.text(x + w - 34 * u, ry + rh * 0.72, unit, 22 * u, 600, "ink3", ra, anchor="rm")
            ca, cdy = enter(t, 0.9, a)
            cv.text(x, y + h - 8 * u + cdy, ctx.brand.cta, 34 * u, 700, "accent", ca, anchor="ls")

        return Story([Scene(4.0, hook, "hook"), Scene(5.2, growth, "growth"), Scene(6.4, scatter, "scatter"),
                      Scene(6.0, featured, "featured"), Scene(4.6, records, "records")],
                     Chrome(ctx.brand.mark, self.category, SOURCE), cover_time=2.4)

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        fe = data["_featured"]
        ys = data["years"]
        best = max(ys, key=ys.get)
        name = fe["name"].split("_")[0]
        facts = []
        if _v(fe, "mass1") and _v(fe, "mass2"):
            facts.append(f"{data['focus_label']}: {name}, {num(_v(fe, 'mass1'))} + {num(_v(fe, 'mass2'))} massas solares"
                         + (f", ocorrida {ago(fe['_lookback'])}" if fe.get("_lookback") is not None else ""))
        facts += [
            f"{num(ys[best])} detecções só em {best}",
            f"{num(data['radiated'])} sóis de massa irradiados como ondas gravitacionais em todo o catálogo",
            f"{num(data['types']['BBH'])} foram pares de buracos negros; {data['types']['BNS']} foram pares de estrelas de nêutrons",
            f"Só detecções confiáveis; outros {data['candidates']} candidatos aparecem como marginais/externos",
        ]
        return Caption(
            title=f"{data['total']} colisões no espaço-tempo desde 2015",
            hook=(f"Desde 2015, LIGO, Virgo e KAGRA detectaram com segurança {data['total']} colisões de "
                  "buracos negros e estrelas de nêutrons."),
            facts=facts,
            hashtags=["espaco", "ondasgravitacionais", "buracosnegros", "astronomia", "fisica", "LIGO", "dados"],
            source=SOURCE_SHORT, emoji="🌌")
