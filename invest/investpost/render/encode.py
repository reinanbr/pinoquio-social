"""Frame rendering (optionally multi-process) piped straight into ffmpeg."""
from __future__ import annotations

import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .canvas import Canvas
from .story import Layout, Story
from .text import FontBook, TextRenderer
from .theme import Theme


@dataclass
class RenderJob:
    story: Story
    layout: Layout
    theme: Theme
    fps: int = 30
    font_sans: str | None = None
    font_mono: str | None = None


_JOB: RenderJob | None = None
_CANVAS: Canvas | None = None


def _canvas() -> Canvas:
    global _CANVAS
    if _CANVAS is None:
        j = _JOB
        _CANVAS = Canvas(j.layout.W, j.layout.H, j.theme, TextRenderer(FontBook(j.font_sans, j.font_mono)))
    return _CANVAS


def _render(i: int) -> bytes:
    cv = _canvas()
    _JOB.story.draw(cv, _JOB.layout, i / _JOB.fps)
    return cv.frame_bytes()


def render_still(job: RenderJob, t: float) -> Image.Image:
    global _JOB, _CANVAS
    _JOB, _CANVAS = job, None
    cv = _canvas()
    job.story.draw(cv, job.layout, t)
    return cv.to_pil()


def contact_sheet(job: RenderJob, times: list[float], cols: int = 4, thumb_w: int = 360) -> Image.Image:
    frames = [render_still(job, t) for t in times]
    sc = thumb_w / frames[0].width
    tw, th = thumb_w, int(frames[0].height * sc)
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8), (20, 20, 24))
    for k, f in enumerate(frames):
        r, c = divmod(k, cols)
        sheet.paste(f.resize((tw, th), Image.LANCZOS), (8 + c * (tw + 8), 8 + r * (th + 8)))
    return sheet


def ffmpeg_bin() -> str:
    b = shutil.which("ffmpeg")
    if not b:
        raise RuntimeError("ffmpeg not found on PATH — install it (https://ffmpeg.org) and retry")
    return b


VAAPI_DEVICE = "/dev/dri/renderD128"
_VAAPI_OK: bool | None = None


def vaapi_available() -> bool:
    """True if h264_vaapi can actually encode on this machine (probed once)."""
    global _VAAPI_OK
    if _VAAPI_OK is None:
        _VAAPI_OK = False
        if os.path.exists(VAAPI_DEVICE):
            try:
                r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-vaapi_device", VAAPI_DEVICE,
                                    "-f", "lavfi", "-i", "color=black:s=256x256:d=0.2", "-vf", "format=nv12,hwupload",
                                    "-c:v", "h264_vaapi", "-f", "null", "-"], capture_output=True, timeout=30)
                _VAAPI_OK = r.returncode == 0
            except Exception:
                _VAAPI_OK = False
    return _VAAPI_OK


def encode(job: RenderJob, out: Path, audio: Path | None = None, workers: int = 0, crf: int = 18,
           preset: str = "veryfast", encoder: str = "auto", log=print) -> Path:
    """encoder: auto (VAAPI if it works, else libx264) | vaapi | x264."""
    global _JOB, _CANVAS
    W, H, fps = job.layout.W, job.layout.H, job.fps
    dur = job.story.duration
    n = int(round(dur * fps))
    out.parent.mkdir(parents=True, exist_ok=True)
    use_vaapi = encoder == "vaapi" or (encoder == "auto" and vaapi_available())
    cmd = [ffmpeg_bin(), "-y", "-loglevel", "error"]
    if use_vaapi:
        cmd += ["-vaapi_device", VAAPI_DEVICE]
    cmd += ["-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-map", "0:v", "-map", "1:a"]
    if use_vaapi:
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=nv12,hwupload",
                "-c:v", "h264_vaapi", "-rc_mode", "CQP", "-qp", str(max(16, crf + 2)), "-profile:v", "high"]
    else:
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high",
                "-level:v", "4.1" if W * H <= 2_088_960 else "5.1", "-maxrate", "14M", "-bufsize", "28M"]
    cmd += ["-g", str(fps * 2),
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-t", f"{n / fps:.3f}", "-movflags", "+faststart", str(out)]
    log(f"    encoder: {'h264_vaapi (GPU)' if use_vaapi else 'libx264 ' + preset}")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    _JOB, _CANVAS = job, None
    if workers <= 0:
        workers = os.cpu_count() or 1
    use_pool = workers > 1 and sys.platform.startswith("linux")
    t0 = time.time()
    step = max(1, n // 10)
    try:
        if use_pool:
            ctx = mp.get_context("fork")
            with ctx.Pool(workers) as pool:
                for i, frame in enumerate(pool.imap(_render, range(n), chunksize=4)):
                    proc.stdin.write(frame)
                    if i % step == 0:
                        log(f"    {out.name}: {100 * i // n:3d}%")
        else:
            for i in range(n):
                proc.stdin.write(_render(i))
                if i % step == 0:
                    log(f"    {out.name}: {100 * i // n:3d}%")
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {rc}")
    log(f"    {out.name}: done — {n} frames, {dur:.1f}s, rendered in {time.time() - t0:.1f}s")
    return out


def transcode(src: Path, dst: Path, width: int, height: int) -> Path:
    """Downscale an encoded master (e.g. 9x16 1080p -> 720x1280 for X)."""
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(src),
                    "-vf", f"scale={width}:{height}:flags=lanczos", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "19", "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", str(dst)], check=True)
    return dst
