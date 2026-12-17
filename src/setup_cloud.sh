#!/usr/bin/env bash
# Run once when preparing a Linux environment, from the VideoBook checkout.
set -euo pipefail
cd "$(dirname "$0")/.."

if command -v uv >/dev/null; then
    uv sync --locked --extra asr
else
    python3 -m venv .venv
    .venv/bin/python -m pip install -e '.[asr]'
fi

python=.venv/bin/python
"$python" -c 'import faster_whisper, imageio_ffmpeg, yt_dlp, playwright, webvtt, markdown, dotenv, youtube_transcript_api'
if ! "$python" -c 'import sys; sys.path.insert(0, "src"); from login_utils import find_chrome_exe; sys.exit(find_chrome_exe() is None)'; then
    "$python" -m playwright install chromium
fi
"$python" - <<'PY'
import sys
sys.path.insert(0, "src")
from login_utils import find_chrome_exe
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    executable = find_chrome_exe(p)
    if not executable:
        raise SystemExit("Install Chrome or Playwright Chromium before publishing the environment")
    browser = p.chromium.launch(executable_path=executable, headless=True)
    print("Browser:", executable, browser.version)
    browser.close()
PY

command -v git
command -v gio || echo "Missing gio (libglib2.0-bin). Temporary files will be retained." >&2
"$python" -m unittest discover -s tests
