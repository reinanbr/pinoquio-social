"""Command line: list | make | preview | batch | auto | plan | check"""
from __future__ import annotations

import argparse
import sys
import traceback
from datetime import date, datetime, timedelta

from .config import load_config

# -- daily rotation ---------------------------------------------------------------------------
# Global by design: every cycle mixes US, Europe, Asia, Latin America, Africa and the Middle East
# so no single market dominates the feed. Each cycle advances by ISO week, so the same weekday
# shows something different every week.
_ASSETS = ["^GSPC", "GC=F", "BTC-USD", "NVDA", "^N225", "CL=F", "ASML.AS", "EURUSD=X", "TSM", "^STOXX50E",
           "AAPL", "^BSESN", "SI=F", "MSFT", "^FTSE", "ETH-USD", "0700.HK", "^BVSP", "AMZN", "^GDAXI", "HG=F",
           "TSLA", "^HSI", "NG=F", "GOOGL", "^MXX", "META", "^KS11"]
_VERSUS = ["GC=F;BTC-USD;^GSPC", "AAPL;MSFT;NVDA;GOOGL", "^GSPC;^STOXX50E;^N225;^BSESN", "GC=F;SI=F;HG=F",
           "BTC-USD;ETH-USD;SOL-USD", "^GSPC;^IXIC;^DJI", "TSM;005930.KS;ASML.AS", "CL=F;BZ=F;NG=F",
           "AMZN;META;TSLA", "^HSI;000001.SS;^N225", "^BVSP;^MXX;^GSPTSE", "GC=F;^GSPC"]
_VERSUS_PERIOD = ["1y", "5y", "ytd", "1y", "3y", "10y"]
_MOVERS = ["big-tech", "commodities", "europe-stocks", "asia-stocks", "world-indices", "us-rates", "crypto",
           "brazil-stocks", "us-indices"]
_FX_SETS = ["majors", "emerging", "asia", "europe", "americas"]
_FX_BASES = ["USD", "USD", "EUR", "USD", "GBP"]
_MACRO = [("growth", "g20"), ("inflation", "g7"), ("unemployment", "europe"), ("gdp-pc", "asia"),
          ("growth", "africa"), ("inflation", "latam"), ("debt", "g7"), ("fdi-gdp", "asia"), ("growth", "brics"),
          ("real-rate", "g20"), ("unemployment", "latam"), ("gdp-pc", "europe"), ("inflation", "africa"),
          ("exports", "g20")]
_COUNTRIES = ["USA", "CHN", "JPN", "DEU", "IND", "GBR", "FRA", "BRA", "CAN", "KOR", "AUS", "MEX", "IDN", "SAU",
              "TUR", "ZAF", "NGA", "ESP", "ITA", "CHE", "NLD", "SWE", "POL", "VNM", "EGY", "ARG", "ARE", "SGP"]
_LESSONS = ["compound", "inflation", "rule72", "dca"]
_INFL_COUNTRIES = ["USA", "GBR", "DEU", "JPN", "IND", "BRA", "MEX", "ZAF", "TUR", "CAN"]
_RACES = ["gdp", "gdp-pc", "exports", "gdp-ppp", "population"]


def rotation(d: date) -> list[tuple[str, dict]]:
    """Posts for one day, most important first."""
    wk = d.isocalendar()[1] + d.year * 53
    pick = lambda xs, k=0: xs[(wk + k) % len(xs)]
    wd = d.weekday()
    if wd == 5:       # Saturday: weekly recap + crypto (crypto trades all weekend)
        return [("market-wrap", {"period": "1w"}), ("crypto-board", {"period": "7d"}),
                ("movers", {"universe": pick(_MOVERS, 3), "period": "1w"})]
    if wd == 6:       # Sunday: education + a long read on the world economy
        lesson = pick(_LESSONS)
        lp = {"lesson": lesson}
        if lesson == "inflation":
            lp["country"] = pick(_INFL_COUNTRIES)
        sunday = [("country-profile", {"country": pick(_COUNTRIES)}),
                  ("gdp-race", {"indicator": pick(_RACES)}),
                  ("fdi-report", {})][wk % 3]
        return [("money-lesson", lp), sunday, ("crypto-board", {"period": "24h"})]
    feature = {
        0: ("fx-board", {"base": pick(_FX_BASES), "set": pick(_FX_SETS), "period": "1m"}),
        1: ("macro-compare", {"indicator": pick(_MACRO)[0], "group": pick(_MACRO)[1]}),
        2: ("movers", {"universe": pick(_MOVERS), "period": "1w"}),
        3: ("asset", {"symbol": pick(_ASSETS), "period": "1y"}),
        4: ("versus", {"symbols": pick(_VERSUS), "period": pick(_VERSUS_PERIOD)}),
    }[wd]
    extra = {
        0: ("asset", {"symbol": pick(_ASSETS, 7), "period": "ytd"}),
        1: ("crypto-board", {"period": "24h"}),
        2: ("country-profile", {"country": pick(_COUNTRIES, 11)}),
        3: ("money-lesson", {"lesson": pick(_LESSONS, 1)}),
        4: ("movers", {"universe": pick(_MOVERS, 5), "period": "1w"}),
    }[wd]
    return [("market-wrap", {"period": "1d"}), feature, extra]


