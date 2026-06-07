#!/usr/bin/env python3
"""
Price Level Alert + Push
------------------------
Same always-on-screen widget as level_alert.py: you type in one or more
tickers and a few price levels each, and a card per ticker shows your levels
next to the live price. When the price *reaches* a level (touches or crosses
it) that row latches ON and flashes until you click it.

THIS variant ALSO sends a push notification to your iPhone via ntfy.sh the
moment a level is reached -- once per level, so you won't get spammed every
refresh.

Push setup (one time):
    1. Install the free "ntfy" app on your iPhone (App Store).
    2. Pick a SECRET base topic and put it in NTFY_TOPIC_BASE below. Anyone
       who knows a topic can read its alerts, so make it hard to guess.
    3. This script uses ONE TOPIC PER TICKER: "<base>-<ticker>" (lowercase).
       In the ntfy app, subscribe to each ticker's topic, e.g. for base
       "abc123" and tickers RKLB/ONDS subscribe to "abc123-rklb" and
       "abc123-onds". The script prints the exact topics at startup.

Prices refresh every REFRESH_SECONDS (default 1 minute).

Requirements:
    pip install robin_stocks      # also pulls in 'requests', used for ntfy
    # On macOS use a Homebrew-Python venv so Tk renders (see README.md).

Login:
    The script logs into your Robinhood account locally via robin_stocks.
    Your password is never stored in this file. Provide credentials either
    as environment variables (RH_USER / RH_PASS) or type them when prompted.
    The first login may ask for an MFA / device-approval code; after that the
    session token is cached (in ~/.tokens) so subsequent runs are silent.
"""

# /// script
# requires-python = ">=3.11"
# dependencies = ["robin_stocks", "requests"]
# ///

import os
import queue
import getpass
import threading
import datetime as dt
import tkinter as tk

import requests
import robin_stocks.robinhood as rh

# ============================================================================
#  CONFIG
# ============================================================================
PROXIMITY = 0.05          # dollars -- a level counts as "reached" within this
REFRESH_SECONDS = 60      # 60 = 1 minute
COLUMNS = 3               # how many cards per row
ALWAYS_ON_TOP = True      # keep the window above other windows

# ----------------------------------------------------------------------------
#  NTFY PUSH NOTIFICATIONS  --  EDIT NTFY_TOPIC_BASE
# ----------------------------------------------------------------------------
NOTIFY          = True                  # set False to disable push entirely
NTFY_SERVER     = "https://ntfy.sh"     # public ntfy server
NTFY_TOPIC_BASE = "stk-hss"             # <-- your secret base topic
NTFY_PRIORITY   = "high"                # urgent | high | default | low | min
NTFY_TAGS       = "chart_with_upwards_trend"   # emoji shortcode shown on alert

# ============================================================================
#  THEME
# ============================================================================
BG        = "#0d1117"
CARD_BG   = "#161b22"
BORDER    = "#30363d"
TEXT      = "#e6edf3"
MUTED     = "#8b949e"
ACCENT    = "#58a6ff"
ROW_BG    = "#1c2330"
FLASH_BG  = "#f0a500"     # flash highlight color
FLASH_FG  = "#0d1117"
GOOD      = "#3fb950"

FONT      = "Helvetica Neue"


# ============================================================================
#  NTFY PUSH HELPERS
# ============================================================================
def ntfy_topic_for(symbol):
    """Per-ticker topic name, e.g. base 'abc123' + 'RKLB' -> 'abc123-rklb'."""
    return f"{NTFY_TOPIC_BASE}-{symbol.lower()}"


def _topic_is_configured():
    return NOTIFY and NTFY_TOPIC_BASE and "CHANGE-ME" not in NTFY_TOPIC_BASE


