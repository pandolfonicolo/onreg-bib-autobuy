#!/usr/bin/env python3
"""A small desktop launcher for the onreg bib watcher."""

from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
from tkinter import messagebox, ttk
from urllib.parse import parse_qsl, urlsplit

from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException

import autobuy


CONFIG_PATH = Path(__file__).resolve().with_name("config.yaml")
INK = "#191919"
PAPER = "#f8f7f2"
YELLOW = "#ffe500"
MUTED = "#54534c"
PANEL = "#eeede6"
FONT = "Helvetica Neue"


def event_settings(target: str, config: dict) -> dict:
    target = target.strip()
    if re.fullmatch(r"[0-9]+", target):
        return {**config, "url": "", "event_id": target, "headless": False}

    try:
        url = urlsplit(target)
        host = url.hostname or ""
        has_event = any(
            key.lower() == "eventid" and re.fullmatch(r"[0-9]+", value)
            for key, value in parse_qsl(url.query)
        )
        if (
            url.scheme == "https"
            and (host == "onreg.com" or host.endswith(".onreg.com"))
            and url.username is None
            and url.path.rstrip("/").lower().endswith("/bibexchange")
            and has_event
        ):
            return {**config, "url": target, "event_id": "", "headless": False}
    except ValueError:
        pass
    raise ValueError("Enter an onreg event ID or paste the HTTPS bib-exchange link.")


def error_text(error: Exception) -> str:
    lines = str(error).strip().splitlines()
    return lines[0][:180] if lines else type(error).__name__


class BibAutobuyWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Bib Autobuy")
        root.configure(background=PAPER)
        root.resizable(True, False)
        root.minsize(780, 1)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.target = tk.StringVar()
        self.status = tk.StringVar(value="Ready to watch")
        self.detail = tk.StringVar(value="Enter the event to get started.")
        self.events = SimpleQueue()
        self.stop: Event | None = None
        self.phase = "idle"
        self.closing = False

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Bib.TFrame", background=PAPER)
        style.configure("Bib.Header.TFrame", background=INK)
        style.configure("Bib.Status.TFrame", background=PANEL)
        style.configure(
            "Bib.Title.TLabel", background=INK, foreground=YELLOW,
            font=(FONT, 32, "bold"),
        )
        style.configure(
            "Bib.Intro.TLabel", background=INK, foreground="#ebebe8",
            font=(FONT, 12),
        )
        style.configure(
            "Bib.Field.TLabel", background=PAPER, foreground=INK,
            font=(FONT, 13, "bold"),
        )
        style.configure(
            "Bib.State.TLabel", background=PANEL, foreground=INK,
            font=(FONT, 13, "bold"),
        )
        style.configure(
            "Bib.Detail.TLabel", background=PANEL, foreground=MUTED,
            font=(FONT, 12),
        )
        style.configure(
            "Bib.TEntry", padding=(11, 9), foreground=INK,
            fieldbackground="#ffffff", bordercolor="#b4b2a7", lightcolor="#ffffff",
            darkcolor="#ffffff",
        )
        style.map(
            "Bib.TEntry",
            bordercolor=[("focus", INK)],
            fieldbackground=[("disabled", "#efeee7")],
            foreground=[("disabled", MUTED)],
        )
        button_layout = {
            "padding": (14, 11), "borderwidth": 0, "relief": "flat", "font": (FONT, 14, "bold"),
        }
        style.configure(
            "Bib.TButton", background=YELLOW, foreground=INK, focuscolor=INK, **button_layout,
        )
        style.map(
            "Bib.TButton",
            background=[("disabled", PANEL), ("pressed", "#e4ca00"), ("active", "#ffed42")],
            foreground=[("disabled", MUTED)],
        )
        style.configure(
            "Bib.Stop.TButton", background=INK, foreground=PAPER, focuscolor=PAPER, **button_layout,
        )
        style.map(
            "Bib.Stop.TButton",
            background=[("disabled", PANEL), ("pressed", "#383837"), ("active", "#303030")],
            foreground=[("disabled", MUTED)],
        )

        header = ttk.Frame(root, padding=28, style="Bib.Header.TFrame")
        header.pack(side="left", fill="y")
        intro = ttk.Frame(header, style="Bib.Header.TFrame")
        intro.pack(expand=True, fill="x")
        ttk.Label(intro, text="Bib Autobuy", style="Bib.Title.TLabel").pack(anchor="w")
        ttk.Label(
            intro,
            text="Watch for an onreg bib.\nFinish checkout in Chrome.",
            justify="left", style="Bib.Intro.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        panel = ttk.Frame(root, padding=(28, 26), style="Bib.TFrame")
        panel.pack(side="left", fill="both", expand=True)
        ttk.Label(panel, text="Event ID or onreg link", style="Bib.Field.TLabel").pack(anchor="w")
        self.entry = ttk.Entry(
            panel, textvariable=self.target, style="Bib.TEntry", font=(FONT, 14),
        )
        self.entry.pack(fill="x", pady=(6, 11))
        self.action = ttk.Button(
            panel, text="Start watching", command=self.activate, style="Bib.TButton",
        )
        self.action.pack(fill="x")
        self.entry.bind("<Return>", lambda _event: self.action.invoke())

        status_card = ttk.Frame(panel, padding=(14, 12), style="Bib.Status.TFrame")
        status_card.pack(fill="x", pady=(16, 0))
        marker = tk.Canvas(status_card, width=11, height=11, background=PANEL, highlightthickness=0)
        marker.create_oval(1, 1, 10, 10, fill=YELLOW, outline=INK)
        marker.grid(row=0, column=0, padx=(0, 9))
        ttk.Label(status_card, textvariable=self.status, style="Bib.State.TLabel").grid(
            row=0, column=1, sticky="w",
        )
        ttk.Label(
            status_card, textvariable=self.detail, wraplength=380, style="Bib.Detail.TLabel",
        ).grid(row=1, column=1, sticky="w", pady=(2, 0))

        try:
            config = autobuy.load_config(str(CONFIG_PATH))
        except Exception as error:
            self.status.set("Couldn’t read config.yaml")
            self.detail.set(error_text(error))
        else:
            self.target.set(str(config["url"] or config["event_id"] or ""))
            if self.target.get():
                self.detail.set("Chrome opens when you start.")
        self.entry.focus_set()
        self.root.after(100, self.refresh)

    def activate(self) -> None:
        if self.stop is not None:
            self.request_stop()
            return

        try:
            config = autobuy.load_config(str(CONFIG_PATH))
        except Exception as error:
            self.status.set("Couldn’t read config.yaml")
            self.detail.set(error_text(error))
            return
        try:
            config = event_settings(self.target.get(), config)
        except ValueError as error:
            self.status.set("Check the event")
            self.detail.set(str(error))
            self.entry.focus_set()
            return

        self.stop = Event()
        self.phase = "watching"
        self.entry.state(["disabled"])
        self.action.configure(text="Stop watching", style="Bib.Stop.TButton")
        self.action.focus_set()
        self.status.set("Opening Chrome…")
        self.detail.set("The watcher will start as soon as the event page loads.")
        Thread(target=self.watch, args=(config, self.stop), daemon=True).start()

    def watch(self, config: dict, stop: Event) -> None:
        last_error = ""

        def on_error(error: Exception, attempt: int) -> None:
            nonlocal last_error
            last_error = error_text(error)
            if attempt < config["max_attempts"]:
                self.events.put(("retry", attempt + 1))

        def on_checkout(driver) -> None:
            nonlocal last_error
            last_error = ""
            self.events.put(("checkout", None))
            try:
                while not stop.wait(0.5):
                    if not driver.window_handles:
                        return
            except (InvalidSessionIdException, NoSuchWindowException):
                return

        try:
            autobuy.run(
                config,
                on_checkout,
                stop=stop,
                on_reload=lambda count: self.events.put(("reload", count)),
                on_error=on_error,
            )
        except (InvalidSessionIdException, NoSuchWindowException):
            last_error = "Chrome closed. Start again to reopen it."
        except Exception as error:
            last_error = error_text(error)
        self.events.put(("finished", last_error))

    def refresh(self) -> None:
        for _ in range(100):
            try:
                event, value = self.events.get_nowait()
            except Empty:
                break

            if event == "finished":
                if self.closing:
                    self.root.destroy()
                    return
                if self.phase == "closing_checkout" or (self.phase == "checkout" and not value):
                    self.status.set("Checkout window closed")
                    self.detail.set("Start a new watch whenever you’re ready.")
                elif self.phase == "stopping":
                    self.status.set("Watching stopped")
                    self.detail.set("Start again whenever you’re ready.")
                else:
                    self.status.set("Watching ended")
                    self.detail.set(value or "Start again to reopen Chrome.")
                self.stop = None
                self.phase = "idle"
                self.entry.state(["!disabled"])
                self.action.state(["!disabled"])
                self.action.configure(text="Start watching", style="Bib.TButton")
                self.entry.focus_set()
            elif self.phase == "watching":
                if event == "reload":
                    self.status.set("Watching for a bib")
                    self.detail.set(f"Page refreshes  ·  {value:,}")
                elif event == "retry":
                    self.status.set("Reopening Chrome…")
                    self.detail.set(f"Starting attempt {value}.")
                elif event == "checkout":
                    self.phase = "checkout"
                    self.status.set("Finish in Chrome")
                    self.detail.set("Complete payment in Chrome before closing it.")
                    self.action.configure(text="Close Chrome", style="Bib.TButton")

        self.root.after(100, self.refresh)

    def request_stop(self) -> None:
        if self.stop is None:
            return
        if self.phase == "checkout":
            self.phase = "closing_checkout"
            self.status.set("Closing checkout…")
        elif self.phase == "watching":
            self.phase = "stopping"
            self.status.set("Stopping…")
        self.detail.set("Waiting for Chrome to close.")
        self.action.state(["disabled"])
        self.stop.set()

    def close(self) -> None:
        if self.stop is None:
            self.root.destroy()
            return
        if self.phase == "checkout" and not messagebox.askyesno(
            "Close checkout?",
            "This closes the Chrome checkout window. Close it now?",
            parent=self.root,
        ):
            return
        self.closing = True
        self.request_stop()


def main() -> None:
    root = tk.Tk()
    BibAutobuyWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
