#!/bin/sh
# Builds Claudive.app (with the flame logo) in ~/Applications and a Desktop shortcut.
# Clicking it starts Claudive in Terminal, or says so if it is already running.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/Claudive.app"
mkdir -p "$HOME/Applications"
rm -rf "$APP"
osacompile -o "$APP" -e "
set running to do shell script \"pgrep -f 'claude_voice[.]py' >/dev/null && echo yes || echo no\"
if running is \"yes\" then
	display notification \"Claudive is already running and listening.\" with title \"Claudive\"
else
	do shell script \"chmod +x '$HERE/work-voice.command'; open -a Terminal '$HERE/work-voice.command'\"
	display notification \"Starting Claudive… say something in a few seconds.\" with title \"Claudive\"
end if"
cp "$HERE/assets/Claudive.icns" "$APP/Contents/Resources/applet.icns"
codesign --force --sign - "$APP" >/dev/null 2>&1 || true
touch "$APP"
osascript -e "tell application \"Finder\" to set a to make alias file to (POSIX file \"$APP\") at desktop" \
          -e 'tell application "Finder" to set name of a to "Claudive"' >/dev/null 2>&1 || true
echo "Built $APP (shortcut on the Desktop)."
