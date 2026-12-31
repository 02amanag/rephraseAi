#!/bin/bash
# Installs Rephrase for this user. No sudo. Run it again to update.
#   ./install.sh                  app, Super+R shortcut, start at login
#   ./install.sh --no-autostart   do not start at login
#   REPHRASE_KEY='<Control><Alt>r' ./install.sh   another shortcut
set -euo pipefail
here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
key=${REPHRASE_KEY:-<Super>r}
data=${XDG_DATA_HOME:-$HOME/.local/share}
app=$data/rephrase
icons=$data/icons/hicolor/scalable/apps
autostart=${XDG_CONFIG_HOME:-$HOME/.config}/autostart/rephrase.desktop

case ${1:-} in
  ''|--no-autostart) ;;
  *) echo "Unknown option: $1" >&2; exit 2 ;;
esac
if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("GdkX11", "3.0")' 2>/dev/null \
    || ! command -v xprop >/dev/null; then
  echo "Missing packages. Run: sudo apt install python3-gi gir1.2-gtk-3.0 x11-utils" >&2
  exit 1
fi
if ! command -v claude >/dev/null && [ ! -x "$HOME/.local/bin/claude" ]; then
  echo "Note: Claude Code was not found. Install it, or add an API key when Rephrase opens." >&2
fi

mkdir -p "$app" "$icons" "$data/applications"
install -m 644 "$here/src/backend.py" "$here/src/x11.py" "$app/"
install -m 755 "$here/src/rephrase.py" "$app/"
install -m 644 "$here/data/rephrase.svg" "$icons/"
gtk-update-icon-cache -qtf "$data/icons/hicolor" 2>/dev/null || true

entry() {
  printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Rephrase' \
    'Comment=Rewrite text in a chosen tone' "Exec=/usr/bin/python3 \"$app/rephrase.py\"$1" \
    'Icon=rephrase' 'Categories=Utility;' 'Keywords=rewrite;grammar;tone;text;AI;' \
    'StartupWMClass=rephrase'
}
entry "" > "$data/applications/rephrase.desktop"
if [ "${1:-}" = --no-autostart ]; then
  rm -f "$autostart"
else
  mkdir -p "$(dirname "$autostart")"
  entry " --background" > "$autostart"
fi

/usr/bin/python3 - "$app/rephrase.py" "$key" <<'PY'
import sys
from gi.repository import Gio
script, key = sys.argv[1:]
base = "org.gnome.settings-daemon.plugins.media-keys"
path = f"/{base.replace('.', '/')}/custom-keybindings/rephrase/"
keys = Gio.Settings.new(base)
paths = keys.get_strv("custom-keybindings")
if path not in paths:  # keep the user's other shortcuts
    keys.set_strv("custom-keybindings", paths + [path])
mine = Gio.Settings.new_with_path(base + ".custom-keybinding", path)
mine.set_string("name", "Rephrase selected text")
mine.set_string("command", f'/usr/bin/python3 "{script}" --selection')
mine.set_string("binding", key)
Gio.Settings.sync()
PY

# Replace a running copy with the new one.
running() {
  gdbus call --session -d org.freedesktop.DBus -o / -m org.freedesktop.DBus.NameHasOwner \
    io.github.rephrase.Rephrase 2>/dev/null | grep -q true
}
if running; then
  /usr/bin/python3 "$app/rephrase.py" --quit
  for _ in 1 2 3 4 5 6 7 8 9 10; do running || break; sleep 0.2; done
fi
(cd "$HOME" && setsid /usr/bin/python3 "$app/rephrase.py" --background >/dev/null 2>&1 </dev/null &)
echo "Installed. Select text anywhere and press $key, or open Rephrase from Show Applications."
