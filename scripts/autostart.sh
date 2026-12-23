#!/bin/bash
# autostart.sh on | off : start the factory when you log in to the Mac.
. "$(dirname "$0")/env.sh"; P="${HOME:?}/Library/LaunchAgents/local.reels-factory.plist"
case "${1:-}" in
on) mkdir -p "$(dirname "$P")"; cat > "$P" <<X
<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>Label</key><string>local.reels-factory</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$ROOT/scripts/start.sh</string></array>
<key>RunAtLoad</key><true/><key>AbandonProcessGroup</key><true/></dict></plist>
X
  launchctl bootstrap "gui/$(id -u)" "$P" && echo "Starts at login now.";;
off) launchctl bootout "gui/$(id -u)/local.reels-factory" 2>/dev/null; rm -f "${P:?}"; echo "Autostart removed.";;
*) echo "Usage: autostart.sh on|off"; exit 1;; esac