def send_push(symbol, level, price):
    """POST one alert to this ticker's ntfy topic. Network only -- safe to
    call from a background thread. Never raises; prints on failure."""
    if not _topic_is_configured():
        return
    topic = ntfy_topic_for(symbol)
    title = f"{symbol} reached ${level:,.2f}"
    body = f"{symbol} is now ${price:,.2f} -- your ${level:,.2f} level was reached."
    try:
        requests.post(
            f"{NTFY_SERVER}/{topic}",
            data=body.encode("utf-8"),
            headers={
                "Title": title,
                "Priority": NTFY_PRIORITY,
                "Tags": NTFY_TAGS,
            },
            timeout=10,
        )
    except Exception as e:
        print(f"[ntfy] failed to send alert for {symbol}: {e}")


def notify_async(symbol, level, price):
    """Fire a push without blocking the UI thread."""
    threading.Thread(
        target=send_push, args=(symbol, level, price), daemon=True
    ).start()


# ============================================================================
#  INPUT  --  ASK THE USER WHAT TO WATCH
# ============================================================================
def prompt_watchlist():
    """Interactively collect {symbol: [price_level, ...]} from the user.

    Type a ticker, then its price levels (space- or comma-separated).
    Press Enter on an empty ticker line to finish.
    """
    print("\nPrice Level Alert + Push -- set up your watchlist")
    print("Enter a ticker, then the price levels to watch for it.")
    print("Leave the ticker blank and press Enter when you're done.\n")

    watchlist = {}
    while True:
        sym = input("Ticker (blank to finish): ").strip().upper()
        if not sym:
            break

        raw = input(f"  Price levels for {sym} (e.g. 122.5, 128, 131.65): ")
        levels = []
        for chunk in raw.replace(",", " ").split():
            try:
                levels.append(float(chunk))
            except ValueError:
                print(f"    skipping '{chunk}' -- not a number")
        if not levels:
            print(f"  no valid levels for {sym}, skipping.\n")
            continue

        watchlist[sym] = sorted(set(levels))
        print(f"  watching {sym} at {', '.join(f'${l:,.2f}' for l in watchlist[sym])}\n")

    return watchlist


def print_push_setup(watchlist):
    """Tell the user exactly which ntfy topics to subscribe to."""
    if not _topic_is_configured():
        print("\n[ntfy] Push notifications are OFF.")
        print("       Set NTFY_TOPIC_BASE near the top of this script to a")
        print("       secret value (and install the ntfy iPhone app) to enable.\n")
        return
    print("\n[ntfy] Push notifications are ON. In the ntfy iPhone app,")
    print("       subscribe to these topics (one per ticker):")
    for sym in watchlist:
        print(f"         {sym:<8} ->  {ntfy_topic_for(sym)}")
    print()


# ============================================================================
#  PRICE FETCHING
# ============================================================================
def login():
    """Log into Robinhood locally. Reads RH_USER / RH_PASS env vars if set,
    otherwise prompts. Caches the session token so reruns don't re-ask."""
    user = os.environ.get("RH_USER") or input("Robinhood email: ")
    pw = os.environ.get("RH_PASS") or getpass.getpass("Robinhood password: ")
    # robin_stocks will prompt for an MFA / device-approval code if required.
    rh.login(username=user, password=pw, store_session=True)


def get_prices(symbols):
    """Return {symbol: float or None} for all symbols in one batch call.
    Uses extended-hours pricing when the market is closed."""
    try:
        raw = rh.get_latest_price(symbols, includeExtendedHours=True)
        out = {}
        for sym, p in zip(symbols, raw):
            try:
                out[sym] = float(p) if p else None
            except (TypeError, ValueError):
                out[sym] = None
        return out
    except Exception:
        return {s: None for s in symbols}


