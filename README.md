# open_photo_booth

A tiny macOS "take a break" timer. For the length of a work session you choose, it opens
**Photo Booth** every 40 minutes — but only when you're alone at your desk.

Every interval it quietly snaps one webcam frame, asks **Gemini** how many people are in view, and:

- **exactly 1 person** (you, alone) → opens Photo Booth and restarts the clock
- **0 people** (you stepped away) or **2+** (someone's with you) → waits 5 minutes and checks again

The webcam frame is grabbed silently with [`imagesnap`](https://github.com/rharder/imagesnap) — Photo
Booth is only ever *opened*, never used to take the detection photo. Counting is done by
`gemini-3.5-flash` via the Gemini Developer API with reasoning disabled and a JSON-constrained reply.

> Note: the model only *counts* people; it can't verify the single person is specifically you.

## Setup

```sh
# 1. Webcam capture CLI
brew install imagesnap

# 2. uv (runs the script with its deps, no manual pip install)
#    https://docs.astral.sh/uv/  ->  curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. Gemini API key — get one at https://aistudio.google.com/app/api-keys
#    Stored in the macOS Keychain, never in a file:
security add-generic-password -a "$USER" -s open_photo_booth_gemini -w "YOUR_API_KEY" -U
```

The script resolves the key from `$GEMINI_API_KEY` first, then the Keychain entry above.

## Usage

```sh
uv run photo_booth_timer.py --hours 4    # run a 4-hour work session, then stop
uv run photo_booth_timer.py              # run until you Ctrl-C
uv run photo_booth_timer.py --self-test  # one capture + count right now, then exit
```

First run pops a macOS camera-permission prompt for your terminal — click **Allow** once.

### Double-click launcher (optional)

Create a `Start Photo Booth Timer.command` file, make it executable (`chmod +x`), and double-click it
to launch from Finder. It asks how many hours you want to work, then runs the session in a Terminal
window you can watch (close it or Ctrl-C to stop):

```sh
#!/bin/zsh
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
echo -n "How many hours do you want to work on? "
read HOURS
exec uv run "/full/path/to/photo_booth_timer.py" --hours "$HOURS"
```

## Config

Knobs at the top of `photo_booth_timer.py`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `WORK_INTERVAL_MIN` | `40` | minutes between break prompts |
| `RETRY_INTERVAL_MIN` | `5` | minutes to wait when not alone |
| `MODEL` | `gemini-3.5-flash` | Gemini model id |
| `KEYCHAIN_SERVICE` | `open_photo_booth_gemini` | Keychain entry holding the API key |
