"""Visual themes. The categorical order is the validated reference palette
(dataviz skill), dark steps checked against the midnight card surface #141b2b:
all adjacent CVD ΔE >= 10.1, normal-vision ΔE >= 21.1, contrast >= 3:1."""
from __future__ import annotations

from dataclasses import dataclass, field


def rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


@dataclass(frozen=True)
class Theme:
    name: str
    dark: bool
    bg_top: str
    bg_bottom: str
    glow: str
    surface: str          # card / chart surface
    stroke: str           # hairline ring (rgba-ish via alpha below)
    stroke_alpha: float
    ink: str              # primary text
    ink2: str             # secondary text: axis ticks, legend, subtitles
    ink3: str             # tertiary: footers
    grid: str
    axis: str
    accent: str           # UI accent (kicker, progress) — not a data color
    hot: str              # diverging warm pole
    cold: str             # diverging cool pole
    up: str = "#00a888"   # gain (always paired with ▲ and a + sign: CVD ΔE 7.8 vs down)
    down: str = "#eb6263" # loss (always paired with ▼ and a − sign)
    flat: str = "#9ba3b4"
    gold: str = "#d28e05"
    series: tuple[str, ...] = field(default_factory=tuple)
    # visual rotation (cli.THEME_ROTATION): corner halo, background drawing and font of each style
    glow_alpha: float = 0.16      # corner halo (0 = none; the halo is the typical "AI video" look)
    pattern: str = "none"         # none | caderno | giz | milimetrado | colunas | topografia
    font: str | None = None       # the style's own font (else the config font)

    def c(self, name: str) -> tuple[float, float, float]:
        return rgb(getattr(self, name))


MIDNIGHT = Theme(
    name="midnight", dark=True,
    bg_top="#0a0f1c", bg_bottom="#121a2d", glow="#338ced",
    surface="#141b2b", stroke="#ffffff", stroke_alpha=0.09,
    ink="#eef1f7", ink2="#9ba3b4", ink3="#667085",
    grid="#262e40", axis="#3b4458",
    accent="#5aa9f5", hot="#f0605a", cold="#4f9bf0",
    up="#00a888", down="#eb6263", flat="#9ba3b4", gold="#d28e05",
    series=("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"),
)

PAPER = Theme(
    name="paper", dark=False,
    bg_top="#f6f4ef", bg_bottom="#ffffff", glow="#257de0",
    surface="#ffffff", stroke="#0b0b0b", stroke_alpha=0.10,
    ink="#191919", ink2="#666666", ink3="#8a8a8a",
    grid="#e7e7e7", axis="#c2c2c2",
    accent="#257de0", hot="#dc3c3d", cold="#257de0",
    up="#008a6e", down="#dc3c3d", flat="#666666", gold="#b07800",
    series=("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"),
)

SERIF = "/usr/share/fonts/gnu-free/FreeSerif.otf"

JORNAL = Theme(
    name="jornal", dark=False,
    bg_top="#edeae2", bg_bottom="#f2efe8", glow="#c8102e",
    surface="#f8f6f0", stroke="#111111", stroke_alpha=0.16,
    ink="#111111", ink2="#555049", ink3="#7a756b",
    grid="#d6d1c5", axis="#b9b4a8",
    accent="#c8102e", hot="#c8102e", cold="#1f4e79",
    up="#1e6b3a", down="#b3122b", flat="#555049", gold="#9a6a00",
    series=("#1f4e79", "#c8102e", "#2e6b3f", "#b8860b", "#6b4e9b", "#111111", "#d2691e", "#4a7fa8"),
    glow_alpha=0.0, pattern="colunas", font=SERIF,
)

LOUSA = Theme(
    name="lousa", dark=True,
    bg_top="#1b3126", bg_bottom="#203a2d", glow="#f5f2e8",
    surface="#24402f", stroke="#f5f2e8", stroke_alpha=0.14,
    ink="#f5f2e8", ink2="#b4c6b9", ink3="#8a9e90",
    grid="#35513f", axis="#4d6b58",
    accent="#ffe38a", hot="#ff8a7a", cold="#8fd3f5",
    up="#9be38c", down="#ff8a7a", flat="#b4c6b9", gold="#ffe38a",
    series=("#8fd3f5", "#ffb36b", "#bdf08f", "#ffe38a", "#ff9da7", "#d9c2ff", "#7fe0c8", "#f5f2e8"),
    glow_alpha=0.0, pattern="giz",
)

CADERNO = Theme(
    name="caderno", dark=False,
    bg_top="#fbf7ee", bg_bottom="#fbf7ee", glow="#1d4ed8",
    surface="#fffdf8", stroke="#1e2430", stroke_alpha=0.12,
    ink="#1e2430", ink2="#5e6675", ink3="#868c98",
    grid="#dfe6f1", axis="#b9c6dc",
    accent="#1d4ed8", hot="#c2410c", cold="#1d4ed8",
    up="#0f7b55", down="#b3123b", flat="#5e6675", gold="#a16207",
    series=("#1d4ed8", "#c2410c", "#0f7b55", "#b3123b", "#a16207", "#6d28d9", "#0e7490", "#1e2430"),
    glow_alpha=0.0, pattern="caderno", font=SERIF,
)

PLANTA = Theme(
    name="planta", dark=True,
    bg_top="#0f3b69", bg_bottom="#11406f", glow="#d6e9ff",
    surface="#164877", stroke="#d6e9ff", stroke_alpha=0.22,
    ink="#f2f7ff", ink2="#b5cbe6", ink3="#87a3c6",
    grid="#2c5e92", axis="#4c7fb5",
    accent="#ffe066", hot="#ff9a76", cold="#9fe3ff",
    up="#9be8c8", down="#ff9a76", flat="#b5cbe6", gold="#ffe066",
    series=("#ffe066", "#9fe3ff", "#ff9a76", "#9be8c8", "#f2f7ff", "#ffb8d9", "#c8b6ff", "#ffc266"),
    glow_alpha=0.0, pattern="milimetrado",
)

CAFE = Theme(
    name="cafe", dark=True,
    bg_top="#2a1e17", bg_bottom="#2f221a", glow="#f2a65a",
    surface="#3a2b21", stroke="#f6ebdd", stroke_alpha=0.12,
    ink="#f6ebdd", ink2="#c9b6a0", ink3="#9a8571",
    grid="#4a3628", axis="#6a5240",
    accent="#f2a65a", hot="#e76f51", cold="#7fb8d9",
    up="#a8d5b0", down="#e76f51", flat="#c9b6a0", gold="#e9c46a",
    series=("#7fb8d9", "#f2a65a", "#a8d5b0", "#e9c46a", "#e76f51", "#c3a6e0", "#8fd1c0", "#f6ebdd"),
    glow_alpha=0.0, pattern="topografia",
)

from dataclasses import replace

# Colour-blind-safe variant: gains in blue instead of green (validated pair,
# CVD ΔE 20.7 against the down red, no warning band).
MIDNIGHT_CVD = replace(MIDNIGHT, name="midnight-cvd", up="#338ced")
PAPER_CVD = replace(PAPER, name="paper-cvd", up="#257de0")

THEMES = {t.name: t for t in (MIDNIGHT, PAPER, MIDNIGHT_CVD, PAPER_CVD, JORNAL, LOUSA, CADERNO, PLANTA, CAFE)}
