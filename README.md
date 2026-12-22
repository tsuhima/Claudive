<p align="center"><img src="assets/icon_1024.png" width="160" alt="Claudive logo"></p>

# Claudive

A hands-free personal assistant for macOS, powered by Claude Code. Just talk: it listens,
answers out loud, shows live captions, sees your screen, works with your files and apps, and
lets you interrupt it mid-sentence like a real conversation.

## Features
- **Warm Claude session** – one `claude -p` stream-json process kept alive between turns (~2 s replies), resumable sessions.
- **STT** – Parakeet TDT 0.6B v3 via `onnx-asr` (~0.1 s), faster-whisper fallback.
- **TTS** – NSSpeechSynthesizer with pause/resume/stop, so you can talk over it (barge-in) like the Claude app.
- **No wake word** mode, follow-up windows, "go to sleep" / "Claude" to pause and resume.
- **Captions** – non-activating floating panel (`overlay.py`) that types the reply and grows to fit.
- **Sees your screen** – `work_view.py` MCP server (look / zoom / watch) plus change-gated frames attached to prompts.
- **Mac control** – `mac_control.py` MCP server (click, type, keys, scroll, open apps) with `--full`.
- Instant local commands (scroll up/down, again) that skip the model.

## Setup
```sh
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
cp work_context.example.md work_context.md   # only for --work mode
cp local.example.json local.json             # optional: work folder, custom words
```
Requires the Claude Code CLI (`claude`) and macOS microphone, screen-recording and
accessibility permissions for the terminal.

## Run
Click-to-start app with the Claudive logo (builds `~/Applications/Claudive.app` and a Desktop shortcut):
```sh
sh make_app.sh
```
Clicking it starts Claudive, or tells you it is already running. It resumes your last
conversation; say "new conversation" to start fresh.

From a terminal:
```sh
.venv/bin/python claude_voice.py                       # wake word "hey Claude"
.venv/bin/python claude_voice.py --no-wake             # always listening
./work-voice.command                                   # work mode, full control, auto-restart
```
Useful flags: `--stt parakeet|whisper`, `--model`, `--voice`, `--rate`, `--work`, `--full`,
`--no-overlay`, `--follow-up SECONDS`.

## Files
| File | Purpose |
|---|---|
| `claude_voice.py` | main app: mic, STT, Claude session, TTS, barge-in |
| `overlay.py` | caption panel process |
| `work_view.py` | MCP server: screen viewing |
| `mac_control.py` | MCP server: control this Mac |
| `work-voice.command` | restart-looping launcher (Login Item) |
| `make_app.sh` | builds the clickable Claudive.app |
| `assets/` | logo (PNG and .icns) |
