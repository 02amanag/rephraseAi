"""What the Qt popup needs from the desktop, on Windows."""
import ctypes
import os
import threading

HANDLE, BOOL, UINT = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32
TERMINAL_HINT = "Copied. Paste it in the terminal yourself."
TERMINAL_CLASSES = {"consolewindowclass", "cascadia_hosting_window_class", "mintty", "putty"}
TERMINAL_PROGRAMS = {"windowsterminal", "conhost", "openconsole", "cmd", "powershell", "pwsh",
                     "mintty", "putty", "alacritty", "kitty", "wezterm-gui", "tabby", "hyper"}
# The desktop, the taskbar and the Start menu: nothing there to paste into.
SHELL_CLASSES = {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd",
                 "notifyiconoverflowwindow", "toplevelwindowforoverflowxamlisland",
                 "windows.ui.core.corewindow", "xamlexplorerhostislandwindow"}
MODIFIERS = {"alt": (1, 0x12), "ctrl": (2, 0x11), "shift": (4, 0x10), "win": (8, 0x5B)}
KEYS = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "enter": 0x0D, "escape": 0x1B}
HELD = (0x10, 0x11, 0x12, 0x5B, 0x5C)


# Fixed-size types, so that the layout is the same wherever it is checked.
class _Mouse(ctypes.Structure):  # not used, but it sets the size of the union
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("data", UINT), ("flags", UINT),
                ("time", UINT), ("extra", ctypes.c_size_t)]


class _Keyboard(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_uint16), ("scan", ctypes.c_uint16), ("flags", UINT),
                ("time", UINT), ("extra", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("mouse", _Mouse), ("keyboard", _Keyboard)]


class Input(ctypes.Structure):
    _fields_ = [("type", UINT), ("u", _Union)]


class _Message(ctypes.Structure):
    _fields_ = [("window", HANDLE), ("message", UINT), ("wparam", ctypes.c_size_t),
                ("lparam", ctypes.c_ssize_t), ("time", UINT), ("x", ctypes.c_int32),
                ("y", ctypes.c_int32), ("private", UINT)]


def _declare(dll, **functions):
    # Without these, 64-bit handles are cut to 32 bits.
    for name, (result, *arguments) in functions.items():
        function = getattr(dll, name)
        function.restype, function.argtypes = result, arguments


if os.name == "nt":  # the rest can be imported anywhere, for the tests
    P = ctypes.POINTER
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _declare(
        user32, GetForegroundWindow=(HANDLE,), SetForegroundWindow=(BOOL, HANDLE),
        BringWindowToTop=(BOOL, HANDLE), IsWindow=(BOOL, HANDLE), IsIconic=(BOOL, HANDLE),
        ShowWindow=(BOOL, HANDLE, ctypes.c_int), AllowSetForegroundWindow=(BOOL, UINT),
        GetClassNameW=(ctypes.c_int, HANDLE, ctypes.c_wchar_p, ctypes.c_int),
        GetWindowThreadProcessId=(UINT, HANDLE, P(UINT)), AttachThreadInput=(BOOL, UINT, UINT, BOOL),
        GetAsyncKeyState=(ctypes.c_short, ctypes.c_int), GetClipboardSequenceNumber=(UINT,),
        SendInput=(UINT, UINT, P(Input), ctypes.c_int),
        RegisterHotKey=(BOOL, HANDLE, ctypes.c_int, UINT, UINT),
        GetMessageW=(BOOL, P(_Message), HANDLE, UINT, UINT))
    _declare(
        kernel32, OpenProcess=(HANDLE, UINT, BOOL, UINT), CloseHandle=(BOOL, HANDLE),
        GetCurrentProcess=(HANDLE,), GetCurrentThreadId=(UINT,),
        QueryFullProcessImageNameW=(BOOL, HANDLE, UINT, ctypes.c_wchar_p, P(UINT)))
    _declare(
        advapi32, OpenProcessToken=(BOOL, HANDLE, UINT, P(HANDLE)),
        GetTokenInformation=(BOOL, HANDLE, ctypes.c_int, ctypes.c_void_p, UINT, P(UINT)))


def _class_name(window):
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(window, name, 256)
    return name.value.lower()


def _process_id(window):
    pid = UINT()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return pid.value


def active_window():
    window = user32.GetForegroundWindow() or 0
    return 0 if window and _class_name(window) in SHELL_CLASSES else window


def is_terminal(window):
    if _class_name(window) in TERMINAL_CLASSES:
        return True
    process = kernel32.OpenProcess(0x1000, 0, _process_id(window))
    if not process:
        return False
    try:
        size = UINT(1024)
        path = ctypes.create_unicode_buffer(size.value)
        kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
    finally:
        kernel32.CloseHandle(process)
    return os.path.splitext(os.path.basename(path.value))[0].lower() in TERMINAL_PROGRAMS


