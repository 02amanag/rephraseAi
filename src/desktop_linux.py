"""What the Qt popup needs from the desktop, on Linux with X11."""
import x11
from x11 import active_window, focus, is_terminal

TERMINAL_HINT = "Copied. Paste in the terminal with Ctrl+Shift+V."
KEYS = {"ctrl": 0xFFE3, "alt": 0xFFE9, "shift": 0xFFE1, "enter": 0xFF0D, "escape": 0xFF1B}


def press(*names):
    return x11.press(*(KEYS.get(n) or ord(n) for n in names))


def can_type_into(_window):
    return True


def allow_focus():
    pass


def release_keys(_wait):
    pass  # press() does it


def read_selection(clipboard, _wait):
    return clipboard.text(clipboard.Mode.Selection)


def register_hotkey(_hotkey, _callback):
    """GNOME runs "--selection" through a keyboard shortcut instead. Returns an error or None."""