# ============================================================================
#  UI: ONE CARD PER TICKER
# ============================================================================
class TickerCard(tk.Frame):
    def __init__(self, parent, symbol, levels):
        super().__init__(
            parent, bg=CARD_BG,
            highlightbackground=BORDER, highlightthickness=1,
        )
        self.symbol = symbol
        # sort levels high -> low so they read top-to-bottom like a chart
        self.levels = sorted(levels, reverse=True)
        self.rows = []          # list of dicts per price level
        self.last_price = None  # previous reading, for crossing detection

        # --- header: symbol + live price -----------------------------------
        header = tk.Frame(self, bg=CARD_BG)
        header.pack(fill="x", padx=12, pady=(10, 6))

        tk.Label(
            header, text=symbol, bg=CARD_BG, fg=TEXT,
            font=(FONT, 18, "bold"),
        ).pack(side="left")

        self.price_lbl = tk.Label(
            header, text="-- --", bg=CARD_BG, fg=MUTED,
            font=(FONT, 16, "bold"),
        )
        self.price_lbl.pack(side="right")

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=12)

        # --- one row per price level ----------------------------------------
        body = tk.Frame(self, bg=CARD_BG)
        body.pack(fill="x", padx=8, pady=(6, 10))

        for price in self.levels:
            row = tk.Frame(body, bg=ROW_BG)
            row.pack(fill="x", pady=2)

            tag_lbl = tk.Label(
                row, text="watching", bg=ROW_BG, fg=MUTED,
                font=(FONT, 11), anchor="w", width=12,
            )
            tag_lbl.pack(side="left", padx=(8, 0), pady=4)

            price_lbl = tk.Label(
                row, text=f"${price:,.2f}", bg=ROW_BG, fg=TEXT,
                font=(FONT, 13), anchor="e",
            )
            price_lbl.pack(side="right", padx=(0, 8), pady=4)

            entry = {
                "level": price,
                "frame": row,
                "tag_lbl": tag_lbl,
                "price_lbl": price_lbl,
                "triggered": False,   # latches True once reached (resets on ack)
                "notified": False,    # latches True once pushed (never resets)
            }
            # click a triggered row to acknowledge and stop its flashing
            for w in (row, tag_lbl, price_lbl):
                w.bind("<Button-1>", lambda e, r=entry: self._acknowledge(r))

            self.rows.append(entry)

    def set_price(self, price):
        """Update the live price, latch any reached levels, and return a list
        of level values that were reached *for the first time* (so the caller
        can push exactly one notification per level)."""
        if price is None:
            self.price_lbl.config(text="n/a", fg=MUTED)
            return []

        self.price_lbl.config(text=f"${price:,.2f}", fg=TEXT)

        prev = self.last_price
        any_triggered = False
        newly_reached = []
        for r in self.rows:
            if self._reached(prev, price, r["level"]):
                if not r["triggered"]:
                    r["triggered"] = True
                    r["tag_lbl"].config(text="REACHED")
                if not r["notified"]:
                    r["notified"] = True
                    newly_reached.append(r["level"])
            if r["triggered"]:
                any_triggered = True

        # tint the live price green while any alert is active
        self.price_lbl.config(fg=GOOD if any_triggered else TEXT)
        self.last_price = price
        return newly_reached

    @staticmethod
    def _reached(prev, price, level):
        """True if the price has touched or crossed `level`. Crossing is
        detected by the previous and current readings straddling the level;
        a touch is detected by coming within PROXIMITY dollars."""
        if abs(price - level) <= PROXIMITY:
            return True
        if prev is None:
            return False
        return (prev - level) * (price - level) <= 0

    def _acknowledge(self, row):
        """Stop a triggered row flashing once the user clicks it. (The push
        for this level has already fired and won't fire again.)"""
        if row["triggered"]:
            row["triggered"] = False
            row["tag_lbl"].config(text="hit ✓", fg=MUTED)
            self._paint(row, ROW_BG, MUTED, TEXT)

    def update_flash(self, on):
        """Called by the app's flash loop to toggle triggered rows."""
        for r in self.rows:
            if not r["triggered"]:
                continue
            if on:
                self._paint(r, FLASH_BG, FLASH_FG, FLASH_FG)
            else:
                self._paint(r, ROW_BG, ACCENT, TEXT)

    @staticmethod
    def _paint(row, bg, tag_fg, price_fg):
        row["frame"].config(bg=bg)
        row["tag_lbl"].config(bg=bg, fg=tag_fg)
        row["price_lbl"].config(bg=bg, fg=price_fg)


