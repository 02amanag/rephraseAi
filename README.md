# Rephrase

Fix or change the tone of any text on your Ubuntu or Windows desktop, without opening a chat tab.
Select text, press **Super+R** (**Ctrl+Alt+R** on Windows), pick a tone, and put the result back where it came from.

![The Rephrase popup, with a draft, eight tone buttons and the rewritten text](docs/screenshot.png)

- Works on selected text from any app, or on text you paste in
- Eight styles: Fix grammar, Keep style, Professional, Friendly, Polite, Shorter, Email, To English
- Turns items into bullet points, and steps into a numbered list, when that reads better
- Keeps your language: Hindi stays Hindi, and Hinglish stays Hinglish
- Uses your own Claude Code sign-in or your own Anthropic API key, whichever you choose in Settings

## Install on Ubuntu

You need:

- Ubuntu with GNOME, in an **X11** session. On Wayland, choose "Ubuntu on Xorg" at the login screen.
  Tested on Ubuntu 22.04.
- [Claude Code](https://code.claude.com), signed in, or an [Anthropic API key](https://platform.claude.com)

Then, in a copy of this repository:

```bash
./install.sh
```

This needs no sudo. It adds Rephrase to Show Applications, sets the Super+R shortcut, and starts
the top-bar icon now and at every login.

| To | Run |
|---|---|
| Install without starting at login | `./install.sh --no-autostart` |
| Use another shortcut | `REPHRASE_KEY='<Control><Alt>r' ./install.sh` |
| Update | `git pull && ./install.sh` |
| Remove everything | `./uninstall.sh` |

## Install on Windows

> The Windows version is new and still being tested.

You need 64-bit Windows 10 (1809 or later) or 11, and either [Claude Code](https://code.claude.com),
signed in, or an [Anthropic API key](https://platform.claude.com).

1. In PowerShell, install [Python](https://www.python.org) if you do not have it, then open a new
   PowerShell window:

   ```powershell
   winget install Python.Python.3.12
   ```

2. Download and install Rephrase:

   ```powershell
   cd $HOME
   curl.exe -Lo rephrase.zip https://github.com/02amanag/rephraseAi/archive/refs/heads/windows.zip
   tar -xf rephrase.zip
   cd rephraseAi-windows
   py install_windows.py
   ```

Rephrase is then in the Start menu and the tray, and starts when you sign in. It needs no
administrator rights. In that same folder:

| To | Run |
|---|---|
| Install without starting at sign-in | `py install_windows.py --no-autostart` |
| Update | Step 2 again |
| Remove everything | `py install_windows.py --uninstall` |

There is also an installer, `RephraseSetup.exe`, in the **windows** runs on the Actions tab (you need
to be signed in to GitHub). It is not signed, so Smart App Control blocks it, and other PCs warn
about an unknown publisher. To build it yourself, run `packaging\windows\build.ps1`.

How Windows differs:

- The shortcut is **Ctrl+Alt+R**, because Windows uses Win+R itself. To change it, set `"hotkey"`
  in the settings file, for example `"Ctrl+Shift+F9"`.
- Windows cannot hand over selected text directly, so Rephrase presses Ctrl+C for you and then
  puts your clipboard back. It does not do this in terminals, where Ctrl+C stops programs. It
  cannot recognise a terminal inside another app, such as VS Code, so copy and paste there.
- Some editors, such as VS Code, copy the whole line when nothing is selected, so the popup may
  open with that line.
- If you open the popup from the tray, use Copy: Rephrase then does not know where to paste.
- Rephrase cannot read from or paste into apps that run as administrator.

## Connect to Claude

If Rephrase finds nothing to use, Settings opens the first time you open the popup. To change your
choice later, click **Settings** in the popup or in the icon's menu.

| Choice | What you need | Who pays |
|---|---|---|
| Claude Code | Claude Code on this computer. Run `claude auth login` in a terminal to sign in | Counts towards your Claude plan |
| API key | A key from [platform.claude.com](https://platform.claude.com). Claude Code is not needed | Anthropic bills your API account, separately from any plan |

Rephrase checks your choice when you save it. This cannot tell whether an API account has credit left.

Your API key is stored in the `api-key` file next to the settings file, and is sent only to Anthropic.
On Windows it is encrypted for your Windows user. On Ubuntu it is not encrypted, but only your user can
read the file. **Remove key** in Settings deletes it, and so does uninstalling.

## Use

1. Select text in any app and press **Super+R**. You can also click the pencil icon in the top bar,
   or open Rephrase from Show Applications, and paste text in.
2. Click a tone.
3. Click **Replace** to paste the result over the selected text, or **Copy** to paste it yourself.
   In terminals, Replace only copies.

| Style | What it does |
|---|---|
| Fix grammar | Corrects mistakes only |
| Keep style | Makes the text clearer, with the same tone and layout |
| Professional, Friendly, Polite, Shorter | Changes the tone or length |
| Email | Adds a greeting, paragraphs and a sign-off |
| To English | Translates to natural English |

Fix grammar and Keep style never change the layout. The others may add a list or paragraphs.

### Without the mouse

Your last style is already selected (✓) when the popup opens, and the line under the styles
always says what Enter does next. So this is enough:
**Super+R → Enter → Enter → Ctrl+V**

| Key | What it does |
|---|---|
| Enter | Rephrase with the selected style. Once there is a result, copy it and close the popup |
| Ctrl+Enter | Once there is a result, replace the selected text directly |
| Alt+1 to Alt+8 | Rephrase with that style, and remember it |
| Shift+Enter | New line in the draft |
| Esc | Close the popup |

## Privacy

Nothing is sent until you choose a style or press Enter. The text in the popup then goes to
Anthropic, through Claude Code or with your API key. Rephrase keeps no history.

## Model and tones

To change the model, quit Rephrase from its icon's menu and open `~/.config/rephrase/config.json`
(`%APPDATA%\rephrase\config.json` on Windows). Change the `"model"` value, for example to
`"claude-sonnet-5-6"`, leave the other lines as they are, and open Rephrase again. The file appears
once you have saved Settings or changed the style.

To change the tones, edit `TONES` in `src/backend.py`, then install or build again.

## How it works

| File | What it does |
|---|---|
| `src/rephrase.py` | Ubuntu: the popup, the top-bar icon and the command line (GTK 3) |
| `src/rephrase_qt.py` | Windows: the same, with Qt. It also runs on Linux, for testing |
| `src/desktop_windows.py`, `src/desktop_linux.py` | What the Qt popup needs from each system: shortcut, selection, focus and paste |
| `src/backend.py` | The tones, the prompt, the settings and the calls to Claude Code or the API |
| `src/x11.py` | Linux: finds the active window and presses Ctrl+V for Replace |
| `install.sh`, `uninstall.sh` | Ubuntu: set everything up for your user, and undo it |
| `install_windows.py` | Windows: set everything up for your user, and undo it |
| `packaging/windows` | Builds the `.exe` installer |

On Ubuntu, Super+R runs `rephrase.py --selection`, which hands over to the copy that is already running. It
reads the selected text, and asks Claude for a rewrite only once you choose a style or press Enter.

## Tests

```bash
python3 tests/test_backend.py          # offline
python3 tests/test_backend.py --live   # also sends sample texts to Claude

pip install -r requirements.txt
python3 tests/test_desktop.py          # drives the Qt popup with real key presses for a few seconds
```

## Licence

[MIT](LICENSE). The Windows build also includes [other software](THIRD_PARTY.md).
