#!/bin/bash
# Undoes install.sh and removes the saved settings.
set -euo pipefail
data=${XDG_DATA_HOME:-$HOME/.local/share}
config=${XDG_CONFIG_HOME:-$HOME/.config}
app=$data/rephrase
if [ -f "$app/rephrase.py" ] && gdbus call --session -d org.freedesktop.DBus -o / \
    -m org.freedesktop.DBus.NameHasOwner io.github.rephrase.Rephrase 2>/dev/null | grep -q true; then
  /usr/bin/python3 "$app/rephrase.py" --quit
fi
rm -f "$data/applications/rephrase.desktop" "$data/icons/hicolor/scalable/apps/rephrase.svg" \
  "$config/autostart/rephrase.desktop" "$config/rephrase/config.json" "$config/rephrase/api-key" \
  "$app/rephrase.py" "$app/backend.py" "$app/x11.py"
rm -rf "$app/__pycache__"
rmdir "$app" "$config/rephrase" 2>/dev/null || true
/usr/bin/python3 - <<'PY'
from gi.repository import Gio
base = "org.gnome.settings-daemon.plugins.media-keys"
path = f"/{base.replace('.', '/')}/custom-keybindings/rephrase/"
keys = Gio.Settings.new(base)
keys.set_strv("custom-keybindings", [p for p in keys.get_strv("custom-keybindings") if p != path])
mine = Gio.Settings.new_with_path(base + ".custom-keybinding", path)
for name in ("name", "command", "binding"):
    mine.reset(name)
Gio.Settings.sync()
PY
echo "Removed."
