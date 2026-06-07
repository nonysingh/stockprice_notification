# Price Level Alert

A small always-on-top desktop widget for macOS. You give it one or more
tickers and a few price levels to watch for each. It shows a card per ticker
with your levels next to the live price, and **the moment the price reaches a
level it latches and starts flashing** so you don't miss it. Click a flashing
level to acknowledge it and stop the flash.

Prices come from your own Robinhood account (read-only quotes) via
[`robin_stocks`](https://github.com/jmfernandes/robin_stocks) and refresh once
a minute.

> **Scripts in this repo:**
> - `level_alert.py` — the interactive widget this README focuses on.
> - `level_alert_and_notification.py` — same widget **plus iPhone push
>   notifications** via ntfy.sh when a level is reached. See
>   [iPhone push notifications](#iphone-push-notifications-notifying-script).
> - `fib_watcher.py` — an earlier variant with a hardcoded watchlist and
>   Fibonacci labels.
>
> The setup below works for all three.

---

## Requirements

- **macOS** (these instructions assume it; the script itself is cross-platform)
- **[Homebrew](https://brew.sh)** — used to install a Python with a modern Tk
- A **Robinhood account**

### Why Homebrew Python?

The widget uses Tkinter for its window. Apple's *system* Tk (8.5) is deprecated
and renders a **blank white window** on current macOS. pyenv-built Pythons are
often compiled **without** Tk at all (`No module named '_tkinter'`). The
reliable fix is Homebrew's Python, which links a modern Tk (9.x).

---

## One-time setup

From the project directory (`stockprice_flasher`):

```bash
# 1. Install Homebrew Python 3.12 with Tk support
brew install python-tk@3.12 python@3.12

# 2. Create a virtualenv from that Python (it inherits the modern Tk)
/opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv

# 3. Install dependencies into the venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

Verify Tk and the dependency are both available:

```bash
.venv/bin/python -c "import tkinter, robin_stocks; print('Tk', tkinter.TkVersion, '+ robin_stocks OK')"
# Expected: Tk 9.0 + robin_stocks OK
```

---

## Running it

```bash
./run.sh
```

(or, equivalently, `.venv/bin/python level_alert.py`)

You'll be walked through everything in the **Terminal first**, then the window
appears:

1. **Set up your watchlist.** Type a ticker, then its price levels
   (comma- or space-separated). Press Enter on a blank ticker line to finish.

   ```
   Ticker (blank to finish): RKLB
     Price levels for RKLB (e.g. 122.5, 128, 131.65): 114, 120, 123
   Ticker (blank to finish):
   ```

2. **Log in to Robinhood.** Enter your email and password. The **first** login
   may ask for an MFA / device-approval code. After that the session token is
   cached (in `~/.tokens`) so later runs are silent.

   To skip the email/password prompts, set environment variables before
   launching:

   ```bash
   export RH_USER="you@example.com"
   export RH_PASS="your-password"
   ./run.sh
   ```

3. **Watch the window.** Each level shows `watching`. When the live price
   **touches or crosses** a level, that row flips to `REACHED` and flashes
   orange. **Click a flashing row** to mark it `hit ✓` and stop the flash.

---

## How "reached" is decided

A level latches ON when either:

- the live price comes within **`PROXIMITY`** dollars of it (a "touch"), or
- consecutive price readings **straddle** it (a "cross") — so a level the price
  pokes through between two refreshes still triggers.

Once latched, a level keeps flashing until you click it.

---

## iPhone push notifications (notifying script)

`level_alert_and_notification.py` does everything `level_alert.py` does **and**
sends a push notification to your iPhone the moment a level is reached — once
per level, so you won't be spammed on every refresh. It uses the free
[ntfy.sh](https://ntfy.sh) service (no account needed).

### One-time push setup

1. **Install the ntfy app** on your iPhone (App Store, free).
2. **Set your secret base topic.** Edit this line near the top of
   `level_alert_and_notification.py`:

   ```python
   NTFY_TOPIC_BASE = "stk-hss"   # <-- your secret base topic
   ```

   Anyone who knows a topic can read its alerts, so pick something
   hard to guess (e.g. add a random suffix like `stk-hss-9f3kx72q`).
3. **Subscribe to each ticker's topic** in the ntfy app. The script uses
   **one topic per ticker**, named `<base>-<ticker>` (lowercase). For base
   `stk-hss` and tickers RKLB/ONDS, subscribe to `stk-hss-rklb` and
   `stk-hss-onds`. The script **prints the exact topics at startup**, so you
   can just copy them from the Terminal.

To check delivery without waiting for a real alert, subscribe to any topic
(e.g. `stk-hss-test`) and send a test:

```bash
curl -H "Title: Test" -d "ntfy is working" https://ntfy.sh/stk-hss-test
```

### Run the notifying script

```bash
./run_notify.sh
```

(or `.venv/bin/python level_alert_and_notification.py`)

Same flow as the basic script — watchlist, then Robinhood login — except it
also prints your ntfy topics and pushes an alert whenever a level is reached.

### Push settings

Editable near the top of `level_alert_and_notification.py`:

| Setting           | Default                      | Meaning                                   |
| ----------------- | ---------------------------- | ----------------------------------------- |
| `NOTIFY`          | `True`                       | Set `False` to disable push entirely      |
| `NTFY_SERVER`     | `https://ntfy.sh`            | The ntfy server to publish to             |
| `NTFY_TOPIC_BASE` | `stk-hss`                    | Your secret base; topic = `<base>-<tkr>`  |
| `NTFY_PRIORITY`   | `high`                       | `urgent`/`high`/`default`/`low`/`min`     |
| `NTFY_TAGS`       | `chart_with_upwards_trend`   | Emoji shortcode shown on the alert        |

> Use `NTFY_PRIORITY = "urgent"` if you want alerts to break through Do Not
> Disturb / silent mode.

---

## Configuration

Edit the constants near the top of [`level_alert.py`](level_alert.py):

| Setting           | Default | Meaning                                          |
| ----------------- | ------- | ------------------------------------------------ |
| `PROXIMITY`       | `0.05`  | Dollars within which a level counts as "reached" |
| `REFRESH_SECONDS` | `60`    | How often prices refresh (60 = 1 minute)         |
| `COLUMNS`         | `3`     | How many ticker cards per row                    |
| `ALWAYS_ON_TOP`   | `True`  | Keep the window above other windows              |

The colors/fonts in the **THEME** section below those are also editable.

---

## Troubleshooting

- **Blank white window** — you're running with Apple's system Tk 8.5. Make sure
  you launch via the venv (`./run.sh` or `.venv/bin/python …`), which uses the
  Homebrew Python with Tk 9. Re-check with the verify command above.
- **`No module named '_tkinter'`** — you're using a Python (often pyenv) built
  without Tk. Use the Homebrew venv from the setup steps.
- **`No module named 'robin_stocks'`** — the dependency isn't in the venv. Run
  `.venv/bin/python -m pip install -r requirements.txt`.
- **`NotOpenSSLWarning` (urllib3 / LibreSSL)** — harmless; networking still
  works. Safe to ignore.
- **Login fails / MFA loops** — delete the cached token at `~/.tokens` and run
  again to re-authenticate.

---

## Notes

- The script only **reads** quotes from Robinhood; it never places trades.
- Your password is never written to disk by this script. `robin_stocks` caches
  only a session token under `~/.tokens`.