def _is_elevated(process):
    """Whether a process runs as administrator. None if it does not let us look."""
    token, value, size = HANDLE(), UINT(), UINT()
    if not advapi32.OpenProcessToken(process, 8, ctypes.byref(token)):
        return None
    try:
        ok = advapi32.GetTokenInformation(token, 20, ctypes.byref(value), 4, ctypes.byref(size))
        return bool(value.value) if ok else None
    finally:
        kernel32.CloseHandle(token)


def can_type_into(window):
    """Windows silently drops keys that a normal app sends to one run as administrator."""
    if _is_elevated(kernel32.GetCurrentProcess()):
        return True
    process = kernel32.OpenProcess(0x1000, 0, _process_id(window))
    if not process:
        return False
    try:
        return _is_elevated(process) is False
    finally:
        kernel32.CloseHandle(process)


def allow_focus():
    """Let the running copy come to the front when this one was started by the user."""
    user32.AllowSetForegroundWindow(0xFFFFFFFF)


def focus(window):
    """Bring a window to the front. False if it is closed."""
    if not user32.IsWindow(window):
        return False
    if user32.IsIconic(window):
        user32.ShowWindow(window, 9)
    user32.SetForegroundWindow(window)
    front = user32.GetForegroundWindow()
    if front and front != window:
        # Windows refuses if the last input went elsewhere. Sharing the input
        # state of the window in front for a moment makes it agree.
        other = user32.GetWindowThreadProcessId(front, None)
        own = kernel32.GetCurrentThreadId()
        if other and other != own and user32.AttachThreadInput(own, other, 1):
            try:
                user32.BringWindowToTop(window)
                user32.SetForegroundWindow(window)
            finally:
                user32.AttachThreadInput(own, other, 0)
    return True


def _send(events):
    inputs = (Input * len(events))()
    for item, (vk, up) in zip(inputs, events):
        item.type = 1
        item.u.keyboard = _Keyboard(vk=vk, flags=2 if up else 0)
    return user32.SendInput(len(events), inputs, ctypes.sizeof(Input)) == len(events)


def press(*names):
    """Press keys together in the window in front."""
    codes = [KEYS.get(n) or ord(n.upper()) for n in names]
    return _send([(c, False) for c in codes] + [(c, True) for c in reversed(codes)])


def release_keys(wait):
    """Wait until the user lets go of the shortcut, or let go for them."""
    held = lambda: [vk for vk in HELD if user32.GetAsyncKeyState(vk) & 0x8000]
    if not wait(lambda: not held(), 1.0):
        _send([(vk, True) for vk in held()])


def _keep(clipboard):
    """A copy of all that is on the clipboard."""
    from PySide6.QtCore import QMimeData
    now, copy = clipboard.mimeData(), QMimeData()
    if now is not None:
        for name in now.formats():
            copy.setData(name, now.data(name))
        if now.hasImage():
            copy.setImageData(now.imageData())
    return copy


def read_selection(clipboard, wait):
    """The selected text in the window in front, by way of Ctrl+C. The clipboard is put back."""
    window = active_window()
    # In a terminal, Ctrl+C would stop the running program.
    if not window or is_terminal(window) or not can_type_into(window):
        return ""
    release_keys(wait)
    if active_window() != window:
        return ""
    kept = _keep(clipboard)
    before = user32.GetClipboardSequenceNumber()
    press("ctrl", "c")
    if not wait(lambda: user32.GetClipboardSequenceNumber() != before, 0.6):
        return ""  # nothing was selected
    wait(lambda: bool(clipboard.text()), 0.4)
    text = clipboard.text()
    if kept.formats():
        clipboard.setMimeData(kept)
    else:
        clipboard.clear()
    return text


def parse_hotkey(text):
    """"Ctrl+Alt+R" -> (modifier flags, key code). Raises ValueError."""
    *modifiers, key = [part.strip().lower() for part in text.split("+")]
    flags = 0
    for name in modifiers:
        if name not in MODIFIERS:
            raise ValueError(text)
        flags |= MODIFIERS[name][0]
    if len(key) == 1 and key.isascii() and key.isalnum():
        code = ord(key.upper())
    elif key[:1] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        code = 0x6F + int(key[1:])
    else:
        raise ValueError(text)
    if not flags:
        raise ValueError(text)
    return flags, code


def register_hotkey(hotkey, callback):
    """Call callback, on another thread, at each press. Returns an error or None."""
    try:
        flags, code = parse_hotkey(hotkey)
    except ValueError:
        return f"“{hotkey}” is not a valid shortcut."
    ready, result = threading.Event(), []

    def listen():  # hotkeys are delivered to the thread that registered them
        result.append(user32.RegisterHotKey(None, 1, flags | 0x4000, code))
        ready.set()
        message = _Message()
        while result[0] and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x0312:
                callback()

    threading.Thread(target=listen, daemon=True).start()
    ready.wait(5)
    return None if result and result[0] else f"{hotkey} is already used by another app."
