#!/usr/bin/env bash
# Adds GeezSpeed to your application menu (for this user only). Undo with: ./install.sh --remove
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
if [ "$1" = "--remove" ]; then
  rm -f "$APPS/geezspeed.desktop" "$ICONS/geezspeed.svg"
  echo "GeezSpeed removed from the menu."; exit 0
fi
mkdir -p "$APPS" "$ICONS"
cp "$DIR/assets/geezspeed.svg" "$ICONS/geezspeed.svg"
cat > "$APPS/geezspeed.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=GeezSpeed
GenericName=Disk Speed Test
Comment=Measure the read and write speed of your drives
Exec="$DIR/geezspeed.sh"
Icon=geezspeed
Terminal=false
Categories=System;Monitor;
Keywords=disk;ssd;nvme;benchmark;speed;
DESK
update-desktop-database "$APPS" 2>/dev/null || true
echo "GeezSpeed added to the application menu."
