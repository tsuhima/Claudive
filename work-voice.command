#!/bin/sh
# Always-on Claude Voice (work mode, full control). Restarts itself if it crashes.
# Quit for real: say "Hey Claude, goodbye" or press Ctrl+C in this window.
while true; do
  "$HOME/.local/bin/claude-voice" --work --full --no-wake --model claude-opus-5-5
  code=$?
  [ "$code" -eq 0 ] && break
  echo "Claude Voice stopped (exit $code), restarting in 3 seconds..."
  sleep 3
done