# ============================================================================
#  APP
# ============================================================================
class App:
    def __init__(self, root, watchlist):
        self.root = root
        self.watchlist = watchlist
        self.flash_on = False

        root.title("Price Level Alert + Push")
        root.configure(bg=BG)
        if ALWAYS_ON_TOP:
            root.attributes("-topmost", True)

        grid = tk.Frame(root, bg=BG)
        grid.pack(padx=10, pady=10)

        self.cards = {}
        for n, (sym, levels) in enumerate(watchlist.items()):
            card = TickerCard(grid, sym, levels)
            card.grid(
                row=n // COLUMNS, column=n % COLUMNS,
                padx=6, pady=6, sticky="n",
            )
            self.cards[sym] = card

        self.status = tk.Label(
            root, text="Loading...", bg=BG, fg=MUTED, font=(FONT, 10),
        )
        self.status.pack(pady=(0, 8))

        # Worker threads hand prices back through this queue; only the main
        # thread (via poll_queue) ever touches Tk -- required on macOS.
        self.price_queue = queue.Queue()

        # start loops
        self.poll_queue()
        self.schedule_refresh()
        self.flash_loop()

    # ---- price refresh every REFRESH_SECONDS -------------------------------
    def schedule_refresh(self):
        self.refresh()
        self.root.after(REFRESH_SECONDS * 1000, self.schedule_refresh)

    def refresh(self):
        self.status.config(text="Refreshing prices...")

        def worker():
            # network only -- no Tk calls here; results go onto the queue
            prices = get_prices(list(self.watchlist.keys()))
            self.price_queue.put(prices)

        threading.Thread(target=worker, daemon=True).start()

    def poll_queue(self):
        """Drain any prices the worker has fetched and apply them on the
        main thread. Re-arms itself every 200 ms."""
        try:
            while True:
                prices = self.price_queue.get_nowait()
                self.apply_prices(prices)
        except queue.Empty:
            pass
        self.root.after(200, self.poll_queue)

    def apply_prices(self, prices):
        for sym, price in prices.items():
            newly_reached = self.cards[sym].set_price(price)
            # push one notification per newly-reached level (off the UI thread)
            for level in newly_reached:
                notify_async(sym, level, price)
        now = dt.datetime.now().strftime("%I:%M:%S %p")
        self.status.config(text=f"Last updated {now}   (refresh every "
                                f"{REFRESH_SECONDS // 60} min)")

    # ---- flash loop (toggles triggered rows ~ twice a second) --------------
    def flash_loop(self):
        self.flash_on = not self.flash_on
        for card in self.cards.values():
            card.update_flash(self.flash_on)
        self.root.after(500, self.flash_loop)


if __name__ == "__main__":
    watchlist = prompt_watchlist()      # ask before anything else
    if not watchlist:
        print("Nothing to watch -- exiting.")
        raise SystemExit(0)

    print_push_setup(watchlist)         # show which ntfy topics to subscribe to

    # All terminal interaction (watchlist + login, incl. any MFA prompt)
    # happens up front. On macOS, Tk's event loop and blocking terminal
    # input cannot safely share threads, so we finish every prompt before
    # the window is created.
    login()
    root = tk.Tk()
    App(root, watchlist)

    # Force the freshly-built window to paint and come to the front. Without
    # this, macOS Tk sometimes shows a blank window after a blocking call
    # (the login) until an event happens to trigger a redraw.
    root.update_idletasks()
    root.deiconify()
    root.lift()
    root.focus_force()

    root.mainloop()
