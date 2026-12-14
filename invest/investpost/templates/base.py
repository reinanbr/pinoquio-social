"""Template contract: fetch data once, then build a Story per output format."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from ..data import Apis
from ..render.story import Layout, Story
from ..render.theme import Theme

DISCLAIMER = "Educational content, not financial advice. Do your own research."


@dataclass
class Param:
    default: Any
    help: str
    type: Callable = str
    choices: list | None = None


@dataclass
class Caption:
    title: str                 # short headline (Shorts title, X first line)
    hook: str                  # first line of every caption
    facts: list[str]           # supporting lines, most important first
    hashtags: list[str]        # without '#', most relevant first
    source: str                # "Data: Yahoo Finance"
    emoji: str = ""
    disclaimer: str = DISCLAIMER


@dataclass
class Brand:
    site: str = "invest.reinanbr.com"      # shown on every frame and referenced in captions
    cta: str = "Follow for daily market data"

    @property
    def label(self) -> str:
        """The site as shown on screen: no scheme, no trailing slash."""
        return re.sub(r"^https?://", "", self.site.strip()).rstrip("/")

    @property
    def url(self) -> str:
        """Clickable form for YouTube descriptions and X posts."""
        return f"https://{self.label}" if self.label else ""


@dataclass
class Ctx:
    apis: Apis
    brand: Brand
    theme: Theme
    log: Callable[[str], None] = print


@dataclass
class Template:
    id: str = ""
    name: str = ""
    category: str = ""
    description: str = ""
    params: dict[str, Param] = field(default_factory=dict)
    audio_mood: str = "calm"

    def resolve(self, given: dict[str, str]) -> dict[str, Any]:
        out = {}
        for k, p in self.params.items():
            v = given.get(k, p.default)
            if v is not None and not isinstance(v, p.type) and p.type is not str:
                v = p.type(v)
            if p.choices and v not in p.choices:
                raise ValueError(f"{self.id}: {k} must be one of {p.choices}, got {v!r}")
            out[k] = v
        unknown = set(given) - set(self.params)
        if unknown:
            raise ValueError(f"{self.id}: unknown parameter(s) {sorted(unknown)}; valid: {sorted(self.params)}")
        return out

    def fetch(self, ctx: Ctx, p: dict) -> dict:
        raise NotImplementedError

    def story(self, data: dict, ctx: Ctx, lay: Layout) -> Story:
        raise NotImplementedError

    def caption(self, data: dict, ctx: Ctx) -> Caption:
        raise NotImplementedError

    def slug(self, data: dict, p: dict) -> str:
        return self.id
