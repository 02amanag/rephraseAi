"""Rephrase with Qt, for Windows and Linux: a tray icon and popup that rewrites text.

(no option)       start, and open the popup
--selection       open the popup with the selected text
--background      start with only the tray icon
--quit            stop the running copy
--self-test FILE  check that a build works, and write the result to FILE
"""
import getpass
import html
import os
import sys
import threading
import time

WINDOWS = os.name == "nt"
if not WINDOWS:
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPlainTextEdit, QPushButton, QRadioButton, QStackedLayout,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backend
if WINDOWS:
    import desktop_windows as desktop
else:
    import desktop_linux as desktop

GREEN = "QPushButton:enabled {background: #0f7b3e; color: white; border-radius: 4px; padding: 6px;}"


def wait(condition, seconds):
    """Wait while the app stays responsive. Returns whether the condition came true."""
    end = time.monotonic() + seconds
    while True:
        QApplication.processEvents()
        if condition():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.01)


def icon():
    # In a build, the data folder is next to the modules. In the repository, it is above.
    for folder in (HERE, os.path.dirname(HERE)):
        path = os.path.join(folder, "data", "rephrase.png")
        if os.path.exists(path):
            return QIcon(path)
    return QIcon()


class Editor(QPlainTextEdit):
    """A text box that offers its keys to the popup first."""

    def __init__(self, popup):
        super().__init__()
        self.popup = popup
        self.setTabChangesFocus(True)

    def keyPressEvent(self, event):
        if not self.popup.handle_key(event):
            super().keyPressEvent(event)


class Settings(QWidget):
    """The page where the user chooses between Claude Code and an API key."""
    checked = Signal(object, str, str)

    def __init__(self, config, close):
        super().__init__()
        self.config, self.close_page = config, close
        self.check = None  # the running check; a new object for each one
        self.checked.connect(self.finish)

        box = QVBoxLayout(self)
        box.addWidget(QLabel("<b>How should Rephrase reach Claude?</b>"))
        self.claude_code = self.add_choice(box, "Claude Code", backend.CLAUDE_CODE_HELP)
        self.api = self.add_choice(box, "API key", backend.API_KEY_HELP)
        row = QHBoxLayout()
        self.key = QLineEdit(echoMode=QLineEdit.Password)
        self.key.setAccessibleName("API key")
        self.key.textEdited.connect(lambda: self.api.setChecked(True))
        self.remove_button = QPushButton("Remove key", clicked=lambda: self.remove())
        row.addWidget(self.key, 1)
        row.addWidget(self.remove_button)
        box.addLayout(row)
        self.status = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        box.addWidget(self.status)
        box.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(QPushButton("Back", clicked=lambda: self.close_page("")))
        self.save_button = QPushButton("Save", clicked=lambda: self.save())
        self.save_button.setStyleSheet(GREEN)
        row.addWidget(self.save_button)
        box.addLayout(row)

    def add_choice(self, box, label, help_text):
        button = QRadioButton(label)
        note = QLabel(help_text, wordWrap=True)
        note.setContentsMargins(24, 0, 0, 8)
        box.addWidget(button)
        box.addWidget(note)
        return button

    def load(self, message=""):
        """Show what is saved."""
        self.stop()
        self.key.clear()
        (self.api if self.config["provider"] == "api" else self.claude_code).setChecked(True)
        self.show_key()
        self.status.setText(message)

    def show_key(self):
        """Say whether a key is saved, without showing it."""
        key = backend.load_key()
        self.key.setPlaceholderText("Leave empty to keep the saved key" if key else "Paste your API key")
        self.remove_button.setText(f"Remove key …{key[-4:]}")
        self.remove_button.setVisible(bool(key))

    def focus(self):
        (self.key if self.api.isChecked() else self.claude_code).setFocus()

    def stop(self):
        self.check = None
        self.save_button.setEnabled(True)

    def save(self):
        if self.check:
            return
        self.check = (object(), "api" if self.api.isChecked() else "claude-code", self.key.text().strip())
        self.save_button.setEnabled(False)
        self.status.setText("Checking…")
        threading.Thread(target=self.work, args=(self.check, self.config["model"]), daemon=True).start()

    def work(self, check, model):
        note = error = ""
        try:
            note = backend.check_provider(check[1], check[2], model)
        except backend.RephraseError as e:
            error = str(e)
        except Exception as e:
            error = f"Unexpected error: {type(e).__name__}"  # its text could hold the key
        self.checked.emit(check, note, error)

    def finish(self, check, note, error):
        if check is not self.check:
            return  # the user went back
        self.stop()
        if not error:
            try:
                backend.save_provider(self.config, check[1], check[2])
            except OSError as e:
                error = f"Could not save: {e.strerror}"
        if error:
            self.status.setText(error)
            self.focus()
        else:
            self.close_page(note or "Settings saved")

    def remove(self):
        try:
            backend.delete_key()
            self.status.setText("Key removed")
        except OSError as e:
            self.status.setText(f"Could not remove the key: {e.strerror}")
        self.key.clear()
        self.show_key()
        self.focus()


