"""Legendas em português para cada rede, a partir de um Caption."""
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


def _fit(parts_fixed_head: str, facts: list[str], tail: str, limit: int, measure=len, sep="\n") -> str:
    keep = list(facts)
    while True:
        body = sep.join(keep)
        text = "\n\n".join(p for p in (parts_fixed_head, body, tail) if p)
        if measure(text) <= limit or not keep:
            break
        keep.pop()
    if measure(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def build(c: Caption, brand: Brand, platforms: list[str]) -> dict[str, dict]:
    """Every caption points to the brand site (no @handle); the data source line stays for attribution."""
    out: dict[str, dict] = {}
    head = f"{c.emoji} {c.hook}".strip()
    site, url = brand.mark, brand.url
    more = f"Mais histórias com dados: {site}" if site else ""
    for key in platforms:
        p = PLATFORMS[key]
        if key == "instagram":
            facts = [f"• {f}" for f in c.facts]
            tail = "\n\n".join(s for s in ("\n".join(s for s in (more, brand.cta) if s), c.source,
                                            _tags(c.hashtags, p.hashtags)) if s)
            out[key] = {"caption": _fit(head, facts, tail, p.caption_max)}
        elif key == "tiktok":
            tail = "\n".join(s for s in (f"{c.source} · {brand.cta}", more, _tags(c.hashtags, p.hashtags)) if s)
            out[key] = {"caption": _fit(head, c.facts[:3], tail, p.caption_max)}
        elif key == "kwai":
            tail = " ".join(s for s in (site, _tags(c.hashtags, p.hashtags)) if s)
            out[key] = {"caption": _fit(head, c.facts[:1], tail, p.caption_max, sep=" ")}
        elif key == "shorts":
            title = f"{c.title} #Shorts"
            if len(title) > 100:
                title = c.title[: 100 - len(" #Shorts") - 1].rstrip() + "… #Shorts"
            tail = "\n\n".join(s for s in (c.source, f"Mais histórias com dados: {url}" if url else "", brand.cta,
                                            f"{_tags(c.hashtags, 3)} #Shorts") if s)
            out[key] = {"title": title, "description": _fit(head, c.facts, tail, p.caption_max)}
        elif key == "x":
            tail = "\n".join(s for s in (c.source, f"Mais: {url}" if url else "", _tags(c.hashtags, p.hashtags)) if s)
            out[key] = {"caption": _fit(head, c.facts[:2], tail, p.caption_max, measure=x_length)}
    return out


def as_text(platform: str, cap: dict) -> str:
    if platform == "shorts":
        return f"TÍTULO:\n{cap['title']}\n\nDESCRIÇÃO:\n{cap['description']}\n"
    return cap["caption"] + "\n"
