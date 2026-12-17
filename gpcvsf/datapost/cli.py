"""Command line: hoje | agenda | publicar (pt-BR, 3 posts/dia) · list | make | preview | batch | auto | check"""
from __future__ import annotations

import argparse
import sys
import traceback
from datetime import date, datetime

from .config import load_config
from .places import CITIES, PRESETS, RIVERS, SATELLITE_SPOTS

# Daily rotation used by `auto`: one slot per weekday (Mon=0). Each slot is a
# function of the date so consecutive weeks rotate presets/variables/cities.
_CITY_CYCLE = ["Lisbon", "Tokyo", "São Paulo", "New York", "Dubai", "London", "Sydney", "Mexico City",
               "Cairo", "Moscow", "Mumbai", "Buenos Aires", "Reykjavik", "Singapore", "Rio de Janeiro"]
_VAR_CYCLE = ["wind", "precip", "temp", "storm", "cloud", "jet", "pwat", "snow"]
_PRESET_CYCLE = ["world", "europe", "brazil", "usa", "asia", "latam", "africa", "extremes"]
_GW_CYCLE = ["heaviest", "nearest", "loudest", "farthest", "energetic", "latest"]


def rotation(d: date) -> list[tuple[str, dict]]:
    wk = d.isocalendar()[1]
    day = d.toordinal()
    slots = [
        [("hot-vs-cold", {})],
        [("city-compare", {"preset": _PRESET_CYCLE[wk % len(_PRESET_CYCLE)]})],
        [("world-weather", {"var": _VAR_CYCLE[wk % len(_VAR_CYCLE)]})],
        [("city-forecast", {"city": _CITY_CYCLE[day % len(_CITY_CYCLE)]})],
        [("satellite-view", {"spot": str(wk % len(SATELLITE_SPOTS))})],
        [("gw-catalog", {"focus": _GW_CYCLE[wk % len(_GW_CYCLE)]})] if wk % 2 == 0
        else [("river-basin", {"river": RIVERS[(wk // 2) % len(RIVERS)]})],
        [("world-weather", {"var": _VAR_CYCLE[(wk + 3) % len(_VAR_CYCLE)]}),
         ("city-compare", {"preset": "extremes", "metric": "feels"})],
    ]
    return slots[d.weekday()]


def _params(pairs: list[str] | None) -> dict:
    out = {}
    for kv in pairs or []:
        if "=" not in kv:
            raise SystemExit(f"bad -p value {kv!r}; use key=value")
        k, v = kv.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _common(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--config", help="path to datapost.yaml")
    ap.add_argument("--platforms", help="comma list: instagram,tiktok,kwai,shorts,x")
    ap.add_argument("--formats", help="extra masters to render, e.g. 4x5,16x9")
    from .render.theme import THEMES
    ap.add_argument("--theme", choices=sorted(THEMES))
    ap.add_argument("--units", choices=["metric", "imperial"])
    ap.add_argument("--audio", help="ambient | silent | path to an audio file")
    ap.add_argument("--site", help="brand site shown in the video and linked in captions "
                    "(default data.reinanbr.com)")
    ap.add_argument("--out", help="output directory")
    ap.add_argument("--workers", type=int, help="render processes (0 = all cores)")
    ap.add_argument("--fps", type=int)
    ap.add_argument("--x-format", choices=["1x1", "9x16"])
    ap.add_argument("--preview", action="store_true", help="render a contact sheet PNG instead of video")
    ap.add_argument("--refresh", action="store_true", help="ignore the API cache")
    ap.add_argument("--offline", action="store_true", help="use cached API responses only")
    ap.add_argument("-v", "--verbose", action="store_true")


def _cfg(a):
    cfg = load_config(a.config)
    for k in ("theme", "units", "audio", "workers", "fps"):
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
    from .templates import all_templates
    for t in all_templates():
        print(f"\n{t.id}  [{t.category}]\n  {t.description}")
        for k, p in t.params.items():
            ch = f" (one of: {', '.join(map(str, p.choices))})" if p.choices else ""
            print(f"    -p {k}=…  {p.help}. Default: {p.default!r}{ch}")
    print("\nCity presets:", ", ".join(PRESETS))
    print("Satellite spots:", ", ".join(f"{i}={s[0]}" for i, s in enumerate(SATELLITE_SPOTS)))
    print("Rivers (checked):", ", ".join(RIVERS))
    print(f"Curated cities: {len(CITIES)} (any other place is geocoded)")
    return 0


def _one(tid: str, params: dict, cfg, formats: list[str], preview: bool,
         refresh: bool, offline: bool, verbose: bool) -> bool:
    from .pipeline import make_ctx, make_post
    ctx = make_ctx(cfg, refresh=refresh, offline=offline, verbose=verbose)
    try:
        make_post(tid, params, cfg, formats=formats, preview=preview, ctx=ctx)
        return True
    except Exception as e:
        print(f"✖ {tid} {params}: {e}", file=sys.stderr)
        if verbose:
            traceback.print_exc()
        return False


def _child(*args) -> None:
    sys.exit(0 if _one(*args) else 1)


def _run(jobs: list[tuple[str, dict]], a, cfg) -> int:
    formats = [s for s in (a.formats or "").split(",") if s]
    args = (cfg, formats, a.preview, a.refresh, a.offline, a.verbose)
    if len(jobs) == 1:
        return 0 if _one(*jobs[0], *args) else 1
    # Several posts: each one renders in a fresh process. In one long-lived process the memory of
    # earlier posts piles up and is copied into every forked render worker; on a 4 GB machine the
    # OOM killer then took down the whole batch at satellite-view without a word.
    import multiprocessing as mp
    spawn = mp.get_context("spawn")
    fails = 0
    for tid, params in jobs:
        sys.stdout.flush()
        sys.stderr.flush()
        proc = spawn.Process(target=_child, args=(tid, params, *args))
        proc.start()
        proc.join()
        if proc.exitcode != 0:
            fails += 1
            if proc.exitcode is not None and proc.exitcode < 0:
                why = "killed (SIGKILL, likely out of memory)" if proc.exitcode == -9 else f"killed by signal {-proc.exitcode}"
                print(f"✖ {tid} {params}: {why}", file=sys.stderr)
    if fails:
        print(f"{fails} of {len(jobs)} posts failed", file=sys.stderr)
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


def cmd_auto(a) -> int:
    d = datetime.strptime(a.date, "%Y-%m-%d").date() if a.date else date.today()
    jobs: list[tuple[str, dict]] = []
    k = 0
    while len(jobs) < a.count:
        from datetime import timedelta
        jobs += rotation(d + timedelta(days=k))
        k += 1
    jobs = jobs[: a.count]
    print("auto plan:", ", ".join(f"{t}{p or ''}" for t, p in jobs))
    return _run(jobs, a, _cfg(a))


def _temp_check(ctx) -> str:
    """Compare the API's cached 2 m temperature with the one implied by its dew point + humidity."""
    import numpy as np

    from .api.weather import TEMP_TOLERANCE, temp_from_dewpoint
    w = ctx.apis.weather
    h = w.current_hour()
    t = w.raw_grid("temp", h, step=4).values
    td = w.raw_grid("dewpoint", h, step=4).values
    rh = w.raw_grid("humidity", h, step=4).values
    gap = float(np.nanpercentile(np.abs(t - temp_from_dewpoint(td, rh)), 95))
    if gap > TEMP_TOLERANCE:
        return (f"upstream field inconsistent (p95 gap {gap:.1f} °C, max upstream {np.nanmax(t):.1f} °C) — "
                "datapost derives temperature from dew point + humidity")
    return f"ok (p95 gap {gap:.1f} °C)"


def cmd_check(a) -> int:
    from .pipeline import make_ctx
    cfg = _cfg(a)
    ctx = make_ctx(cfg, refresh=True, verbose=a.verbose)
    checks = [
        ("weather /health", lambda: ctx.apis.weather.health()["status"]),
        ("weather map cache", lambda: f"ready={ctx.apis.weather.map_meta()['ready']}"),
        ("gravitational waves /stats", lambda: f"{ctx.apis.gw.stats()['total']} events"),
        ("geo /catalog", lambda: ", ".join(k for k, v in ctx.apis.geo.catalog()["providers"]["satellite"].items() if v)),
        ("2 m temperature consistency", lambda: _temp_check(ctx)),
    ]
    ok = True
    for name, fn in checks:
        try:
            print(f"  ✔ {name}: {fn()}")
        except Exception as e:
            ok = False
            print(f"  ✖ {name}: {e}")
    return 0 if ok else 1


# ───────────────────────────── agenda diária (pt-BR, 3 posts) ─────────────────────────────

def _dia(a) -> date:
    return date.fromisoformat(a.data) if getattr(a, "data", None) else date.today()


def _escolher_posts(d: date, post: str | None):
    from .agenda import posts_do_dia
    posts = posts_do_dia(d)
    if post:
        posts = [p for p in posts if post in (p.slot, str(p.ordem))]
        if not posts:
            raise SystemExit(f"post '{post}' não existe (use clima, geo, dados ou 1, 2, 3)")
    return posts


def cmd_hoje(a) -> int:
    from .agenda import gerar
    cfg = load_config(a.config)
    falhas = 0
    for p in _escolher_posts(_dia(a), a.post):
        if p.pasta.exists() and not a.forcar:
            print(f"· {p.data} {p.slot}: já gerado em {p.pasta} (use --forcar para refazer)")
            continue
        print(f"── {p.data} · post {p.ordem}/3 · {p.nome}: {p.descricao()}")
        try:
            gerar(p, cfg)
        except Exception as e:
            falhas += 1
            print(f"✖ {p.slot}: {e}", file=sys.stderr)
            traceback.print_exc()
    return 1 if falhas else 0


def cmd_agenda(a) -> int:
    from datetime import timedelta

    from .agenda import posts_do_dia
    d0 = _dia(a)
    for k in range(a.dias):
        d = d0 + timedelta(days=k)
        print(f"\n{d.isoformat()} ({['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'][d.weekday()]})")
        for p in posts_do_dia(d):
            st = "gerado" if (p.pasta / "video.mp4").exists() else ""
            print(f"  {p.ordem}. {p.slot:<6} {p.descricao():<70} {st}")
    return 0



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

# o publicador (eqpost) mora em phyjs/ no Pinóquio Social
_EQ = __import__("pathlib").Path(__file__).resolve().parents[2] / "phyjs" / "eq"


def _pub_cfg() -> dict:
    import yaml

    from .agenda import RAIZ
    return _yaml_com_env(RAIZ / "publicar.yaml")


def _pendente(pasta, pub: dict) -> tuple[bool, bool]:
    """(falta publicar em alguma rede?, já saiu em alguma rede?)

    Usa as mesmas regras por rede do publicador (eqpost.publicar.fora_da_rede: atraso_max_dias,
    max_por_dia, pausa_apos_recusa_h): uma rede que não recebe este vídeo agora não conta como
    "falta", senão o piloto acordaria o celular só para o publicador dizer "agora não"."""
    import json
    from pathlib import Path
    import sys
    phyjs = str(Path(__file__).resolve().parents[2] / "phyjs")
    if phyjs not in sys.path:
        sys.path.insert(0, phyjs)
    from eqpost.publicar import fora_da_rede
    arq = Path(pub["estado"])
    itens = json.loads(arq.read_text(encoding="utf-8"))["itens"] if arq.exists() else {}
    estado = {"itens": itens}
    redes = [r for r, c in (pub.get("redes") or {}).items() if (c or {}).get("ativo", True)]
    falta = saiu = False
    for r in redes:
        e = itens.get(f"{pasta.name}:{r}", {})
        if e.get("status") in ("publicado", "verificar"):
            saiu = True
        elif e.get("status") == "pulado":
            continue
        elif e.get("tentativas", 0) < int(pub.get("max_tentativas", 3)):
            if fora_da_rede(Path(pasta), r, pub, estado):
                continue
            falta = True
    return falta, saiu


def _render_falhas(pasta, novo: int | None = None) -> int:
    """Renders começados e não terminados de cada pacote (saida/.render_falhas.json, fora do git).
    Com `novo`, grava esse valor (0 apaga a entrada)."""
    import json
    from pathlib import Path
    arq = Path(pasta).parent / ".render_falhas.json"
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    atual = int(dados.get(Path(pasta).name, 0))
    if novo is not None:
        if novo:
            dados[Path(pasta).name] = novo
        else:
            dados.pop(Path(pasta).name, None)
        arq.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        return novo
    return atual


def _pular_post(pasta, pub: dict, motivo: str) -> None:
    """Marca o pacote como pulado nas redes ativas que ainda não o receberam (o piloto segue para o
    próximo post)."""
    import sys
    from pathlib import Path
    phyjs = str(Path(__file__).resolve().parents[2] / "phyjs")
    if phyjs not in sys.path:
        sys.path.insert(0, phyjs)
    from eqpost import publicar
    publicar.ARQ_ESTADO = Path(pub["estado"])
    est = publicar.ler_estado()
    nome = Path(pasta).name
    for r, c in (pub.get("redes") or {}).items():
        if not (c or {}).get("ativo", True):
            continue
        if est["itens"].get(f"{nome}:{r}", {}).get("status") in ("publicado", "verificar"):
            continue
        publicar.anotar(est, f"{nome}:{r}", data=nome[:10], pasta=nome, rede=r, status="pulado", obs=motivo)


def cmd_publicar(a) -> int:
    """Renderiza (se faltar ou estiver velho) o próximo post do dia e chama o publicador do eqpost."""
    import subprocess
    from datetime import timezone

    from .agenda import RAIZ, gerado_em, gerar
    pc = _pub_cfg()
    pub, extra = pc["publicacao"], pc.get("datapost") or {}
    d = _dia(a)
    repasse = [f for f, on in (("--ensaio", a.ensaio), ("--diagnostico", a.diagnostico), ("--contas", a.contas),
                               ("--inspecionar", a.inspecionar), ("--refazer-erros", a.refazer_erros),
                               ("--ignorar-vpn", a.ignorar_vpn)) if on]
    if a.redes:
        repasse += ["--redes", a.redes]
    if a.serial:
        repasse += ["--serial", a.serial]
    cmd = [extra.get("eq", str(_EQ)), "--config", str(RAIZ / "publicar.yaml"), "publicar",
           "--data", d.isoformat()]
    if not (a.diagnostico or a.contas or a.inspecionar):
        alvo = None
        for p in _escolher_posts(d, a.post):
            falta, saiu = _pendente(p.pasta, pub)
            if falta or not p.pasta.exists():
                alvo = (p, saiu)
                break
        if not alvo:
            print(f"✔ os posts de {d} já foram publicados (ou esgotaram as tentativas)")
            return 0
        p, saiu = alvo
        quando = gerado_em(p.pasta)
        velho = quando is None or (datetime.now(timezone.utc) - quando).total_seconds() > \
            3600 * float(extra.get("max_idade_h", 3))
        if not (p.pasta / "video.mp4").exists() or (velho and not saiu):
            # 17/12/2026: o render de satélite foi morto por falta de memória 9 vezes seguidas, e o
            # piloto repetia o mesmo post a cada 10 min (render que falha não conta tentativa). A
            # conta é feita ANTES de renderizar, porque o systemd mata o piloto junto com o render
            # (oom-kill): render começado e não terminado é falha. Na max_falhas_render-ésima, pula.
            limite = int(extra.get("max_falhas_render", 3))
            falhas = _render_falhas(p.pasta)
            if falhas >= limite:
                _pular_post(p.pasta, pub, f"a renderização não terminou {falhas} vezes (falta de memória ou "
                                          f"dados indisponíveis); pulado sozinho para não repetir a cada 10 min")
                print(f"✖ {p.slot}: a renderização não terminou {falhas} vezes; post pulado")
                return 0
            _render_falhas(p.pasta, falhas + 1)
            print(f"── renderizando {p.slot} ({p.descricao()}) com dados de agora…")
            try:
                gerar(p, load_config(a.config))
            finally:   # descanso do PC entre renders (eqpost/termico.py)
                subprocess.call([extra.get("eq", str(_EQ)), "termico", "marcar", "render"])
            _render_falhas(p.pasta, 0)   # terminou: zera a conta
        cmd += ["--post", p.slot]
    return subprocess.call(cmd + repasse)


def cmd_piloto(a) -> int:
    """Piloto automático (timer do systemd a cada 10 min): publica o post vencido mais antigo
    (atrasados primeiro), respeitando janela e intervalo; o celular é dividido com o phyjs."""
    import fcntl
    import json
    import subprocess
    from datetime import datetime, time, timedelta
    from pathlib import Path

    from .agenda import RAIZ, posts_do_dia

    def log(msg):
        print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)

    def hora(s):
        h, m = s.split(":")
        return time(int(h), int(m))

    pc = _pub_cfg()
    pub, extra = pc["publicacao"], pc.get("datapost") or {}
    c = {"ativo": True, "horarios": ["10:30", "15:30", "20:00"], "janela": ["07:30", "23:30"],
         "intervalo_min": 20, "atraso_max_dias": 3, **(pc.get("automacao") or {})}
    agora = datetime.now()
    alvo = None
    inicio = str(c.get("inicio") or "")  # nada antes desta data (AAAA-MM-DD) entra na fila
    # vídeo nunca publicado só sai até atraso_novos_dias depois do seu dia (padrão 0: os 3 posts do dia,
    # sem enxurrada de atrasados — pedido de 14/12/2026); um que já saiu em alguma rede completa as outras
    novos_dias = int(c.get("atraso_novos_dias", 0))
    for k in range(int(c["atraso_max_dias"]), -1, -1):
        d = agora.date() - timedelta(days=k)
        if inicio and d.isoformat() < inicio:
            continue
        for p in posts_do_dia(d):
            if datetime.combine(d, hora(c["horarios"][min(p.ordem - 1, len(c["horarios"]) - 1)])) > agora:
                break
            falta, saiu = _pendente(p.pasta, pub)
            if falta and (k <= novos_dias or saiu):
                alvo = p
                break
        if alvo:
            break
    arq = Path(pub["estado"])
    itens = json.loads(arq.read_text(encoding="utf-8"))["itens"] if arq.exists() else {}
    vezes = [datetime.fromisoformat(e["publicado_em"]) for e in itens.values() if e.get("publicado_em")]
    ultimo = max(vezes) if vezes else None
    if a.status:
        print(f"horários: {', '.join(c['horarios'])} · janela {c['janela'][0]}–{c['janela'][1]} · "
              f"intervalo {c['intervalo_min']} min · atrasados até {c['atraso_max_dias']} dia(s)")
        print(f"último post publicado: {ultimo:%d/%m %H:%M}" if ultimo else "nenhum post publicado ainda")
        print(f"próximo na fila: {alvo.data} post {alvo.ordem} ({alvo.slot}: {alvo.descricao()})" if alvo
              else "nada vencido na fila agora")
        return 0
    if not c["ativo"] or not alvo:
        return 0
    if not hora(c["janela"][0]) <= agora.time() <= hora(c["janela"][1]):
        log(f"{alvo.data} post {alvo.ordem} ({alvo.slot}) na fila, mas fora da janela")
        return 0
    if ultimo:
        falta = ultimo + timedelta(minutes=float(c["intervalo_min"])) - agora.astimezone()
        if falta.total_seconds() > 0:
            log(f"{alvo.data} post {alvo.ordem} ({alvo.slot}) na fila: intervalo, faltam {falta.seconds // 60 + 1} min")
            return 0
    trava = Path(extra.get("eq", str(_EQ))).parent / ".publicar.lock"
    with open(trava, "a") as f:  # a mesma trava do celular do phyjs: não renderiza à toa se ele estiver ocupado
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f, fcntl.LOCK_UN)
        except BlockingIOError:
            log(f"{alvo.data} post {alvo.ordem} ({alvo.slot}) na fila: o celular está ocupado")
            return 0
    # temperatura do PC / descanso do celular (eqpost/termico.py, 13/12/2026; 75 = pausa)
    eq = extra.get("eq", str(_EQ))
    pausa = subprocess.run([eq, "termico", "pode"], capture_output=True, text=True)
    if pausa.returncode == 75:
        log(f"{alvo.data} post {alvo.ordem} ({alvo.slot}) na fila: {pausa.stdout.strip()}")
        return 0
    log(f"→ publicar {alvo.data} post {alvo.ordem} ({alvo.slot}: {alvo.descricao()})")
    r = subprocess.call([sys.executable, "-m", "datapost", "publicar", "--data", alvo.data.isoformat(),
                         "--post", alvo.slot], cwd=RAIZ)
    if r == 75:
        log("⏸ publicação em pausa (temperatura/descanso do celular); continua na próxima rodada")
        return 0
    log(f"{'✔' if r == 0 else '✖'} publicar terminou com código {r}")
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="datapost", description="Infodata videos for Reels, TikTok, Kwai, Shorts and X "
                                 "from the OpenDataset & Geo APIs (reinanbr.com/labs).")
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
    sa = sub.add_parser("auto", help="render today's posts from the built-in weekly rotation")
    sa.add_argument("--date", help="YYYY-MM-DD (default: today)")
    sa.add_argument("--count", type=int, default=1)
    _common(sa)
    sa.set_defaults(fn=cmd_auto)
    for nome, ajuda in (("hoje", "gera os 3 posts do dia (clima, geo, dados) em saida/"),
                        ("agenda", "mostra a agenda dos próximos dias"),
                        ("publicar", "renderiza o próximo post do dia (se preciso) e publica pelo celular")):
        sp = sub.add_parser(nome, help=ajuda)
        sp.add_argument("--config", help="datapost.yaml")
        sp.add_argument("--data", help="AAAA-MM-DD (padrão: hoje)")
        if nome == "agenda":
            sp.add_argument("--dias", type=int, default=7)
        else:
            sp.add_argument("--post", help="clima, geo, dados (ou 1, 2, 3)")
        if nome == "hoje":
            sp.add_argument("--forcar", action="store_true", help="refaz mesmo se já existir")
        if nome == "publicar":
            for f in ("ensaio", "diagnostico", "contas", "inspecionar", "refazer-erros", "ignorar-vpn"):
                sp.add_argument(f"--{f}", action="store_true")
            sp.add_argument("--redes")
            sp.add_argument("--serial")
        sp.set_defaults(fn={"hoje": cmd_hoje, "agenda": cmd_agenda, "publicar": cmd_publicar}[nome])
    sp = sub.add_parser("piloto", help="piloto automático: publica o post vencido mais antigo (timer do systemd)")
    sp.add_argument("--status", action="store_true", help="só mostra o que vai fazer")
    sp.set_defaults(fn=cmd_piloto)
    sc = sub.add_parser("check", help="ping every API the templates use")
    _common(sc)
    sc.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    if getattr(a, "force_preview", False):
        a.preview = True
    return a.fn(a)