class Popup(QWidget):
    finished = Signal(object, str, str, bool)

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Rephrase")
        self.resize(560, 480)
        self.config = backend.load_config()
        self.job = None
        self.target = 0  # the window to paste into
        self.finished.connect(self.finish)

        self.pages = QStackedLayout(self)
        self.main = QWidget()
        self.settings = Settings(self.config, self.close_settings)
        self.pages.addWidget(self.main)
        self.pages.addWidget(self.settings)

        box = QVBoxLayout(self.main)
        self.settings_button = QPushButton("Settings", clicked=lambda: self.show_settings())
        self.input = self.add_editor(box, "Your text", self.settings_button)
        self.input.textChanged.connect(self.on_input_changed)
        grid = QGridLayout()
        self.tones = {}
        for i, (key, (label, *_)) in enumerate(backend.TONES.items()):
            button = QPushButton(label, toolTip=f"Alt+{i + 1}")
            button.clicked.connect(lambda _=False, k=key: self.rephrase(k))
            grid.addWidget(button, i // 4, i % 4)
            self.tones[key] = button
        box.addLayout(grid)
        self.hint = QLabel(alignment=Qt.AlignCenter, wordWrap=True, textFormat=Qt.RichText)
        box.addWidget(self.hint)
        self.output = self.add_editor(box, "Result")
        self.output.textChanged.connect(self.update_buttons)

        row = QHBoxLayout()
        self.status = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        self.copy_button = QPushButton("Copy", clicked=lambda: self.copy())
        self.replace_button = QPushButton("Replace", clicked=lambda: self.replace())
        self.replace_button.setStyleSheet(GREEN)
        row.addWidget(self.status, 1)
        row.addWidget(self.copy_button)
        row.addWidget(self.replace_button)
        box.addLayout(row)
        self.mark_tone()
        self.update_buttons()

    def add_editor(self, box, title, button=None):
        editor = Editor(self)
        label = QLabel(title)
        label.setBuddy(editor)
        row = QHBoxLayout()
        row.addWidget(label, 1)
        if button:
            row.addWidget(button)
        box.addLayout(row)
        box.addWidget(editor, 1)
        return editor

    def open(self, text=None):
        """Show the popup. text replaces the draft; None keeps what is there.

        An empty text clears an old draft, so that it cannot be pasted into
        another window, unless the user is working in the popup itself.
        """
        own = int(self.winId())
        active = desktop.active_window()
        if active != own:
            self.target = active
        if text or (text is not None and active != own):
            self.input.setPlainText(text)
            self.pages.setCurrentWidget(self.main)
        if backend.needs_setup(self.config) and not self.in_settings():
            self.show_settings("Choose one to start.")
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if not wait(lambda: desktop.active_window() == own, 0.15):
            desktop.focus(own)
        self.settings.focus() if self.in_settings() else self.input.setFocus()
        self.update_buttons()

    def in_settings(self):
        return self.pages.currentWidget() is self.settings

    def show_settings(self, message=""):
        self.stop_job()
        self.update_buttons()
        self.settings.load(message)
        self.pages.setCurrentWidget(self.settings)
        self.settings.focus()

    def close_settings(self, message):
        self.settings.load()  # forgets a key that was typed but not saved
        self.pages.setCurrentWidget(self.main)
        self.status.setText(message)
        self.input.setFocus()

    def dismiss(self):
        self.stop_job()
        if self.in_settings():
            self.close_settings("")
        self.hide()
        self.update_buttons()

    def closeEvent(self, event):
        event.ignore()  # the app stays in the tray
        self.dismiss()

    def keyPressEvent(self, event):
        if not self.handle_key(event):
            super().keyPressEvent(event)

    def handle_key(self, event):
        key, modifiers = event.key(), event.modifiers()
        control = bool(modifiers & Qt.ControlModifier)
        if self.in_settings():
            return self.handle_settings_key(key, event.isAutoRepeat())
        if key == Qt.Key_Escape:
            self.dismiss()
        elif modifiers & Qt.AltModifier and not control and 0 <= key - Qt.Key_1 < len(self.tones):
            self.rephrase(list(self.tones)[key - Qt.Key_1])
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            focus = self.focusWidget()
            if modifiers & Qt.ShiftModifier:
                if isinstance(focus, Editor):
                    focus.insertPlainText("\n")
            elif isinstance(focus, QPushButton) and not control:
                focus.click()
            elif not event.isAutoRepeat():
                self.next_step(replace=control)
        else:
            return False
        return True

    def handle_settings_key(self, key, repeated):
        if key == Qt.Key_Escape:
            self.close_settings("")
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            focus = self.focusWidget()
            if isinstance(focus, QPushButton):
                focus.click()
            elif not repeated:
                self.settings.save()
        else:
            return False
        return True

    def next_step(self, replace):
        """Enter: rephrase first, then copy or replace once there is a result."""
        if self.job:
            return
        if not self.output.toPlainText().strip():
            self.rephrase(self.config["tone"])
        elif replace and self.target:
            self.replace()
        else:
            self.copy()
            self.hide()
            if self.target:
                desktop.focus(self.target)

    def on_input_changed(self):
        self.stop_job()
        self.status.clear()
        self.output.clear()
        self.update_buttons()

    def mark_tone(self):
        for key, button in self.tones.items():
            selected = key == self.config["tone"]
            button.setText(("✓ " if selected else "") + backend.TONES[key][0])
            button.setStyleSheet(GREEN if selected else "QPushButton {padding: 6px;}")

    def update_buttons(self):
        ready = self.job is None and bool(self.output.toPlainText().strip())
        self.copy_button.setEnabled(ready)
        self.replace_button.setEnabled(ready and bool(self.target))
        self.update_hint(ready)

    def update_hint(self, ready):
        """Say what Enter will do next."""
        tone = f"<b>{html.escape(backend.TONES[self.config['tone']][0])}</b>"
        if self.job:
            hint = f"Rewriting with {tone}…"
        elif ready:
            hint = "Press <b>Enter</b> to copy and close"
            if self.target:
                hint += ", or <b>Ctrl+Enter</b> to replace"
        elif self.input.toPlainText().strip():
            hint = f"Press <b>Enter</b> to rephrase with {tone}"
        else:
            hint = f"Type or paste text, then press <b>Enter</b> to rephrase with {tone}"
        self.hint.setText(hint)

    def stop_job(self):
        if self.job:
            job, self.job = self.job, None
            # Ending a process can take a moment on Windows.
            threading.Thread(target=job.cancel, daemon=True).start()

    def rephrase(self, tone):
        """Select the tone, and rewrite the draft with it if there is one."""
        self.input.setFocus()  # so that Enter does the next step, not this button again
        self.stop_job()
        if tone != self.config["tone"]:
            self.config["tone"] = tone
            try:
                backend.save_config(self.config)
            except OSError:
                pass  # only the remembered tone is lost
            self.mark_tone()
        self.output.clear()
        self.status.clear()
        text = self.input.toPlainText().strip()
        if text:
            self.job = backend.Job(text, tone, dict(self.config))
            threading.Thread(target=self.work, args=(self.job,), daemon=True).start()
        self.update_buttons()

    def work(self, job):
        result = error = ""
        setup = False
        try:
            result = job.run()
        except backend.RephraseError as e:
            error, setup = str(e), isinstance(e, backend.SetupError)
        except Exception as e:
            error = f"Unexpected error: {e}"
        self.finished.emit(job, result, error, setup)

    def finish(self, job, result, error, setup):
        if job is self.job:  # otherwise a newer request has taken over
            self.job = None
            self.status.setText(error)
            self.output.setPlainText(result)
            self.update_buttons()
            if setup:
                self.show_settings(error)

    def copy(self):
        QApplication.clipboard().setText(self.output.toPlainText())
        self.status.setText("Copied")

    def replace(self):
        self.copy()
        target = self.target
        if desktop.is_terminal(target):
            self.status.setText(desktop.TERMINAL_HINT)
            return
        if not desktop.can_type_into(target):
            self.status.setText("Copied. That app runs as administrator, so paste it yourself.")
            return
        self.hide()
        in_front = lambda: desktop.active_window() == target
        if desktop.focus(target) and wait(in_front, 1.2):
            desktop.release_keys(wait)
            wait(lambda: False, 0.08)
            if in_front() and desktop.press("ctrl", "v"):
                return
        self.show()
        self.status.setText("Copied. Press Ctrl+V where you want it.")


class App(QObject):
    hotkey = Signal()

    def __init__(self, name):
        super().__init__()
        self.reading = False
        self.popup = Popup()
        self.hotkey.connect(self.open_selection)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(name)  # left over after a crash
        self.server.listen(name)
        self.server.newConnection.connect(self.on_connection)

        self.menu = QMenu()
        self.menu.addAction("Open", lambda: self.popup.open())
        self.menu.addAction("Settings", self.open_settings)
        self.menu.addAction("Quit", self.quit)
        self.tray = QSystemTrayIcon(icon(), self)
        self.tray.setToolTip("Rephrase")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_tray)
        self.tray.show()

        keys = self.popup.config["hotkey"]
        self.hotkey_error = desktop.register_hotkey(keys, self.hotkey.emit)
        if self.hotkey_error:
            self.tray.showMessage(
                "Rephrase", f"{self.hotkey_error} Set another “hotkey” in {backend.CONFIG_PATH}")
        elif WINDOWS:
            self.tray.setToolTip(f"Rephrase ({keys})")

    def open_settings(self):
        self.popup.show_settings()
        self.popup.open()

    def on_tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.popup.open()

    def on_connection(self):
        socket = self.server.nextPendingConnection()
        socket.readyRead.connect(lambda: self.run(bytes(socket.readAll()).decode()))

    def run(self, command):
        if command == "--quit":
            self.quit()
        elif command == "--selection":
            self.open_selection()
        elif command != "--background":
            self.popup.open()

    def open_selection(self):
        if self.reading:
            return
        if desktop.active_window() == int(self.popup.winId()):
            self.popup.open()
            return
        self.reading = True
        try:
            text = desktop.read_selection(QApplication.clipboard(), wait)
        finally:
            self.reading = False
        self.popup.open(text.strip())

    def quit(self):
        if self.popup.job:
            self.popup.job.cancel()
        self.tray.hide()
        self.server.close()
        self.popup.hide()
        # Not quit(): that can hang on an open window that refuses to close, as the popup does.
        QApplication.exit(0)


