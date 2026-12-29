#!/usr/bin/python3
"""Rephrase: a top-bar icon and popup that rewrites text in a chosen tone.

rephrase.py               start, and open the popup
rephrase.py --selection   open the popup with the selected text
rephrase.py --background  start with only the top-bar icon
"""
import os
import sys
import threading

os.environ["GDK_BACKEND"] = "x11"  # needed for the selection, the icon and pasting
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import backend
import x11

ICON = "accessories-text-editor-symbolic"


class Popup(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Rephrase", icon_name="rephrase")
        self.set_default_size(520, 480)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.config = backend.load_config()
        self.job = None
        self.target = 0  # the window to paste into

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=12)
        self.add(box)
        self.input = self.add_text(box, "Your text")
        self.input.get_buffer().connect("changed", self.on_input_changed)

        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4,
                           min_children_per_line=4, homogeneous=True)
        self.tones = {}
        for number, (key, (label, *_)) in enumerate(backend.TONES.items(), 1):
            button = Gtk.Button(label=label, tooltip_text=f"Alt+{number}")
            button.connect("clicked", lambda _b, k=key: self.rephrase(k))
            flow.add(button)
            button.get_parent().set_can_focus(False)
            self.tones[key] = button
        box.pack_start(flow, False, False, 0)
        self.hint = Gtk.Label(xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER)
        box.pack_start(self.hint, False, False, 0)
        self.mark_tone()

        self.output = self.add_text(box, "Result")
        self.output.get_buffer().connect("changed", lambda *_: self.update_buttons())

        row = Gtk.Box(spacing=8)
        self.spinner = Gtk.Spinner()
        self.status = Gtk.Label(xalign=0, wrap=True, max_width_chars=30)
        self.copy_button = Gtk.Button(label="Copy")
        self.copy_button.connect("clicked", self.on_copy)
        self.replace_button = Gtk.Button(label="Replace")
        self.replace_button.get_style_context().add_class("suggested-action")
        self.replace_button.connect("clicked", self.on_replace)
        row.pack_start(self.spinner, False, False, 0)
        row.pack_start(self.status, True, True, 0)
        row.pack_end(self.replace_button, False, False, 0)
        row.pack_end(self.copy_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        box.show_all()

        self.connect("delete-event", lambda *_: self.dismiss())
        self.connect("key-press-event", self.on_key)
        self.update_buttons()

    def add_text(self, box, title):
        label = Gtk.Label(label=title, xalign=0)
        label.get_style_context().add_class("dim-label")
        view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False, left_margin=8,
                            right_margin=8, top_margin=8, bottom_margin=8)
        label.set_mnemonic_widget(view)
        scroll = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN)
        scroll.add(view)
        box.pack_start(label, False, False, 0)
        box.pack_start(scroll, True, True, 0)
        return view

    @staticmethod
    def text_of(view):
        b = view.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

    def open(self, text=None):
        """Show the popup. text replaces the draft; None keeps what is there.

        An empty text clears an old draft, so that it cannot be pasted into
        another window, unless the user is working in the popup itself.
        """
        own = self.get_window().get_xid() if self.get_window() else 0
        active = x11.active_window()
        if active != own:
            self.target = active
        if text or (text is not None and active != own):
            self.output.get_buffer().set_text("")
            self.input.get_buffer().set_text(text)
        self.realize()
        self.show()
        # With a fresh time from the X server, GNOME focuses the window
        # instead of announcing that it "is ready".
        self.present_with_time(GdkX11.x11_get_server_time(self.get_window()))
        self.input.grab_focus()
        self.update_buttons()

    def dismiss(self):
        self.stop_job()
        self.hide()
        return True

    def on_key(self, _w, event):
        focus = self.get_focus()
        # An input method, such as one for Hindi, may need the key to finish a word.
        if isinstance(focus, Gtk.TextView) and focus.im_context_filter_keypress(event):
            return True
        control = event.state & Gdk.ModifierType.CONTROL_MASK
        if event.keyval == Gdk.KEY_Escape:
            return self.dismiss()
        if event.state & Gdk.ModifierType.MOD1_MASK:  # Alt+1, Alt+2, ...
            number = event.keyval - Gdk.KEY_1
            if 0 <= number < len(self.tones):
                self.rephrase(list(self.tones)[number])
                return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if event.state & Gdk.ModifierType.SHIFT_MASK:
                return False  # a new line
            if isinstance(focus, Gtk.Button) and not control:
                return False  # press that button
            self.next_step(replace=control)
            return True
        return False

    def next_step(self, replace):
        """Enter: rephrase first, then copy or replace once there is a result."""
        if self.job:
            return
        if not self.text_of(self.output).strip():
            self.rephrase(self.config["tone"])
        elif replace and self.target:
            self.on_replace()
        else:
            self.copy_result()
            self.focus_target()
            self.hide()

    def on_input_changed(self, *_):
        self.stop_job()
        self.status.set_text("")
        self.output.get_buffer().set_text("")
        self.update_buttons()

    def mark_tone(self):
        for key, button in self.tones.items():
            selected = key == self.config["tone"]
            style = button.get_style_context()
            (style.add_class if selected else style.remove_class)("suggested-action")
            button.set_label(("✓ " if selected else "") + backend.TONES[key][0])

    def update_hint(self):
        """Say what Enter will do next."""
        tone = f"<b>{GLib.markup_escape_text(backend.TONES[self.config['tone']][0])}</b>"
        if self.job:
            hint = f"Rewriting with {tone}…"
        elif self.text_of(self.output).strip():
            hint = "Press <b>Enter</b> to copy and close"
            if self.target:
                hint += ", or <b>Ctrl+Enter</b> to replace"
        elif self.text_of(self.input).strip():
            hint = f"Press <b>Enter</b> to rephrase with {tone}"
        else:
            hint = f"Type or paste text, then press <b>Enter</b> to rephrase with {tone}"
        self.hint.set_markup(hint)

    def update_buttons(self):
        ready = bool(self.text_of(self.output).strip()) and self.job is None
        self.copy_button.set_sensitive(ready)
        self.replace_button.set_sensitive(ready and bool(self.target))
        self.update_hint()

    def stop_job(self):
        if self.job:
            self.job.cancel()
            self.job = None
        self.spinner.stop()

    def rephrase(self, tone):
        """Select the tone, and rewrite the draft with it if there is one."""
        self.input.grab_focus()  # so that Enter does the next step, not this button again
        self.stop_job()
        if tone != self.config["tone"]:
            self.config["tone"] = tone
            try:
                backend.save_config(self.config)
            except OSError:
                pass  # only the remembered tone is lost
            self.mark_tone()
        self.output.get_buffer().set_text("")
        self.status.set_text("")
        text = self.text_of(self.input).strip()
        if not text:
            self.update_buttons()
            return
        self.spinner.start()
        self.job = backend.Job(text, tone, dict(self.config))
        self.update_buttons()
        threading.Thread(target=self.work, args=(self.job,), daemon=True).start()

    def work(self, job):
        result = error = None
        try:
            result = job.run()
        except backend.RephraseError as e:
            error = str(e)
        except Exception as e:
            error = f"Unexpected error: {e}"
        GLib.idle_add(self.finish, job, result, error)

    def finish(self, job, result, error):
        if job is self.job:  # otherwise a newer request has taken over
            self.stop_job()
            self.status.set_text(error or "")
            self.output.get_buffer().set_text(result or "")
            self.update_buttons()
        return False

    def copy_result(self):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.text_of(self.output), -1)
        clipboard.store()

    def on_copy(self, *_):
        self.copy_result()
        self.status.set_text("Copied")

    def on_replace(self, *_):
        self.copy_result()
        if x11.is_terminal(self.target):
            self.status.set_text("Copied. Paste in the terminal with Ctrl+Shift+V.")
            return
        if not self.focus_target():
            self.status.set_text("Copied. The original window is closed.")
            return
        self.hide()
        GLib.timeout_add(60, self.paste_when_focused, self.target, [20])

    def focus_target(self):
        """Go back to the window the user came from. False if it is closed."""
        window = self.target and GdkX11.X11Window.foreign_new_for_display(
            Gdk.Display.get_default(), self.target)
        if not window:
            return False
        window.focus(GdkX11.x11_get_server_time(self.get_window()))
        return True

    def paste_when_focused(self, target, tries):
        if x11.active_window() == target:
            GLib.timeout_add(80, self.paste, target)
            return False
        tries[0] -= 1
        if tries[0] > 0:
            return True
        self.paste_failed()
        return False

    def paste(self, target):
        if x11.active_window() != target or not x11.send_ctrl_v():
            self.paste_failed()
        return False

    def paste_failed(self):
        self.show()
        self.status.set_text("Copied. Press Ctrl+V where you want it.")


