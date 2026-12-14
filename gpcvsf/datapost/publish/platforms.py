"""Per-platform delivery specs. Videos here run ~15-25 s, well inside every
platform's duration limit; the numbers matter for captions and file format."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Platform:
    key: str
    name: str
    format: str            # which rendered master it uses
    size: tuple[int, int]  # delivered resolution
    caption_max: int       # characters
    hashtags: int          # how many tags to use (not the hard cap)
    notes: str


PLATFORMS: dict[str, Platform] = {
    "instagram": Platform("instagram", "Instagram Reels", "9x16", (1080, 1920), 2200, 5,
                          "Reels 9:16, H.264/AAC MP4. Keep text out of the bottom ~20% (caption overlay)."),
    "tiktok": Platform("tiktok", "TikTok", "9x16", (1080, 1920), 2200, 5,
                       "9:16 MP4. Right-side buttons and bottom caption cover parts of the frame."),
    "kwai": Platform("kwai", "Kwai", "9x16", (1080, 1920), 300, 4,
                     "9:16 MP4. Short caption; Kwai favours 3-4 tags."),
    "shorts": Platform("shorts", "YouTube Shorts", "9x16", (1080, 1920), 5000, 3,
                       "9:16 MP4 up to 3 min. Title max 100 chars; #Shorts helps classification."),
    "x": Platform("x", "X (Twitter)", "1x1", (1080, 1080), 280, 2,
                  "Square 1:1 plays large in the timeline; 280-char post (links count as 23)."),
}

# X's documented upload maximum is 1920x1200 / 1200x1900, so a 9:16 X version
# is scaled to 720x1280 rather than sent at 1080x1920.
X_VERTICAL_SIZE = (720, 1280)
