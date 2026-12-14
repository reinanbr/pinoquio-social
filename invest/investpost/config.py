"""Configuration: defaults, overridden by investpost.yaml, overridden by CLI flags."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path

from .templates.base import Brand


@dataclass
class Config:
    brand: Brand = field(default_factory=Brand)
    theme: str = "midnight"             # midnight | paper | midnight-cvd | paper-cvd
    out_dir: str = "out"
    cache_dir: str = ".cache/investpost"
    fps: int = 30
    workers: int = 0                    # 0 = all CPU cores
    audio: str = "ambient"              # ambient | silent | path/to/track.mp3
    platforms: list[str] = field(default_factory=lambda: ["instagram", "tiktok", "kwai", "shorts", "x"])
    x_format: str = "1x1"               # 1x1 (square) or 9x16 (scaled to 720x1280)
    encoder: str = "auto"               # auto (VAAPI if available) | vaapi | x264
    font_sans: str | None = None
    font_mono: str | None = None
    crf: int = 18


def load_config(path: str | None = None) -> Config:
    cfg = Config()
    p = Path(path) if path else next((c for c in (Path("investpost.yaml"), Path("investpost.yml")) if c.exists()), None)
    if not p:
        return cfg
    import yaml
    raw = yaml.safe_load(p.read_text()) or {}
    brand = raw.pop("brand", {}) or {}
    brand_keys = {f.name for f in fields(cfg.brand)}
    for k, v in brand.items():
        if k in brand_keys:
            setattr(cfg.brand, k, v)
        else:
            print(f"warning: unknown brand key {k!r} in {p} (use 'site' and 'cta')")
    names = {f.name for f in fields(Config)}
    for k, v in raw.items():
        if k in names:
            setattr(cfg, k, v)
        else:
            print(f"warning: unknown config key {k!r} in {p}")
    return cfg
