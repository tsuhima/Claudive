"""On-screen captions for Claude Voice, like Skydive's floating panel.

A small dark panel at the bottom of the screen that shows whether Claude is
listening, thinking or speaking, and types out Claude's reply
as it arrives. It floats above other windows on every Space, lets clicks pass
through, never takes keyboard focus, and is left out of screenshots.

Started by claude_voice.py; reads one JSON event per line on stdin:
  {"kind": "status", "text": "Listening"}
  {"kind": "you"}                       new question: clears the old reply
  {"kind": "claude", "text": "..."}    appended to the reply, typed out
  {"kind": "hide"} / {"kind": "show"}
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time

import AppKit
from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory, NSBackingStoreBuffered,
                    NSColor, NSFont, NSMakeRect, NSPanel, NSScreen, NSTextField)
from PyObjCTools import AppHelper

W, H = 860, 96          # width; starting (smallest) height
PAD_TOP = 44             # room for the status line
MAX_H_FRACTION = 0.55    # grows up to this much of the screen height
TYPE_DELAY = 0.012  # seconds per character: fast, but visibly typing


def label(frame, size, color, bold=False):
    f = NSTextField.alloc().initWithFrame_(frame)
    f.setEditable_(False)
    f.setSelectable_(False)
    f.setBezeled_(False)
    f.setDrawsBackground_(False)
    f.setTextColor_(color)
    f.setFont_(NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size))
    f.cell().setWraps_(True)
    f.cell().setLineBreakMode_(AppKit.NSLineBreakByWordWrapping)
    return f


class Panel:
    def __init__(self):
        scr = NSScreen.mainScreen().visibleFrame()
        self.max_h = int(scr.size.height * MAX_H_FRACTION)
        x = scr.origin.x + (scr.size.width - W) / 2
        y = scr.origin.y + 24
        self.x, self.y = x, y
        self.win = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, W, H),
            AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered, False)
        self.win.setLevel_(AppKit.NSStatusWindowLevel)
        self.win.setOpaque_(False)
        self.win.setBackgroundColor_(NSColor.clearColor())
        self.win.setIgnoresMouseEvents_(True)
        self.win.setHasShadow_(True)
        if not os.environ.get("OVERLAY_SHAREABLE"):
            self.win.setSharingType_(AppKit.NSWindowSharingNone)  # not in screenshots
        self.win.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                        | AppKit.NSWindowCollectionBehaviorStationary
                                        | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
        self.box = view = AppKit.NSBox.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
        view.setBoxType_(AppKit.NSBoxCustom)
        view.setFillColor_(NSColor.colorWithCalibratedWhite_alpha_(0.06, 0.95))
        view.setBorderWidth_(0)
        view.setCornerRadius_(16)
        view.setTitlePosition_(AppKit.NSNoTitle)
        view.setContentViewMargins_((0, 0))
        self.win.setContentView_(view)
        view = view.contentView()
        white = NSColor.whiteColor()
        self.status = label(NSMakeRect(20, H - 34, W - 40, 20), 12,
                            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.85, 0.55, 0.35, 1), bold=True)
        self.reply = label(NSMakeRect(20, 12, W - 40, H - PAD_TOP - 12), 16, white)
        for v in (self.status, self.reply):
            view.addSubview_(v)
        self.full = ""     # reply text received so far
        self.shown = 0     # characters typed out so far
        self.set_status("Starting…")
        self.win.orderFrontRegardless()

    def set_status(self, text):
        self.status.setStringValue_("●  " + text)

    def set_you(self, text):
        """A new question: clear the old reply (what was said is not shown)."""
        self.full, self.shown = "", 0
        self.reply.setStringValue_("")
        self.layout(0)

    def text_height(self, text):
        self.reply.setStringValue_(text)
        return self.reply.cell().cellSizeForBounds_(NSMakeRect(0, 0, W - 40, 100000)).height

    def layout(self, text_h):
        """Grow (upward from the bottom edge) to fit the text, up to max_h."""
        h = int(min(self.max_h, max(H, text_h + PAD_TOP + 16)))
        self.win.setFrame_display_(NSMakeRect(self.x, self.y, W, h), True)
        self.status.setFrame_(NSMakeRect(20, h - 34, W - 40, 20))
        self.reply.setFrame_(NSMakeRect(20, 10, W - 40, h - PAD_TOP - 6))

    def add_reply(self, text):
        self.full = (self.full + (" " if self.full else "") + text.strip())

    def tick(self):
        """Type out one more piece of the reply; returns True while typing."""
        if self.shown >= len(self.full):
            return False
        self.shown = min(len(self.full), self.shown + 2)
        text = self.full[: self.shown]
        room = self.max_h - PAD_TOP - 16
        h = self.text_height(text)
        if h > room:  # too long even at full size: keep the newest lines in view
            lo, hi = 0, len(text)
            while lo < hi:  # drop the fewest leading characters that make it fit
                mid = (lo + hi) // 2
                if self.text_height("…" + text[mid:]) <= room:
                    hi = mid
                else:
                    lo = mid + 1
            cut = text.find(" ", lo)
            text = "…" + text[(cut + 1 if 0 <= cut < lo + 30 else lo):]
            h = self.text_height(text)
        self.layout(h)
        return True


def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)  # no Dock icon
    panel = Panel()

    def handle(ev):
        kind, text = ev.get("kind"), ev.get("text", "")
        if kind == "status":
            panel.set_status(text)
        elif kind == "you":
            panel.set_you(text)
        elif kind == "claude":
            panel.add_reply(text)
        elif kind == "hide":
            panel.win.orderOut_(None)
        elif kind == "show":
            panel.win.orderFrontRegardless()

    def read_stdin():
        for line in sys.stdin:
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            AppHelper.callAfter(handle, ev)
        AppHelper.callAfter(AppHelper.stopEventLoop)  # parent went away

    def typer():
        while True:
            AppHelper.callAfter(panel.tick)
            time.sleep(TYPE_DELAY * 2)

    threading.Thread(target=read_stdin, daemon=True).start()
    threading.Thread(target=typer, daemon=True).start()
    AppHelper.runEventLoop(installInterrupt=True)


if __name__ == "__main__":
    main()
