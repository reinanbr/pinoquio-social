"""Smoke test: for every post in the next N days of the rotation, fetch data, draw
key frames in every format and check caption limits. No video encoding.

    python -m tests.smoke [--days 28] [--count 3]
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback
from datetime import date, timedelta

from investpost.cli import plan_for
from investpost.config import load_config
from investpost.pipeline import make_ctx
from investpost.publish.captions import build, x_length
from investpost.publish.platforms import PLATFORMS
from investpost.render.encode import RenderJob, render_still
from investpost.render.story import Layout
from investpost.templates import get


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--count", type=int, default=3)
    a = ap.parse_args()
    cfg = load_config()
    ctx = make_ctx(cfg, log=lambda s: None)
    jobs = []
    for k in range(a.days):
        for j in plan_for(date.today() + timedelta(days=k), a.count):
            if j not in jobs:
                jobs.append(j)
    print(f"{len(jobs)} distinct posts")
    fails = 0
    for tid, params in jobs:
        t0 = time.time()
        try:
            tpl = get(tid)
            p = tpl.resolve(params)
            data = tpl.fetch(ctx, p)
            for fmt in ("9x16", "1x1"):
                lay = Layout.for_format(fmt)
                st = tpl.story(data, ctx, lay)
                job = RenderJob(st, lay, ctx.theme, cfg.fps)
                times = [s0 + sc.duration * f for s0, sc in zip(st.starts(), st.scenes) for f in (0.5, 0.97)]
                for tt in times + [st.cover_time]:
                    render_still(job, tt)
            caps = build(tpl.caption(data, ctx), cfg.brand, list(PLATFORMS))
            problems = []
            if x_length(caps["x"]["caption"]) > 280:
                problems.append("X caption > 280")
            if len(caps["kwai"]["caption"]) > PLATFORMS["kwai"].caption_max:
                problems.append("Kwai caption too long")
            if len(caps["shorts"]["title"]) > 100:
                problems.append("Shorts title > 100")
            if "advice" not in caps["instagram"]["caption"].lower():
                problems.append("disclaimer missing")
            status = "ok" if not problems else "WARN " + "; ".join(problems)
            print(f"  {status:4s} {tid:16s} {params}  ({time.time() - t0:.1f}s, {st.duration:.1f}s video)")
        except Exception as e:
            fails += 1
            print(f"  FAIL {tid} {params}: {e}")
            traceback.print_exc(limit=3)
    print(f"{len(jobs) - fails}/{len(jobs)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
