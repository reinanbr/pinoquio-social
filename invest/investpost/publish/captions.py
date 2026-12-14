"""Platform-specific English captions from one Caption spec."""
from __future__ import annotations

import re
import unicodedata

from ..templates.base import Brand, Caption
from .platforms import PLATFORMS


def _tags(tags: list[str], n: int) -> str:
    seen, out = set(), []
    for t in tags:
        t = re.sub(r"[^\w]", "", t)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append("#" + t)
        if len(out) >= n:
            break
    return " ".join(out)


def x_length(s: str) -> int:
    """Approximate X weighted length: URLs = 23, wide chars / emoji = 2."""
    s2 = re.sub(r"https?://\S+", "x" * 23, s)
    n = 0
    for ch in s2:
        if ord(ch) > 0x2FFF or unicodedata.east_asian_width(ch) in ("W", "F"):
            n += 2
        else:
            n += 1
    return n


def _fit(head: str, facts: list[str], tail: str, limit: int, measure=len, sep="\n") -> str:
    """Add facts in priority order, skipping any that would overflow, so a long fact
    doesn't crowd out a short one after it; the tail (source, disclaimer, tags) is never cut."""
    def compose(keep: list[str]) -> str:
        return "\n\n".join(p for p in (head, sep.join(keep), tail) if p)

    keep: list[str] = []
    for f in facts:
        if measure(compose(keep + [f])) <= limit:
            keep.append(f)
    text = compose(keep)
    if measure(text) > limit:
        room = limit - measure(tail) - 3
        text = head[: max(0, room)].rstrip() + "…\n\n" + tail
    return text


def build(c: Caption, brand: Brand, platforms: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    head = f"{c.emoji} {c.hook}".strip()
    site_line = f"\n🌐 {brand.label}" if brand.label else ""
    for key in platforms:
        p = PLATFORMS[key]
        if key == "instagram":
            facts = [f"• {f}" for f in c.facts]
            tail = (f"{brand.cta}{site_line}\n\n{c.source}\n⚠️ {c.disclaimer}\n\n"
                    f"{_tags(c.hashtags, p.hashtags)}")
            out[key] = {"caption": _fit(head, facts, tail, p.caption_max)}
        elif key == "tiktok":
            tail = f"{c.source} · Not financial advice\n{brand.cta}{site_line}\n{_tags(c.hashtags, p.hashtags)}"
            out[key] = {"caption": _fit(head, c.facts[:3], tail, p.caption_max)}
        elif key == "kwai":
            site = f"{brand.label} · " if brand.label else ""
            tail = f"{site}Not financial advice. {_tags(c.hashtags, p.hashtags)}"
            out[key] = {"caption": _fit(head, c.facts[:1], tail, p.caption_max, sep=" ")}
        elif key == "shorts":
            title = f"{c.title} #Shorts"
            if len(title) > 100:
                title = c.title[: 100 - len(" #Shorts") - 1].rstrip() + "… #Shorts"
            link = f"\n{brand.url}" if brand.url else ""
            desc = _fit(head, c.facts, f"{c.source}\n{c.disclaimer}\n\n"
                        f"{brand.cta}{link}\n\n{_tags(c.hashtags, 3)} #Shorts", p.caption_max)
            out[key] = {"title": title, "description": desc}
        elif key == "x":
            link = f"\n{brand.url}" if brand.url else ""
            tail = f"{c.source} · NFA{link} {_tags(c.hashtags, p.hashtags)}".strip()
            out[key] = {"caption": _fit(head, c.facts[:2], tail, p.caption_max, measure=x_length)}
    return out


def as_text(platform: str, cap: dict) -> str:
    if platform == "shorts":
        return f"TITLE:\n{cap['title']}\n\nDESCRIPTION:\n{cap['description']}\n"
    return cap["caption"] + "\n"