GLib.set_prgname("rephrase")  # lets GNOME match the window to its launcher


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.rephrase.Rephrase",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.popup = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()  # keep running in the top bar while the popup is hidden
        self.popup = Popup(self)
        self.icon = Gtk.StatusIcon(icon_name=ICON, title="Rephrase", tooltip_text="Rephrase")
        self.icon.connect("activate", lambda *_: self.popup.open())
        self.icon.connect("popup-menu", self.on_menu)
        self.menu = Gtk.Menu()
        for label, action in (("Open", lambda *_: self.popup.open()),
                              ("Rephrase selected text", lambda *_: self.open_selection()),
                              ("Quit", lambda *_: self.leave())):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", action)
            self.menu.append(item)
        self.menu.show_all()

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        if "--quit" in args:
            self.leave()
        elif "--selection" in args:
            self.open_selection()
        elif "--background" not in args:
            self.popup.open()
        return 0

    def open_selection(self):
        # Selected text is in the X11 PRIMARY selection; nothing needs to be copied.
        Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY).request_text(
            lambda _c, text, *_: self.popup.open((text or "").strip()))

    def on_menu(self, _icon, button, time):
        self.menu.popup(None, None, None, None, button, time)

    def leave(self):
        self.popup.stop_job()
        self.quit()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