# -- phone publishing (shared autopilot of phyjs) ----------------------------------------
# Posts of the day, in order; they match automacao.horarios in publicar.yaml.
SLOTS = ["market", "feature"]
# Print-inspired looks, one per post, never the same twice in a row. The dark "midnight" theme
# (navy + blue corner glow) is left out: that is the typical look of AI-made videos.
THEME_ROTATION = ["jornal", "caderno", "planta", "paper", "lousa", "cafe"]


def theme_for(d: date, pos: int) -> str:
    return THEME_ROTATION[(d.toordinal() * len(SLOTS) + pos) % len(THEME_ROTATION)]


def plan_for(d: date, count: int) -> list[tuple[str, dict]]:
    jobs = rotation(d)
    k = 1
    while len(jobs) < count:            # borrow features from the following days
        jobs += [j for j in rotation(d + timedelta(days=k))[1:] if j not in jobs]
        k += 1
    return jobs[:count]


# -- CLI plumbing ---------------------------------------------------------------------------------
def _params(pairs: list[str] | None) -> dict:
    out = {}
    for kv in pairs or []:
        if "=" not in kv:
            raise SystemExit(f"bad -p value {kv!r}; use key=value")
        k, v = kv.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _common(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--config", help="path to investpost.yaml")
    ap.add_argument("--platforms", help="comma list: instagram,tiktok,kwai,shorts,x")
    ap.add_argument("--formats", help="extra masters to render, e.g. 4x5,16x9")
    ap.add_argument("--theme", choices=["midnight", "paper", "midnight-cvd", "paper-cvd",
                                        "jornal", "lousa", "caderno", "planta", "cafe"])
    ap.add_argument("--audio", help="ambient | silent | path to an audio file")
    ap.add_argument("--site", help="site shown on every frame and in captions, e.g. invest.reinanbr.com")
    ap.add_argument("--out", help="output directory")
    ap.add_argument("--workers", type=int, help="render processes (0 = all cores)")
    ap.add_argument("--fps", type=int)
    ap.add_argument("--encoder", choices=["auto", "vaapi", "x264"])
    ap.add_argument("--x-format", choices=["1x1", "9x16"])
    ap.add_argument("--preview", action="store_true", help="render a contact sheet PNG instead of video")
    ap.add_argument("--force", action="store_true", help="re-render even if today's post already exists")
    ap.add_argument("--refresh", action="store_true", help="ignore the API cache")
    ap.add_argument("--offline", action="store_true", help="use cached API responses only")
    ap.add_argument("-v", "--verbose", action="store_true")


def _cfg(a):
    cfg = load_config(a.config)
    for k in ("theme", "audio", "workers", "fps", "encoder"):
        if getattr(a, k, None) is not None:
            setattr(cfg, k, getattr(a, k))
    if a.out:
        cfg.out_dir = a.out
    if a.site:
        cfg.brand.site = a.site
    if a.platforms:
        cfg.platforms = [s.strip() for s in a.platforms.split(",") if s.strip()]
    if getattr(a, "x_format", None):
        cfg.x_format = a.x_format
    return cfg


def cmd_list(a) -> int:
    from .data.universe import COUNTRY_SETS, CURRENCY_SETS, UNIVERSES
    from .templates import all_templates
    for t in all_templates():
        print(f"\n{t.id}  [{t.category}]\n  {t.description}")
        for k, p in t.params.items():
            ch = f" (one of: {', '.join(map(str, p.choices))})" if p.choices else ""
            print(f"    -p {k}=…  {p.help}. Default: {p.default!r}{ch}")
    print("\nAsset universes:", ", ".join(UNIVERSES))
    print("Currency sets:", ", ".join(CURRENCY_SETS))
    print("Country groups:", ", ".join(COUNTRY_SETS))
    return 0


def _run(jobs: list[tuple[str, dict]], a, cfg) -> int:
    from .pipeline import make_ctx, make_post
    ctx = make_ctx(cfg, refresh=a.refresh, offline=a.offline, verbose=a.verbose)
    formats = [s for s in (a.formats or "").split(",") if s]
    fails = 0
    for tid, params in jobs:
        try:
            make_post(tid, params, cfg, formats=formats, preview=a.preview, ctx=ctx,
                      skip_existing=not getattr(a, "force", False))
        except Exception as e:  # keep going: one failing provider must not kill the day
            fails += 1
            print(f"✖ {tid} {params}: {e}", file=sys.stderr)
            if a.verbose:
                traceback.print_exc()
    print(f"{len(jobs) - fails}/{len(jobs)} posts OK")
    return 1 if fails else 0


def cmd_make(a) -> int:
    return _run([(a.template, _params(a.param))], a, _cfg(a))


def cmd_batch(a) -> int:
    import yaml
    plan = yaml.safe_load(open(a.plan, encoding="utf-8")) or {}
    cfg = _cfg(a)
    d = plan.get("defaults", {})
    if "platforms" in d and not a.platforms:
        cfg.platforms = d["platforms"]
    jobs = [(p["template"], {k: str(v) for k, v in (p.get("params") or {}).items()}) for p in plan.get("posts", [])]
    return _run(jobs, a, cfg)



def _yaml_com_env(arq):
    """YAML com ${NOME} trocados pelo .env da raiz do Pinóquio Social (mesma regra do eqpost)."""
    import sys
    from pathlib import Path as _P
    phyjs = str(_P(__file__).resolve().parents[2] / "phyjs")
    if phyjs not in sys.path:
        sys.path.insert(0, phyjs)
    import yaml
    from eqpost.config import carregar_env, expandir
    carregar_env()
    return expandir(yaml.safe_load(_P(arq).read_text(encoding="utf-8")) or {})

def _date(s: str | None) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date() if s else date.today()


def cmd_auto(a) -> int:
    jobs = plan_for(_date(a.date), a.count)
    print("auto plan:", "; ".join(f"{t} {p}" for t, p in jobs))
    return _run(jobs, a, _cfg(a))


def cmd_plan(a) -> int:
    d0 = _date(a.date)
    for k in range(a.days):
        d = d0 + timedelta(days=k)
        print(d.strftime("%a %Y-%m-%d"))
        for t, p in plan_for(d, a.count):
            print(f"   {t:16s} {' '.join(f'{k}={v}' for k, v in p.items())}")
    return 0


def _with_music(text: str, line: str, limit: int | None = None, measure=len) -> str:
    """Music credit before the closing hashtag line (or at the end), only if it fits."""
    lines = text.rstrip().split("\n")
    if lines and lines[-1].lstrip().startswith("#"):
        out = "\n".join(lines[:-1]).rstrip() + f"\n\n{line}\n" + lines[-1]
    else:
        out = text.rstrip() + f"\n\n{line}"
    return out if limit is None or measure(out) <= limit else text


def cmd_pacote(a) -> int:
    """Renders one post of the day into publicacao.pacotes/<date>_<slot>/ (video.mp4 + legendas.json),
    the package format read by the shared phone publisher (./eq --config publicar.yaml publicar)."""
    import json
    import os
    from pathlib import Path

    import yaml

    from .pipeline import make_ctx, make_post
    from .publish.captions import x_length
    from .publish.platforms import PLATFORMS
    from .trilha import escolher, faixas, linha_credito

    root = Path(__file__).resolve().parent.parent
    pub = _yaml_com_env(root / "publicar.yaml")
    extra = pub.get("investpost") or {}
    pacotes = Path(pub["publicacao"]["pacotes"])
    d = _date(a.data)
    if a.post not in SLOTS:
        raise SystemExit(f"unknown post {a.post!r}; posts of the day: {', '.join(SLOTS)}")
    pos = SLOTS.index(a.post)
    tid, params = plan_for(d, len(SLOTS))[pos]
    cfg = _cfg(a)
    cfg.theme = a.theme or theme_for(d, pos)
    cfg.platforms = list(PLATFORMS)
    cfg.x_format = "9x16"
    out = pacotes / f"{d.isoformat()}_{a.post}"
    if (out / "video.mp4").exists() and (out / "legendas.json").exists() and not a.force:
        print(f"= {out} already exists (use --force to redo)")
        return 0
    tracks = [t for folder in extra.get("music_dirs") or [] for t in faixas(Path(folder))]
    track = None
    if tracks:
        tmp = root / ".cache" / "music_pool"
        tmp.mkdir(parents=True, exist_ok=True)
        for t in tracks:  # one pool folder, so escolher() sees every track
            link = tmp / t.name
            if not link.exists():
                link.symlink_to(t)
            cred = t.parent / "creditos.json"
            if cred.exists():
                pool = tmp / "creditos.json"
                merged = json.loads(pool.read_text()) if pool.exists() else {}
                merged.update(json.loads(cred.read_text(encoding="utf-8")))
                pool.write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
        track = escolher(tmp, f"invest:{d.isoformat()}:{a.post}")
    print(f"── {d} {a.post}: {tid} {params} · look: {cfg.theme}" + (f" · music: {track.name}" if track else ""))
    ctx = make_ctx(cfg, refresh=a.refresh, offline=a.offline, verbose=a.verbose)
    make_post(tid, params, cfg, ctx=ctx, out=out, trilha=track, x_vertical=False)
    man = json.loads((out / "post.json").read_text(encoding="utf-8"))
    caps, music = man["captions"], man.get("music")
    line = f"🎵 {linha_credito(music)}" if music else ""
    leg = {
        "slot": a.post, "ordem": pos + 1, "nome": tid, "data": d.isoformat(), "template": tid, "params": params,
        "theme": cfg.theme,
        "instagram": _with_music(caps["instagram"]["caption"], line, PLATFORMS["instagram"].caption_max) if line else caps["instagram"]["caption"],
        "tiktok": _with_music(caps["tiktok"]["caption"], line, PLATFORMS["tiktok"].caption_max) if line else caps["tiktok"]["caption"],
        "kwai": _with_music(caps["kwai"]["caption"], line, PLATFORMS["kwai"].caption_max) if line else caps["kwai"]["caption"],
        "x": _with_music(caps["x"]["caption"], line, PLATFORMS["x"].caption_max, x_length) if line else caps["x"]["caption"],
        "youtube": {"titulo": caps["shorts"]["title"],
                    "descricao": _with_music(caps["shorts"]["description"], line, PLATFORMS["shorts"].caption_max)
                    if line else caps["shorts"]["description"]},
    }
    if music:
        leg["trilha"] = {"titulo": music["titulo"], "autor": music.get("autor", ""), "arquivo": music["arquivo"]}
    video = out / man["files"]["9x16"]
    for name, src in (("video.mp4", video), ("capa.jpg", out / man["files"]["cover_9x16"])):
        dst = out / name
        if dst.exists():
            dst.unlink()
        os.link(src, dst)
    (out / "legendas.json").write_text(json.dumps(leg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✔ package {out}")
    return 0


def cmd_check(a) -> int:
    from .pipeline import make_ctx
    from .render.encode import vaapi_available
    cfg = _cfg(a)
    ctx = make_ctx(cfg, refresh=True, verbose=a.verbose)
    ap = ctx.apis
    checks = [
        ("Yahoo Finance (S&P 500)", lambda: f"{ap.market.history('^GSPC', '1m').last:,.2f}"),
        ("ECB / Frankfurter", lambda: f"1 USD = {ap.fx.latest('USD', ['EUR'])['rates']['EUR']} EUR"),
        ("CoinGecko", lambda: f"{len(ap.crypto.markets(3))} coins"),
        ("World Bank", lambda: f"{len(ap.macro.countries())} countries"),
        ("ffmpeg VAAPI", lambda: "available" if vaapi_available() else "not available (libx264 will be used)"),
    ]
    ok = True
    for name, fn in checks:
        try:
            print(f"  ✔ {name}: {fn()}")
        except Exception as e:
            ok = False
            print(f"  ✖ {name}: {e}")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="investpost", description="Daily finance & economy videos (English) for "
                                 "Instagram Reels, TikTok, Kwai, YouTube Shorts and X.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list templates and their parameters").set_defaults(fn=cmd_list)
    for name in ("make", "preview"):
        sp = sub.add_parser(name, help="render one post" if name == "make" else "contact sheet only (fast)")
        sp.add_argument("template")
        sp.add_argument("-p", "--param", action="append", help="template parameter key=value (repeatable)")
        _common(sp)
        sp.set_defaults(fn=cmd_make, force_preview=name == "preview")
    sb = sub.add_parser("batch", help="render every post in a YAML plan")
    sb.add_argument("plan")
    _common(sb)
    sb.set_defaults(fn=cmd_batch)
    sa = sub.add_parser("auto", help="render today's posts from the built-in global rotation")
    sa.add_argument("--date", help="YYYY-MM-DD (default: today)")
    sa.add_argument("--count", type=int, default=2, help="posts per day (default 2)")
    _common(sa)
    sa.set_defaults(fn=cmd_auto)
    pk = sub.add_parser("pacote", help="render one post of the day as a phone-publishing package")
    _common(pk)
    pk.add_argument("--data", help="YYYY-MM-DD (default: today)")
    pk.add_argument("--post", required=True, help="post of the day: " + ", ".join(SLOTS))
    pk.set_defaults(fn=cmd_pacote)

    pp = sub.add_parser("plan", help="print the rotation for the coming days (no rendering)")
    pp.add_argument("--date")
    pp.add_argument("--days", type=int, default=7)
    pp.add_argument("--count", type=int, default=2)
    pp.set_defaults(fn=cmd_plan)
    sc = sub.add_parser("check", help="ping every data source and the GPU encoder")
    _common(sc)
    sc.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    if getattr(a, "force_preview", False):
        a.preview = True
    return a.fn(a)
