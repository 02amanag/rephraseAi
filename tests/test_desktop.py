"""Drives the real Qt popup with real key presses, against a text window of its own.

python tests/test_desktop.py

It takes the keyboard for some seconds. Keys are only sent while the expected
window is in front. Claude is not called.
"""
import os
import subprocess
import sys
import tempfile
import time

SAMPLE = "hey this is sam what doing"

if sys.argv[1:2] == ["--target"]:  # the window to rephrase in
    if os.name != "nt":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QPlainTextEdit
    app = QApplication([])
    view = QPlainTextEdit(SAMPLE)
    view.setWindowTitle("Rephrase test target")
    view.show()
    print(int(view.winId()), flush=True)

    def select():
        view.selectAll()
        if os.name != "nt":  # Qt only publishes selections made by the user
            app.clipboard().setText(view.toPlainText(), app.clipboard().Mode.Selection)

    def tick():
        # "select" and "deselect" arrive as files, the text goes back as one.
        for name, act in (("select", select),
                          ("deselect", lambda: view.setTextCursor(view.cursorForPosition(view.pos())))):
            path = os.path.join(sys.argv[2], name)
            if os.path.exists(path):
                act()
                os.unlink(path)
        with open(os.path.join(sys.argv[2], "text.new"), "w", encoding="utf-8") as f:
            f.write(view.toPlainText())
        try:
            os.replace(f.name, os.path.join(sys.argv[2], "text"))
        except OSError:
            pass  # being read on Windows, so try again next time
    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(50)
    QTimer.singleShot(55000, app.quit)
    sys.exit(app.exec())

folder = tempfile.TemporaryDirectory()
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = folder.name
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import rephrase_qt as r
from rephrase_qt import desktop, wait

failures = []


def check(name, ok, detail=""):
    print(f"{'ok    ' if ok else 'FAILED'} {name} {detail if not ok else ''}", flush=True)
    if not ok:
        failures.append(name)


class FakeJob:
    def __init__(self, text, tone, _config):
        self.text, self.tone = text, tone

    def cancel(self):
        pass

    def run(self):
        time.sleep(0.4)
        return f"{self.tone}: rewritten"


r.backend.Job = FakeJob
r.backend.save_provider(r.backend.load_config(), "api", "sk-ant-test-abcd")
qt = r.QApplication([])
qt.setQuitOnLastWindowClosed(False)
clipboard = qt.clipboard()
users_clipboard = clipboard.text()
name = f"rephrase-test-{os.getpid()}"
app = r.App(name)
popup = app.popup
own = int(popup.winId())
process = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--target", folder.name],
                           stdout=subprocess.PIPE, text=True)
target = int(process.stdout.readline())


def in_front(window, seconds=3):
    return wait(lambda: desktop.active_window() == window, seconds)


def press(window, *names):
    if not in_front(window, 1):
        raise SystemExit(f"FAILED the expected window is not in front, so {names} was not sent")
    desktop.press(*names)
    wait(lambda: False, 0.15)


def tell_target(what):
    path = os.path.join(folder.name, what)
    open(path, "w").close()
    wait(lambda: not os.path.exists(path), 2)
    wait(lambda: False, 0.1)


