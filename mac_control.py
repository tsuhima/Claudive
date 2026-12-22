"""Local MCP server: lets Claude see and use this Mac (screenshot, click, type,
keys, scroll, open apps). Runs only on this computer, over stdio, started by
claude_voice.py. Needs Screen Recording and Accessibility for the app that
runs it (Terminal).

Coordinates are in the screenshot's pixels; they are converted to screen
points here, so Claude never has to think about Retina scaling.
"""

from __future__ import annotations

import io
import os
import subprocess
import tempfile
import time
from pathlib import Path

import Quartz
from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as PILImage

MAX_W = 1280
STOP_FILE = Path(__file__).resolve().parent / ".stop"
mcp = FastMCP("mac-control")
_scale = 1.0  # screen points per screenshot pixel, set by screenshot()


def _check_stop() -> None:
    if STOP_FILE.exists():
        raise RuntimeError("The user said stop. Do not take any more actions; reply briefly.")


def _screen_size() -> tuple[int, int]:
    b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    return int(b.size.width), int(b.size.height)


def _pt(x: float, y: float) -> tuple[float, float]:
    w, h = _screen_size()
    px, py = x * _scale, y * _scale
    if not (0 <= px <= w and 0 <= py <= h):
        raise ValueError(f"({x},{y}) is outside the last screenshot")
    return px, py


def _post(ev) -> None:
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def _mouse(kind, x, y, button=Quartz.kCGMouseButtonLeft, clicks=1):
    ev = Quartz.CGEventCreateMouseEvent(None, kind, (x, y), button)
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, clicks)
    _post(ev)


KEYS = {
    "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
    "escape": 53, "esc": 53, "left": 123, "right": 124, "down": 125, "up": 126,
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121, "forwarddelete": 117,
    **{c: k for c, k in zip("abcdefghijklmnopqrstuvwxyz",
                            [0, 11, 8, 2, 14, 3, 5, 4, 34, 38, 40, 37, 46, 45, 31, 35, 12, 15, 1, 17, 32, 9, 13, 7, 16, 6])},
    **{str(d): k for d, k in zip(range(10), [29, 18, 19, 20, 21, 23, 22, 26, 28, 25])},
    ",": 43, ".": 47, "/": 44, ";": 41, "'": 39, "[": 33, "]": 30, "-": 27, "=": 24, "`": 50,
}
MODS = {"cmd": Quartz.kCGEventFlagMaskCommand, "command": Quartz.kCGEventFlagMaskCommand,
        "ctrl": Quartz.kCGEventFlagMaskControl, "control": Quartz.kCGEventFlagMaskControl,
        "alt": Quartz.kCGEventFlagMaskAlternate, "option": Quartz.kCGEventFlagMaskAlternate,
        "shift": Quartz.kCGEventFlagMaskShift}


@mcp.tool()
def screenshot() -> Image:
    """See the whole screen now. Take one before acting and after each action
    to check what happened. Coordinates for click/scroll are in this image's pixels."""
    global _scale
    _check_stop()
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        subprocess.run(["screencapture", "-x", "-C", path], check=True)
        img = PILImage.open(path).convert("RGB")
    finally:
        os.unlink(path)
    w_pt, _ = _screen_size()
    target_w = min(MAX_W, w_pt)
    img = img.resize((target_w, round(img.height * target_w / img.width)))
    _scale = w_pt / target_w
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    return Image(data=buf.getvalue(), format="jpeg")


@mcp.tool()
def click(x: int, y: int, button: str = "left", count: int = 1) -> str:
    """Click at (x, y) in screenshot pixels. button: left or right. count: 2 for double-click."""
    _check_stop()
    px, py = _pt(x, y)
    if button == "right":
        down, up, b = Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGMouseButtonRight
    else:
        down, up, b = Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGMouseButtonLeft
    _mouse(Quartz.kCGEventMouseMoved, px, py)
    time.sleep(0.05)
    for i in range(1, max(1, min(count, 3)) + 1):
        _mouse(down, px, py, b, i)
        _mouse(up, px, py, b, i)
        time.sleep(0.05)
    time.sleep(0.15)
    return f"clicked {button} x{count} at ({x},{y})"


@mcp.tool()
def type_text(text: str) -> str:
    """Type text into the focused field (click the field first)."""
    _check_stop()
    for ch in text:
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(ev, len(ch.encode("utf-16-le")) // 2, ch)
            _post(ev)
        time.sleep(0.01)
    time.sleep(0.2)
    return f"typed {len(text)} characters"


@mcp.tool()
def press_key(combo: str) -> str:
    """Press a key or shortcut, e.g. 'return', 'escape', 'cmd+t', 'cmd+shift+4', 'down'."""
    _check_stop()
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    key = parts[-1]
    if key not in KEYS:
        raise ValueError(f"unknown key {key!r}")
    flags = 0
    for m in parts[:-1]:
        if m not in MODS:
            raise ValueError(f"unknown modifier {m!r}")
        flags |= MODS[m]
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, KEYS[key], down)
        Quartz.CGEventSetFlags(ev, flags)
        _post(ev)
    time.sleep(0.15)
    return f"pressed {combo}"


@mcp.tool()
def scroll(x: int, y: int, direction: str = "down", amount: int = 5) -> str:
    """Scroll at (x, y) in screenshot pixels. direction: up/down/left/right. amount: lines (1-30)."""
    _check_stop()
    px, py = _pt(x, y)
    _mouse(Quartz.kCGEventMouseMoved, px, py)
    n = max(1, min(amount, 30))
    dy = n if direction == "up" else -n if direction == "down" else 0
    dx = n if direction == "left" else -n if direction == "right" else 0
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 2, dy, dx)
    _post(ev)
    time.sleep(0.15)
    return f"scrolled {direction} {n}"


@mcp.tool()
def open_app(name: str) -> str:
    """Open (or bring forward) a Mac app by name, e.g. 'Notes', 'Safari', 'Calendar'."""
    _check_stop()
    r = subprocess.run(["open", "-a", name], capture_output=True, text=True)
    if r.returncode:
        raise ValueError(r.stderr.strip() or f"could not open {name}")
    time.sleep(0.6)
    return f"opened {name}"


@mcp.tool()
def open_url(url: str) -> str:
    """Open an https:// web address in the default browser."""
    _check_stop()
    if not url.startswith("https://"):
        raise ValueError("only https:// links")
    subprocess.run(["open", url], check=True)
    time.sleep(1.5)
    return f"opened {url}"


if __name__ == "__main__":
    mcp.run()
