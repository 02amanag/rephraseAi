"""The few X11 things the toolkits do not offer: window class, focus and key presses."""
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


class _ClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong),
                ("message_type", ctypes.c_ulong), ("format", ctypes.c_int),
                ("data", ctypes.c_long * 5), ("pad", ctypes.c_long * 24)]


def _open():
    """The X library and a connection of our own, or (None, None)."""
    try:
        x = ctypes.CDLL("libX11.so.6")
    except OSError:
        return None, None
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x.XKeysymToKeycode.restype = ctypes.c_ubyte
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x.XDefaultRootWindow.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long,
                             ctypes.c_void_p]
    display = x.XOpenDisplay(None)
    return (x, display) if display else (None, None)


def focus(xid):
    """Ask the window manager to activate a window."""
    x, display = _open()
    if not display:
        return False
    try:
        event = _ClientMessage(type=33, window=xid, format=32,
                               message_type=x.XInternAtom(display, b"_NET_ACTIVE_WINDOW", 0))
        event.data[0] = 2  # a direct request of the user, so GNOME does not hold it back
        x.XSendEvent(display, x.XDefaultRootWindow(display), 0, 0x180000, ctypes.byref(event))
        x.XSync(display, 0)
        return True
    finally:
        x.XCloseDisplay(display)


def press(*keysyms):
    """Press keys together in the focused window. Returns False if that is not possible."""
    x, display = _open()
    if not display:
        return False
    try:
        xtst = ctypes.CDLL("libXtst.so.6")
        xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int,
                                           ctypes.c_ulong]
        codes = [x.XKeysymToKeycode(display, k) for k in keysyms]
        if not all(codes):
            return False
        # Let go of modifiers that the user may still hold (Shift, Ctrl, Alt, Super).
        for keysym in (0xFFE1, 0xFFE2, 0xFFE3, 0xFFE4, 0xFFE9, 0xFFEA, 0xFFEB, 0xFFEC):
            code = x.XKeysymToKeycode(display, keysym)
            if code:
                xtst.XTestFakeKeyEvent(display, code, 0, 0)
        for code in codes:
            xtst.XTestFakeKeyEvent(display, code, 1, 0)
        for code in reversed(codes):
            xtst.XTestFakeKeyEvent(display, code, 0, 0)
        x.XSync(display, 0)
        return True
    except OSError:
        return False
    finally:
        x.XCloseDisplay(display)


def send_ctrl_v():
    return press(0xFFE3, 0x76)
