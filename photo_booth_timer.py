#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["google-genai"]
# ///
"""People-aware Photo Booth break timer.

For the length of a work session you choose (in hours), every WORK_INTERVAL_MIN minutes this snaps a
silent webcam photo (via imagesnap), asks Gemini how many people are in frame, and opens Photo Booth
only if you're alone (exactly 1 person). If anyone else is there -- or you've stepped away -- it waits
RETRY_INTERVAL_MIN minutes and rechecks, repeating until you're alone, then opens Photo Booth and
restarts the clock. When the session's hours are up it exits.

Uses the Gemini Developer API (AI Studio), model gemini-3.5-flash, with reasoning off and a
server-enforced JSON schema. The API key is read from (in order): the GEMINI_API_KEY env var, then the
macOS Keychain (service "open_photo_booth_gemini") -- it is never stored in this file. One-time setup:
    brew install imagesnap
    security add-generic-password -a "$USER" -s open_photo_booth_gemini -w "<YOUR_KEY>" -U

Run it:
    uv run photo_booth_timer.py --hours 4    # run a 4-hour work session
    uv run photo_booth_timer.py              # runs until you stop it (Ctrl-C)
    uv run photo_booth_timer.py --self-test  # one capture+count right now, then exit
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime

from google import genai
from google.genai import types

# ---- editable config -------------------------------------------------------
WORK_INTERVAL_MIN = 40           # minutes between break prompts
RETRY_INTERVAL_MIN = 5           # minutes to wait when not alone (or away)
MODEL = "gemini-3.5-flash"
KEYCHAIN_SERVICE = "open_photo_booth_gemini"  # where the API key lives in macOS Keychain
# ----------------------------------------------------------------------------

PROMPT = (
    "Count the number of distinct people in this webcam photo who are facing toward the camera. "
    "A person counts only if their face is turned toward the camera (eyes/face visible). "
    "Do NOT count anyone whose head is turned away or facing in another direction. "
    "Reply with just the integer count."
)

# Force a single integer field so the reply is always parseable.
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {"people": {"type": "INTEGER"}},
    "required": ["people"],
}


def log(message: str) -> None:
    """Print a timestamped line to the visible Terminal."""
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def get_api_key() -> str:
    """Resolve the Gemini API key from $GEMINI_API_KEY, then the macOS Keychain. Never hard-coded here."""
    import os

    env = os.environ.get("GEMINI_API_KEY")
    if env:
        return env
    try:
        return subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    except subprocess.CalledProcessError:
        raise SystemExit(
            f"No API key found. Set $GEMINI_API_KEY, or store one in Keychain:\n"
            f'    security add-generic-password -a "$USER" -s {KEYCHAIN_SERVICE} -w "<YOUR_KEY>" -U'
        )


def capture_photo() -> bytes:
    """Grab one frame from the Mac camera as JPEG bytes -- silent, no Photo Booth window."""
    with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
        # -w 1: 1s warmup so auto-exposure settles; -q: quiet.
        subprocess.run(["imagesnap", "-w", "1", "-q", tmp.name], check=True)
        tmp.seek(0)
        return tmp.read()


def count_people(jpeg: bytes) -> int:
    """Ask Gemini how many people are in the frame. Returns the integer count."""
    client = genai.Client(api_key=get_api_key())
    config = types.GenerateContentConfig(
        temperature=0,
        max_output_tokens=256,
        response_mime_type="application/json",
        response_schema=RESPONSE_SCHEMA,
        # Reasoning off: a head-count needs none, and hidden reasoning otherwise eats the token budget.
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    )
    contents = [
        types.Part.from_text(text=PROMPT),
        types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"),
    ]
    response = client.models.generate_content(model=MODEL, contents=contents, config=config)
    return int(json.loads(response.text)["people"])


def open_photo_booth() -> None:
    subprocess.run(["open", "-a", "Photo Booth"], check=True)


def wait_until_alone() -> None:
    """Capture+count on a RETRY_INTERVAL loop until exactly one person is present, then open Photo Booth."""
    while True:
        try:
            n = count_people(capture_photo())
        except Exception as exc:  # never let the loop die on a camera/API hiccup
            log(f"check failed ({exc!r}) -- retrying in {RETRY_INTERVAL_MIN} min")
            time.sleep(RETRY_INTERVAL_MIN * 60)
            continue

        if n == 1:
            log("detected 1 person (you're alone) -- opening Photo Booth")
            open_photo_booth()
            return
        reason = "nobody in frame" if n == 0 else f"{n} people in frame"
        log(f"detected {reason} -- waiting {RETRY_INTERVAL_MIN} min and rechecking")
        time.sleep(RETRY_INTERVAL_MIN * 60)


def main() -> int:
    parser = argparse.ArgumentParser(description="People-aware Photo Booth break timer.")
    parser.add_argument("--hours", type=float, default=None,
                        help="Length of the work session in hours. Omit to run until stopped.")
    parser.add_argument("--self-test", action="store_true",
                        help="Capture one photo, count people, print the result, and exit.")
    args = parser.parse_args()

    if args.self_test:
        log("self-test: capturing one photo and counting people...")
        log(f"self-test result: {count_people(capture_photo())} person(s) detected")
        return 0

    deadline = time.monotonic() + args.hours * 3600 if args.hours else None
    if deadline:
        log(f"started a {args.hours:g}-hour session -- break every {WORK_INTERVAL_MIN} min when you're alone")
    else:
        log(f"started (runs until stopped) -- break every {WORK_INTERVAL_MIN} min when you're alone")

    while deadline is None or time.monotonic() < deadline:
        if deadline:
            mins_left = (deadline - time.monotonic()) / 60
            log(f"next check in {WORK_INTERVAL_MIN} min ({mins_left:.0f} min left in session)")
        else:
            log(f"next check in {WORK_INTERVAL_MIN} min")
        time.sleep(WORK_INTERVAL_MIN * 60)
        if deadline and time.monotonic() >= deadline:
            break
        wait_until_alone()

    log("work session complete -- goodbye")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("stopped")
        sys.exit(0)
