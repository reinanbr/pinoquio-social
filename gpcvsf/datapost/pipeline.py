"""End-to-end: template + params -> videos, covers, captions and a manifest."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .api import Apis, Client
from .config import Config
from .publish.captions import as_text, build
from .publish.platforms import PLATFORMS, X_VERTICAL_SIZE
from .render.audio import prepare_audio
from .render.encode import RenderJob, contact_sheet, encode, render_still, transcode
from .render.story import Layout
from .render.theme import THEMES
from .templates import get
from .templates.base import Ctx
from .util import Units


def make_ctx(cfg: Config, refresh: bool = False, offline: bool = False, verbose: bool = False, log=print) -> Ctx:
    client = Client(cfg.api_base, cfg.cache_dir, refresh=refresh, offline=offline, verbose=verbose)
    return Ctx(Apis(client), Units(cfg.units), cfg.brand, THEMES[cfg.theme], log)


def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return None
    if isinstance(o, datetime):
        return o.isoformat()
    return o


def make_post(template_id: str, params: dict, cfg: Config, *, platforms: list[str] | None = None,
              formats: list[str] | None = None, preview: bool = False, ctx: Ctx | None = None,
              log=print, out: Path | None = None, trilha: Path | None = None) -> Path:
    """out: pasta fixa (senão out_dir/<data UTC>_<slug>); trilha: faixa de música — o trecho
    é escolhido para terminar num fim de frase (datapost.trilha) e o crédito vai no post.json."""
    ctx = ctx or make_ctx(cfg, log=log)
    tpl = get(template_id)
    p = tpl.resolve(params)
    platforms = platforms or cfg.platforms
    unknown = [k for k in platforms if k not in PLATFORMS]
    if unknown:
        raise ValueError(f"unknown platform(s) {unknown}; choose from {list(PLATFORMS)}")

    log(f"▶ {tpl.id} {p}")
    log("  fetching data…")
    data = tpl.fetch(ctx, p)
    slug = tpl.slug(data, p)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = Path(out) if out else Path(cfg.out_dir) / f"{stamp}_{slug}"
    musica = None
    out.mkdir(parents=True, exist_ok=True)

    need = []
    for k in platforms:
        f = PLATFORMS[k].format if k != "x" else ("9x16" if cfg.x_format == "9x16" else "1x1")
        if f not in need:
            need.append(f)
    for f in formats or []:
        if f not in need:
            need.append(f)

    files: dict[str, str] = {}
    duration = 0.0
    audio_path = None
    for fmt in need:
        lay = Layout.for_format(fmt)
        story = tpl.story(data, ctx, lay)
        duration = story.duration
        job = RenderJob(story, lay, ctx.theme, cfg.fps, cfg.font_sans or ctx.theme.font, cfg.font_mono)
        if preview:
            n = 8
            times = [story.duration * (k + 0.5) / n for k in range(n)]
            times[0] = story.cover_time
            sheet = contact_sheet(job, times, cols=4, thumb_w=360 if lay.tall else 420)
            sheet.save(out / f"preview_{fmt}.png")
            log(f"  preview → {out / f'preview_{fmt}.png'}")
            continue
        if audio_path is None and trilha:
            from .trilha import credito, inicio_trecho
            inicio = inicio_trecho(trilha, duration, Path(cfg.cache_dir))
            audio_path = prepare_audio(str(trilha), duration, out / ".work", start=inicio)
            musica = {**credito(trilha), "arquivo": trilha.name, "inicio": inicio}
            log(f"  trilha: {trilha.name} a partir de {inicio:.1f}s")
        if audio_path is None:
            audio_path = prepare_audio(cfg.audio, duration, out / ".work", tpl.audio_mood)
        video = out / f"{slug}_{fmt}.mp4"
        log(f"  rendering {fmt} ({lay.W}x{lay.H}, {duration:.1f}s)…")
        encode(job, video, audio_path, workers=cfg.workers, crf=cfg.crf, log=log)
        files[fmt] = video.name
        render_still(job, story.cover_time).save(out / f"cover_{fmt}.jpg", quality=92)
        files[f"cover_{fmt}"] = f"cover_{fmt}.jpg"

    if preview:
        return out

    if "x" in platforms and cfg.x_format == "9x16":
        xv = out / f"{slug}_x720x1280.mp4"
        transcode(out / files["9x16"], xv, *X_VERTICAL_SIZE)
        files["x_vertical"] = xv.name

    caps = build(tpl.caption(data, ctx), ctx.brand, platforms)
    (out / "captions").mkdir(exist_ok=True)
    rows = []
    for k in platforms:
        (out / "captions" / f"{k}.txt").write_text(as_text(k, caps[k]), encoding="utf-8")
        if k == "x":
            vid = files.get("x_vertical") or files.get("1x1") or files.get("9x16")
        else:
            vid = files[PLATFORMS[k].format]
        rows.append((PLATFORMS[k].name, vid, f"captions/{k}.txt", PLATFORMS[k].notes))
    manifest = {
        "template": tpl.id, "params": p, "slug": slug,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duration_s": round(duration, 2), "theme": cfg.theme, "units": cfg.units,
        "files": files, "platforms": {r[0]: {"video": r[1], "caption": r[2]} for r in rows},
        "captions": caps, "data": _jsonable(data), "trilha": musica,
    }
    (out / "post.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# Upload checklist", "", f"Template: `{tpl.id}` · {duration:.1f}s · created {manifest['created_at']}", "",
             "| Platform | Video | Caption | Notes |", "|---|---|---|---|"]
    lines += [f"| {a} | `{b}` | `{c}` | {d} |" for a, b, c, d in rows]
    (out / "UPLOAD.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    shutil.rmtree(out / ".work", ignore_errors=True)
    log(f"✔ {out}")
    return out