def target_text():
    try:
        with open(os.path.join(folder.name, "text"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def rephrase_selection():
    if r.WINDOWS:
        press(target, "ctrl", "alt", "r")  # the real shortcut
    else:
        in_front(target)
        app.open_selection()
    return in_front(own)


def finished():
    return wait(lambda: popup.job is None, 3)


try:
    wait(lambda: False, 0.5)
    desktop.focus(target)
    check("test window in front", in_front(target))
    check("hotkey registered", not app.hotkey_error, app.hotkey_error)
    if r.WINDOWS:
        clipboard.setText("keep me")

    tell_target("select")
    check("popup in front after the shortcut", rephrase_selection())
    check("selected text read", popup.input.toPlainText() == SAMPLE, repr(popup.input.toPlainText()))
    if popup.input.toPlainText() != SAMPLE:
        raise SystemExit(1)
    if r.WINDOWS:
        check("clipboard put back", clipboard.text() == "keep me", repr(clipboard.text()))
    check("default style and hint", popup.tones["fix"].text() == "✓ Fix grammar"
          and "rephrase with <b>Fix grammar" in popup.hint.text(), popup.hint.text())

    press(own, "shift", "enter")
    check("Shift+Enter adds a line", popup.input.toPlainText().count("\n") == 1 and not popup.job)
    press(own, "alt", "2")
    check("Alt+2 picks a style", finished() and popup.output.toPlainText() == "keep: rewritten"
          and popup.config["tone"] == "keep", popup.output.toPlainText())
    press(own, "escape")
    check("Esc closes", not popup.isVisible())

    desktop.focus(target)
    rephrase_selection()
    check("old result cleared, style remembered",
          not popup.output.toPlainText() and popup.config["tone"] == "keep")
    press(own, "enter")
    job = popup.job
    check("Enter rephrases", job is not None)
    press(own, "enter")
    check("Enter is ignored while busy", popup.job is job and popup.isVisible())
    finished()
    press(own, "enter")
    check("Enter copies and closes",
          clipboard.text() == "keep: rewritten" and not popup.isVisible(), clipboard.text())
    check("back in the window", in_front(target))
    check("nothing pasted yet", target_text() == SAMPLE, target_text())

    rephrase_selection()
    press(own, "enter")
    finished()
    press(own, "ctrl", "enter")
    check("Ctrl+Enter replaces", wait(lambda: target_text() == "keep: rewritten", 4), target_text())

    if r.WINDOWS:
        in_front(target)
        tell_target("deselect")
        rephrase_selection()
        check("no selection clears the draft", not popup.input.toPlainText()
              and not popup.output.toPlainText(), popup.input.toPlainText())
    else:
        popup.dismiss()
        in_front(target)
        popup.open("")
        check("no selection clears the draft", not popup.input.toPlainText())
    popup.tones["polite"].click()
    check("clicking a style with no text selects it",
          popup.config["tone"] == "polite" and popup.job is None)
    popup.open("draft")
    popup.tones["email"].click()
    finished()
    check("Enter copies after a click", "copy and close" in popup.hint.text()
          and popup.focusWidget() is popup.input, popup.hint.text())
    if len(sys.argv) > 1:
        popup.grab().save(sys.argv[1])

    # The settings page
    checks = []

    def fake_check(provider, key, _model):
        checks.append((provider, key))
        time.sleep(0.2)
        if key == "sk-bad":
            raise r.backend.RephraseError("not accepted")
        return ""
    r.backend.check_provider = fake_check
    settings = popup.settings
    popup.input.setPlainText("my draft")
    popup.settings_button.click()
    check("settings show the saved choice", popup.in_settings() and settings.api.isChecked()
          and not settings.key.text() and "abcd" in settings.remove_button.text())
    if len(sys.argv) > 1:
        popup.grab().save(sys.argv[1].replace(".png", "-settings.png"))
    press(own, "alt", "1")
    check("styles are off in settings", popup.job is None and popup.config["tone"] == "email")
    settings.key.setText("sk-bad")
    press(own, "enter")
    wait(lambda: settings.check is None, 3)
    check("a refused key is not saved", popup.in_settings() and settings.status.text() == "not accepted"
          and r.backend.load_key() == "sk-ant-test-abcd", settings.status.text())
    settings.key.setText("sk-late")
    press(own, "enter")
    press(own, "escape")
    wait(lambda: False, 0.5)
    check("Esc goes back and saves nothing", not popup.in_settings() and popup.isVisible()
          and r.backend.load_key() == "sk-ant-test-abcd" and not settings.key.text())
    popup.settings_button.click()
    settings.remove_button.click()
    check("key removed", not r.backend.load_key() and settings.remove_button.isHidden())
    popup.dismiss()
    desktop.focus(target)
    in_front(target)
    popup.open("fresh selection")
    check("setup opens by itself", popup.in_settings() and in_front(own))
    settings.key.setFocus()
    settings.key.insert("sk-ant-new-wxyz")
    settings.api.setChecked(True)
    press(own, "enter")
    wait(lambda: not popup.in_settings(), 3)
    check("Enter saves the key and returns to the draft", r.backend.load_key() == "sk-ant-new-wxyz"
          and popup.input.toPlainText() == "fresh selection" and popup.focusWidget() is popup.input
          and checks[-1] == ("api", "sk-ant-new-wxyz"), popup.input.toPlainText())

    popup.dismiss()
    second = subprocess.Popen([sys.executable, "-c", f"import sys; sys.path.insert(0, {sys.path[0]!r});"
                               "import rephrase_qt as r; q = r.QApplication([]);"
                               f"sys.exit(not r.tell_running({name!r}, '--open'))"])
    wait(lambda: second.poll() is not None, 10)
    check("a second start opens the running copy",
          second.returncode == 0 and wait(popup.isVisible, 2))
    # A real copy, under another name, that is told to quit with its popup open.
    script = os.path.join(sys.path[0], "rephrase_qt.py")
    environment = dict(os.environ, LOGNAME=name)
    copy = subprocess.Popen([sys.executable, script], env=environment)
    try:
        wait(lambda: r.tell_running(f"rephrase-{name}", "--background"), 10)
        wait(lambda: False, 1)
        subprocess.run([sys.executable, script, "--quit"], env=environment, timeout=20)
        check("quits with the popup open", wait(lambda: copy.poll() is not None, 5))
    finally:
        copy.kill()
finally:
    process.kill()
    process.wait()
    clipboard.setText(users_clipboard)
    app.quit()
print("FAILED: " + ", ".join(failures) if failures else "All passed")
sys.exit(bool(failures))
