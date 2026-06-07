#!/bin/bash
# Launch the Price Level Alert + Push widget (sends iPhone alerts via ntfy.sh)
# using the project's virtualenv. The venv is built from Homebrew Python
# (modern Tk 9), which renders correctly on current macOS.
cd "$(dirname "$0")" || exit 1
exec .venv/bin/python level_alert_and_notification.py
