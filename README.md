# Rephrase

Fix or change the tone of any text on your Ubuntu desktop, without opening a chat tab.
Select text, press **Super+R**, pick a tone, and put the result back where it came from.

![The Rephrase popup, with a draft, eight tone buttons and the rewritten text](docs/screenshot.png)

- Works on selected text from any app, or on text you paste in
- Eight styles: Fix grammar, Keep style, Professional, Friendly, Polite, Shorter, Email, To English
- Turns items into bullet points, and steps into a numbered list, when that reads better
- Keeps your language: Hindi stays Hindi, and Hinglish stays Hinglish
- Uses your Claude Code login, so there is no API key to set up

## Install

You need:

- Ubuntu with GNOME, in an **X11** session. On Wayland, choose "Ubuntu on Xorg" at the login screen.
  Tested on Ubuntu 22.04.
- [Claude Code](https://code.claude.com), installed and logged in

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
Anthropic through your Claude login, and counts towards your plan's usage. Rephrase keeps no history.

## Settings

To change the model, edit `~/.config/rephrase/config.json`, then quit Rephrase from its top-bar
menu and open it again:

```json
{"model": "claude-sonnet-5-6", "effort": "low"}
```

To change the tones, edit `TONES` in `src/backend.py` and run `./install.sh`.

## How it works

| File | What it does |
|---|---|
| `src/rephrase.py` | The popup, the top-bar icon and the command line (GTK 3) |
| `src/backend.py` | The tones, the prompt and the call to the `claude` command |
| `src/x11.py` | Finds the active window and presses Ctrl+V for Replace |
| `install.sh`, `uninstall.sh` | Set everything up for your user, and undo it |

Super+R runs `rephrase.py --selection`, which hands over to the copy that is already running. It
reads the selected text, and asks Claude for a rewrite only once you choose a style or press Enter.

## Tests

```bash
python3 tests/test_backend.py          # offline
python3 tests/test_backend.py --live   # also sends sample texts to Claude
```

## Licence

[MIT](LICENSE)
