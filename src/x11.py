"""The few X11 things GTK does not offer: window class and sending Ctrl+V."""
import ctypes
import re
import subprocess

TERMINALS = ("terminal", "xterm", "konsole", "kitty", "alacritty", "terminator", "tilix",
             "wezterm", "ghostty", "guake")


def is_terminal(xid):
    try:
        out = subprocess.run(["xprop", "-id", str(xid), "WM_CLASS"], capture_output=True,
                             text=True, timeout=2).stdout.lower()
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(name in out for name in TERMINALS)


def active_window():
    """The id of the focused window, asked afresh from the X server."""
    try:
        out = subprocess.run(["xprop", "-root", "_NET_ACTIVE_WINDOW"], capture_output=True,
                             text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    match = re.search(r"0x[0-9a-f]+", out)
    return int(match.group(), 16) if match else 0


def send_ctrl_v():
    """Press Ctrl+V in the focused window. Returns False if that is not possible."""
    try:
        x = ctypes.CDLL("libX11.so.6")
        xtst = ctypes.CDLL("libXtst.so.6")
    except OSError:
        return False
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x.XKeysymToKeycode.restype = ctypes.c_ubyte
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    display = x.XOpenDisplay(None)
    if not display:
        return False
    try:
        control, v = (x.XKeysymToKeycode(display, k) for k in (0xFFE3, 0x76))
        if not control or not v:
            return False
        # Let go of modifiers that the user may still hold (Shift, Ctrl, Alt, Super).
        for keysym in (0xFFE1, 0xFFE2, 0xFFE3, 0xFFE4, 0xFFE9, 0xFFEA, 0xFFEB, 0xFFEC):
            code = x.XKeysymToKeycode(display, keysym)
            if code:
                xtst.XTestFakeKeyEvent(display, code, 0, 0)
        for code, down in ((control, 1), (v, 1), (v, 0), (control, 0)):
            xtst.XTestFakeKeyEvent(display, code, down, 0)
        x.XSync(display, 0)
        return True
    finally:
        x.XCloseDisplay(display)