def tell_running(name, command):
    """Hand the command to a copy that is already running. False if there is none."""
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(500):
        return False
    desktop.allow_focus()
    socket.write(command.encode())
    socket.waitForBytesWritten(1000)
    if command == "--quit":
        socket.waitForDisconnected(5000)
    return True


def self_test(path):
    app = App(f"rephrase-self-test-{os.getpid()}")
    app.popup.open("self test")
    lines = {
        "popup": app.popup.isVisible() and app.popup.input.toPlainText() == "self test",
        "icon": not icon().isNull(),
        "server": app.server.isListening(),
        "hotkey": not app.hotkey_error,
    }
    clipboard = QApplication.clipboard()
    clipboard.setText("rephrase ✓")
    lines["clipboard"] = wait(lambda: clipboard.text() == "rephrase ✓", 2)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(f"{name}: {'ok' if ok else 'FAILED'}\n" for name, ok in lines.items())
    app.quit()
    return 0 if all(lines.values()) else 1


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "--open"
    if WINDOWS:  # otherwise the taskbar shows the icon of Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("io.github.rephrase.Rephrase")
    qt = QApplication(sys.argv[:1])
    qt.setApplicationName("rephrase")
    qt.setWindowIcon(icon())
    qt.setQuitOnLastWindowClosed(False)
    if command == "--self-test":
        return self_test(sys.argv[2])
    name = f"rephrase-{getpass.getuser()}"
    if tell_running(name, command) or command == "--quit":
        return 0
    app = App(name)
    app.run(command)
    return qt.exec()


if __name__ == "__main__":
    sys.exit(main())
