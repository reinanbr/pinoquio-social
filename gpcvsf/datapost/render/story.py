"""Formats, safe-area layout, scenes and the story timeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .anim import ease_in_out, ease_out, prog
from .canvas import Canvas

# Output sizes. 9x16 is shared by Reels, TikTok, Kwai and Shorts; X gets 1x1.
FORMATS: dict[str, tuple[int, int]] = {
    "9x16": (1080, 1920),
    "1x1": (1080, 1080),
    "4x5": (1080, 1350),
    "16x9": (1920, 1080),
}

# Safe areas keep text clear of each app's overlay UI (top tabs, right-side
# action buttons, bottom caption/username block on TikTok / Reels / Shorts).
# 9x16: a coluna de botões da direita começa em x≈875 (81 % da largura, medido no Kwai, que ainda
# amplia o vídeo) e o Kwai corta ~6 % de cada lado. Conteúdo em x 84..870 (13/12/2026); o
# verificador do eqpost (publicacao.verificacao) reprova o que entrar nessas faixas.
SAFE: dict[str, dict[str, int]] = {
    "9x16": dict(top=230, bottom=400, left=84, right=210),
    "1x1": dict(top=70, bottom=62, left=70, right=70),
    "4x5": dict(top=80, bottom=80, left=76, right=76),
    "16x9": dict(top=64, bottom=64, left=96, right=96),
}


@dataclass
class Layout:
    fmt: str
    W: int
    H: int
    top: int
    bottom: int
    left: int
    right: int

    @classmethod
    def for_format(cls, fmt: str) -> "Layout":
        W, H = FORMATS[fmt]
        return cls(fmt, W, H, **SAFE[fmt])

    @property
    def u(self) -> float:
        return min(self.W, self.H) / 1080.0

    @property
    def x0(self) -> float:
        return self.left

    @property
    def x1(self) -> float:
        return self.W - self.right

    @property
    def y0(self) -> float:
        return self.top

    @property
    def y1(self) -> float:
        return self.H - self.bottom

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def tall(self) -> bool:
        return self.H / self.W > 1.4

    @property
    def wide(self) -> bool:
        return self.W / self.H > 1.4

    @property
    def body(self) -> tuple[float, float, float, float]:
        """Content box below the brand row and above the footer."""
        u = self.u
        top = self.y0 + 78 * u
        bottom = self.y1 - 58 * u
        return (self.x0, top, self.w, bottom - top)


SceneFn = Callable[[Canvas, Layout, float, float], None]


@dataclass
class Scene:
    duration: float
    draw: SceneFn
    name: str = ""


def enter(t: float, start: float, a: float = 1.0, dur: float = 0.45, dist: float = 36.0):
    """Entrance helper -> (alpha, y-offset) for an element appearing at `start`."""
    p = prog(t, start, dur, ease_out)
    return a * p, (1 - p) * dist


@dataclass
class Chrome:
    mark: str = ""                 # brand site, e.g. data.reinanbr.com
    category: str = ""
    source: str = ""
    show_progress: bool = True

    def draw(self, cv: Canvas, lay: Layout, T: float, story: "Story") -> None:
        u = lay.u
        th = cv.theme
        # story-style progress segments
        if self.show_progress and story.scenes:
            n = len(story.scenes)
            gap = 10 * u
            seg_w = (lay.w - gap * (n - 1)) / n
            y = lay.y0 - 34 * u
            acc = 0.0
            for sc in story.scenes:
                x = lay.x0 + (seg_w + gap) * story.scenes.index(sc)
                cv.rrect(x, y, seg_w, 6 * u, 3 * u, fill="ink", alpha=0.16)
                f = min(1.0, max(0.0, (T - acc) / sc.duration))
                if f > 0:
                    cv.rrect(x, y, seg_w * f, 6 * u, 3 * u, fill="ink", alpha=0.85)
                acc += sc.duration
        # brand row
        yb = lay.y0 + 22 * u
        if self.mark:
            cv.circle(lay.x0 + 9 * u, yb, 8 * u, fill="accent")
            cv.text(lay.x0 + 28 * u, yb, self.mark, 30 * u, 650, "ink", 0.92, anchor="lm")
        if self.category:
            size = 21 * u
            label = self.category.upper()
            w = cv.measure(label, size, 750) + 2 * size * 0.75
            h = size * 1.75
            x = lay.x1 - w
            cv.rrect(x, yb - h / 2, w, h, h / 2, fill="accent", alpha=0.16,
                     stroke="accent", lw=2 * u, stroke_alpha=0.55)
            cv.text(x + w / 2, yb, label, size, 750, "accent", 1.0, anchor="mm")
        # footer: source attribution (required by most open-data licences)
        if self.source:
            cv.text(lay.x0, lay.y1, self.source, 22 * u, 500, "ink3", 1.0, anchor="lb", max_w=lay.w)


@dataclass
class Story:
    scenes: list[Scene]
    chrome: Chrome = field(default_factory=Chrome)
    xfade: float = 0.3
    cover_time: float = 1.6   # frame used for the thumbnail / cover

    @property
    def duration(self) -> float:
        return sum(s.duration for s in self.scenes)

    def starts(self) -> list[float]:
        out, acc = [], 0.0
        for s in self.scenes:
            out.append(acc)
            acc += s.duration
        return out

    def draw(self, cv: Canvas, lay: Layout, T: float) -> None:
        cv.begin()
        xf = self.xfade
        n = len(self.scenes)
        for i, (sc, s0) in enumerate(zip(self.scenes, self.starts())):
            lead = xf if i > 0 else 0.0
            t = T - s0
            if t < -lead or (t > sc.duration and i < n - 1) or (i == n - 1 and t > sc.duration + 1):
                continue
            a = 1.0
            if i > 0 and t < 0:
                a = ease_in_out((t + xf) / xf)
            if i < n - 1 and t > sc.duration - xf:
                a *= ease_in_out((sc.duration - t) / xf)
            if a <= 0.001:
                continue
            cv.ctx.save()
            sc.draw(cv, lay, t, a)
            cv.ctx.restore()
        self.chrome.draw(cv, lay, T, self)
