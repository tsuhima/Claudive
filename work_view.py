"""Local MCP server for work mode: VIEW-ONLY access to the work computer.

The work machine is shown on this Mac by the "USB Crash Cart Adapter" app.
This server can only capture that one window; it has no click, type, key or
scroll tools, so Claude cannot change anything on the work machine.
"""

from __future__ import annotations

import io
import os
import subprocess
import tempfile
from pathlib import Path

import Quartz
from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as PILImage

APP_NAME = "USB Crash Cart Adapter"
MAX_W = 1366
STOP_FILE = Path(__file__).resolve().parent / ".stop"
mcp = FastMCP("work-view")
_last: PILImage.Image | None = None  # full-resolution capture behind the last look


def _check_stop() -> None:
    if STOP_FILE.exists():
        raise RuntimeError("The user said stop. Do not take any more actions; reply briefly.")


def _window_id() -> int:
    infos = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID)
    best, best_area = None, 0
    for w in infos or []:
        if w.get("kCGWindowOwnerName") != APP_NAME or w.get("kCGWindowLayer", 1) != 0:
            continue
        b = w.get("kCGWindowBounds", {})
        area = b.get("Width", 0) * b.get("Height", 0)
        if area > best_area:
            best, best_area = w["kCGWindowNumber"], area
    if best is None:
        raise RuntimeError(f"The {APP_NAME} window is not open. Ask the user to open it.")
    return int(best)


def _capture() -> PILImage.Image:
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        r = subprocess.run(["screencapture", "-x", "-o", "-l", str(_window_id()), path], capture_output=True)
        if r.returncode:
            raise RuntimeError(f"The {APP_NAME} window is minimized or hidden, so it can't be seen. "
                               "Ask the user to bring it back on screen (not minimized).")
        return PILImage.open(path).convert("RGB")
    finally:
        os.unlink(path)


def _encode(img: PILImage.Image) -> Image:
    if img.width > MAX_W:
        img = img.resize((MAX_W, round(img.height * MAX_W / img.width)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return Image(data=buf.getvalue(), format="jpeg")


@mcp.tool()
def look() -> Image:
    """See the work computer's screen right now (view only). Coordinates for
    zoom are fractions 0-1 of this image's width and height."""
    global _last
    _check_stop()
    _last = _capture()
    return _encode(_last)


@mcp.tool()
def zoom(left: float, top: float, right: float, bottom: float) -> Image:
    """Read small text: a sharper view of part of the last look(). Give the
    region as fractions 0-1 of the image, e.g. top half = 0, 0, 1, 0.5."""
    _check_stop()
    img = _last or _capture()
    w, h = img.size
    box = (int(max(0, left) * w), int(max(0, top) * h), int(min(1, right) * w), int(min(1, bottom) * h))
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("empty region")
    return _encode(img.crop(box))


@mcp.tool()
def watch(seconds: float = 8) -> Image:
    """Wait for the work screen to change and then settle (after a scroll or
    click, or while something loads), up to `seconds`; returns the settled
    screen. Use instead of guessing how long to wait."""
    import time
    import numpy as np
    global _last
    _check_stop()
    def thumb(img):
        return np.asarray(img.convert("L").resize((96, 64)), dtype=np.int16)
    start = time.time()
    base = thumb(_capture())
    changed, prev, still = False, base, 0
    img = None
    while time.time() - start < min(max(seconds, 1), 30):
        time.sleep(0.4)
        _check_stop()
        img = _capture()
        t = thumb(img)
        if not changed and np.abs(t - base).mean() > 1.5:
            changed = True
        if changed:
            still = still + 1 if np.abs(t - prev).mean() < 1.0 else 0
            if still >= 2:
                break
        prev = t
    _last = img or _capture()
    return _encode(_last)


if __name__ == "__main__":
    mcp.run()
