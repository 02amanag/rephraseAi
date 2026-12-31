"""Installs Rephrase for the current Windows user, with Python instead of an .exe.

py install_windows.py                 install or update
py install_windows.py --no-autostart  do not start at sign-in
py install_windows.py --uninstall     remove it

Every program this uses is signed, so Smart App Control should not block it.
"""
import ctypes
import os
import shutil
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def paths():
    home = os.path.join(os.environ["LOCALAPPDATA"], "RephraseApp")
    return {
        "home": home,
        "app": os.path.join(home, "app"),
        "venv": os.path.join(home, "venv"),
        "python": os.path.join(home, "venv", "Scripts", "python.exe"),
        "pythonw": os.path.join(home, "venv", "Scripts", "pythonw.exe"),
        "script": os.path.join(home, "app", "src", "rephrase_qt.py"),
        "icon": os.path.join(home, "app", "data", "rephrase.ico"),
        "shortcut": os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu",
                                 "Programs", "Rephrase.lnk"),
    }


def make_shortcut(path, target, arguments, icon):
    """Write a .lnk file, through the Windows shell's own IShellLink object."""
    def guid(text):
        return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)

    def call(pointer, index, *arguments):
        """Call the method at an index of a COM object. Raises OSError if it fails."""
        types = [ctypes.c_wchar_p if isinstance(a, str) else
                 ctypes.c_int if isinstance(a, int) else ctypes.c_void_p for a in arguments]
        method = ctypes.WINFUNCTYPE(ctypes.HRESULT, *types)(index, "method")
        return method(pointer, *arguments)

    ole32 = ctypes.OleDLL("ole32")
    ole32.CoInitialize(None)
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    ole32.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1,
                           guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(link))
    call(link, 20, target)  # SetPath
    call(link, 11, arguments)  # SetArguments
    call(link, 17, icon, 0)  # SetIconLocation
    call(link, 7, "Rewrite text in a chosen tone")  # SetDescription
    call(link, 0, ctypes.cast(guid("0000010B-0000-0000-C000-000000000046"), ctypes.c_void_p),
         ctypes.cast(ctypes.byref(file), ctypes.c_void_p))  # QueryInterface: IPersistFile
    call(file, 6, path, 1)  # Save


def stop_running(p):
    if os.path.exists(p["python"]) and os.path.exists(p["script"]):
        subprocess.run([p["python"], p["script"], "--quit"], timeout=30)


def remove_folder(folder):
    """Delete a folder. A copy that is just closing can hold its files for a moment."""
    for attempt in range(20):
        try:
            shutil.rmtree(folder)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def set_autostart(command):
    """Run a command at sign-in, or nothing if it is None."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if command:
            winreg.SetValueEx(key, "Rephrase", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "Rephrase")
            except FileNotFoundError:
                pass


def install(autostart):
    p = paths()
    stop_running(p)
    print("Setting up Python packages. This can take a few minutes...", flush=True)
    if not os.path.exists(p["python"]):
        subprocess.run([sys.executable, "-m", "venv", p["venv"]], check=True)
    subprocess.run([p["python"], "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "-r", os.path.join(HERE, "requirements.txt")], check=True)
    remove_folder(p["app"])
    shutil.copytree(os.path.join(HERE, "src"), os.path.join(p["app"], "src"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(HERE, "data"), os.path.join(p["app"], "data"))

    make_shortcut(p["shortcut"], p["pythonw"], f'"{p["script"]}"', p["icon"])
    set_autostart(f'"{p["pythonw"]}" "{p["script"]}" --background' if autostart else None)
    subprocess.Popen([p["pythonw"], p["script"]], cwd=p["home"])
    print("Installed. Select text anywhere and press Ctrl+Alt+R, or open Rephrase from the Start menu.")
    if not (shutil.which("claude") or os.path.exists(os.path.expanduser(r"~\.local\bin\claude.exe"))):
        print("Claude Code was not found. Add an API key in Rephrase, or install Claude Code:\n"
              "  irm https://claude.ai/install.ps1 | iex")


def uninstall():
    p = paths()
    stop_running(p)
    set_autostart(None)
    settings = os.path.join(os.environ["APPDATA"], "rephrase")
    for file in (p["shortcut"], os.path.join(settings, "config.json"), os.path.join(settings, "api-key")):
        if os.path.exists(file):
            os.unlink(file)
    remove_folder(p["home"])
    print("Removed.")


def main():
    options = sys.argv[1:]
    if os.name != "nt":
        sys.exit("This is for Windows. On Ubuntu, run ./install.sh")
    if sys.version_info < (3, 10) or sys.maxsize < 2**32:
        sys.exit("Rephrase needs 64-bit Python 3.10 or later: winget install Python.Python.3.12")
    if options == ["--uninstall"]:
        uninstall()
    elif options in ([], ["--no-autostart"]):
        try:
            install(autostart=not options)
        except subprocess.CalledProcessError as e:
            sys.exit(f"Could not install. This step failed: {' '.join(map(str, e.cmd))}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
