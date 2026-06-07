#!/bin/bash
# Launch the Price Level Alert widget using the project's virtualenv.
# The venv is built from Homebrew Python (modern Tk 9), which renders
# correctly on current macOS -- the system Python's Tk 8.5 shows a blank window.
cd "$(dirname "$0")" || exit 1
exec .venv/bin/python level_alert.py
