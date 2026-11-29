#!/usr/bin/env python3
"""
Bib Autobuy — Automatic ticket/bib purchase from onreg.com bib exchange.

Monitors a resale page and clicks 'Buy' as soon as a listing appears.
Configurable via config.yaml and/or CLI arguments.
"""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import Event

import yaml
from selenium import webdriver
from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager


# ---------------------------------------------------------------------------
# Defaults (overridden by config.yaml, then by CLI args)
# ---------------------------------------------------------------------------
DEFAULTS = {
    "url": "",
    "event_id": "",
    "language": "us",
    "button_class": "",           # auto-detected if empty
    "no_listing_text": "There are currently no race numbers for sale",
    "max_attempts": 5,
    "reload_delay": 0.2,
    "wait_for_button": 5,
    "bring_to_foreground": True,
    "headless": False,
}

BASE_URL = "https://secure.onreg.com/onreg2/bibexchange/"
BUY_LABELS = ("buy", "køb", "kaufen", "acheter", "comprar")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def log(msg: str, attempt: int | None = None) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    suffix = f" [attempt {attempt}]" if attempt is not None else ""
    print(f"[{ts}]{suffix} {msg}")


def build_url(cfg: dict) -> str:
    """Return the target URL from either an explicit url or event_id + language."""
    if cfg["url"]:
        return cfg["url"]
    if cfg["event_id"]:
        return f"{BASE_URL}?eventid={cfg['event_id']}&language={cfg['language']}"
    print("Error: You must provide either 'url' or 'event_id' in config / CLI args.")
    sys.exit(1)


def load_config(path: str = "config.yaml") -> dict:
    """Load config.yaml if it exists, merged onto DEFAULTS."""
    cfg = dict(DEFAULTS)
    config_path = Path(path)
    if config_path.exists():
        with open(config_path, "r") as f:
            file_cfg = yaml.safe_load(f) or {}
        cfg.update({k: v for k, v in file_cfg.items() if v is not None})
    return cfg


def parse_args(cfg: dict) -> dict:
    """Parse CLI arguments and overlay them on the current config."""
    parser = argparse.ArgumentParser(
        description="Bib Autobuy — auto-purchase tickets from onreg.com bib exchange."
    )
    parser.add_argument("--url", help="Full URL of the bib exchange page.")
    parser.add_argument("--event-id", dest="event_id", help="onreg event ID (used to build URL).")
    parser.add_argument("--language", help="Language code for the page (default: us).")
    parser.add_argument("--button-class", dest="button_class",
                        help="CSS class of the Buy button (auto-detected if omitted).")
    parser.add_argument("--no-listing-text", dest="no_listing_text",
                        help="Text shown when no listings exist.")
    parser.add_argument("--max-attempts", dest="max_attempts", type=int,
                        help="Max browser-restart attempts.")
    parser.add_argument("--reload-delay", dest="reload_delay", type=float,
                        help="Seconds between page reloads.")
    parser.add_argument("--wait-for-button", dest="wait_for_button", type=float,
                        help="Max seconds to wait for the Buy button.")
    parser.add_argument("--headless", action="store_true", default=None,
                        help="Run Chrome in headless mode (no visible window).")
    parser.add_argument("--no-foreground", dest="bring_to_foreground",
                        action="store_false", default=None,
                        help="Don't try to bring Chrome to the foreground.")

    args = parser.parse_args()
    # Overlay only explicitly-provided args
    for key, val in vars(args).items():
        if val is not None:
            cfg[key] = val
    return cfg


# ---------------------------------------------------------------------------
# Browser helpers
# ---------------------------------------------------------------------------
def initialize_driver(cfg: dict) -> webdriver.Chrome:
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    if cfg.get("headless"):
        options.add_argument("--headless=new")
    return webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options,
    )


def bring_chrome_to_foreground() -> None:
    """Bring Chrome to the foreground on macOS, Windows, and Linux."""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.call(
                ["osascript", "-e", 'tell application "Google Chrome" to activate']
            )
        elif system == "Windows":
            subprocess.call(
                ["powershell", "-Command",
                 "(New-Object -ComObject WScript.Shell).AppActivate('Chrome')"],
            )
        else:  # Linux / other
            subprocess.call(["wmctrl", "-a", "Chrome"])
    except OSError:
        pass


def detect_buy_buttons(driver, button_class: str):
    """
    Return a list of Buy-button elements.

    If *button_class* is provided, look for elements with that CSS class.
    Otherwise look for an exact Buy label in the supported languages.
    """
    if button_class:
        return driver.find_elements(By.CLASS_NAME, button_class)

    labels = "|" + "|".join(BUY_LABELS) + "|"
    uppercase = "ABCDEFGHIJKLMNOPQRSTUVWXYZØ"
    lowercase = uppercase.lower()
    text = f"translate(normalize-space(.), '{uppercase}', '{lowercase}')"
    value = f"translate(normalize-space(@value), '{uppercase}', '{lowercase}')"
    return driver.find_elements(
        By.XPATH,
        "//*[self::button or self::input[@type='button' or @type='submit'] or self::a]"
        f"[contains('{labels}', concat('|', {text}, '|')) or "
        f"(self::input and contains('{labels}', concat('|', {value}, '|')))]",
    )


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------
def check_tickets(
    driver,
    cfg: dict,
    attempt: int,
    *,
    stop: Event | None = None,
    on_reload: Callable[[int], None] | None = None,
) -> bool:
    """
    Continuously reload the page and try to buy.

    Returns True if the Buy button was successfully clicked and the
    subsequent dialog was handled — i.e. the user should now take over
    in the open browser window. Returns False when stopped.
    """
    stop = stop if stop is not None else Event()
    if stop.is_set():
        return False

    url = build_url(cfg)
    log(f"Navigating to {url}", attempt)
    driver.get(url)

    reload_count = 0
    while not stop.wait(cfg["reload_delay"]):
        driver.get(url)
        if stop.is_set():
            return False
        reload_count += 1
        log(f"Page reloaded (reload #{reload_count})", attempt)
        if on_reload:
            on_reload(reload_count)
            if stop.is_set():
                return False

        # --- no listings? ---------------------------------------------------
        no_listings = driver.find_elements(
            By.XPATH,
            f"//*[contains(text(), \"{cfg['no_listing_text']}\")]",
        )
        if no_listings:
            log("No listings found — retrying…", attempt)
            continue

        # --- look for Buy buttons -------------------------------------------
        try:
            if cfg["button_class"]:
                button_present = EC.presence_of_element_located((By.CLASS_NAME, cfg["button_class"]))
                WebDriverWait(driver, cfg["wait_for_button"]).until(
                    lambda browser: stop.is_set() or button_present(browser)
                )
            else:
                # Give the page a moment to render dynamic buttons
                stop.wait(min(cfg["wait_for_button"], 2))
        except Exception:
            pass
        if stop.is_set():
            return False

        buy_buttons = detect_buy_buttons(driver, cfg["button_class"])
        if not buy_buttons:
            log("No Buy button visible — retrying…", attempt)
            continue

        clicked = False
        for btn in buy_buttons:
            text = (btn.text or btn.get_attribute("value") or "").strip()
            cls = btn.get_attribute("class") or ""
            log(f"Found button  text='{text}'  class='{cls}'", attempt)

            if (
                "disabled" in cls
                or btn.get_attribute("aria-disabled") == "true"
                or not btn.is_displayed()
                or not btn.is_enabled()
            ):
                log("Listing in progress by another buyer — skipping", attempt)
                continue

            if text.casefold() in BUY_LABELS:
                log("Clicking Buy button…", attempt)
                try:
                    driver.execute_script("arguments[0].scrollIntoView(true);", btn)
                    if stop.is_set():
                        return False
                    driver.execute_script("arguments[0].click();", btn)
                    log("Buy button clicked!", attempt)
                    clicked = True
                    if cfg["bring_to_foreground"]:
                        bring_chrome_to_foreground()
                except Exception as e:
                    log(f"Error clicking Buy button: {e}", attempt)
                break

        if not clicked:
            log("No actionable Buy button — retrying…", attempt)
            continue

        # --- handle alert / confirmation dialog ------------------------------
        wait = WebDriverWait(driver, cfg["wait_for_button"], poll_frequency=0.1)
        try:
            alert_present = EC.alert_is_present()
            alert = wait.until(lambda browser: stop.is_set() or alert_present(browser))
            if stop.is_set():
                return False
            alert.accept()
            log("Alert accepted", attempt)
        except Exception:
            log("No alert appeared (this is usually fine)", attempt)

        try:
            ok_clickable = EC.element_to_be_clickable((By.XPATH, "//button[text()='OK']"))
            ok_btn = wait.until(lambda browser: stop.is_set() or ok_clickable(browser))
            if stop.is_set():
                return False
            driver.execute_script("arguments[0].scrollIntoView(true);", ok_btn)
            if stop.is_set():
                return False
            driver.execute_script("arguments[0].click();", ok_btn)
            log("Dialog 'OK' clicked", attempt)
        except Exception:
            log("No OK dialog found (this is usually fine)", attempt)

        return not stop.is_set()

    return False


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def run(
    cfg: dict,
    on_checkout: Callable[[webdriver.Chrome], None],
    *,
    stop: Event | None = None,
    on_reload: Callable[[int], None] | None = None,
    on_error: Callable[[Exception, int], None] | None = None,
) -> bool:
    """Watch for a bib and keep Chrome open for the duration of on_checkout."""
    url = build_url(cfg)
    log(f"Target URL : {url}")
    log(f"Max attempts: {cfg['max_attempts']}")
    log(f"Reload delay: {cfg['reload_delay']}s")
    print()

    for attempt in range(1, cfg["max_attempts"] + 1):
        if stop is not None and stop.is_set():
            return False

        driver = None
        success = False
        try:
            driver = initialize_driver(cfg)
            if stop is not None:
                if stop.is_set():
                    return False
                driver.set_page_load_timeout(20)
            success = check_tickets(driver, cfg, attempt, stop=stop, on_reload=on_reload)
            if success:
                log("Purchase flow started — complete it in the browser.", attempt)
                on_checkout(driver)
                return True
        except KeyboardInterrupt:
            log("Interrupted by user.")
            return False
        except Exception as e:
            if success or (
                stop is not None and isinstance(e, (InvalidSessionIdException, NoSuchWindowException))
            ):
                raise
            if stop is not None and stop.is_set():
                return False
            log(f"Attempt failed: {e}", attempt)
            if on_error:
                on_error(e, attempt)
            if attempt < cfg["max_attempts"]:
                log("Retrying with a fresh browser…", attempt)
        finally:
            if driver:
                try:
                    driver.quit()
                except Exception:
                    pass

    if stop is None or not stop.is_set():
        log("Max attempts reached — giving up.")
    return False


def main() -> None:
    cfg = parse_args(load_config())

    def wait_for_checkout(_driver: webdriver.Chrome) -> None:
        try:
            input("Press Enter to close the browser and exit…")
        except EOFError:
            pass

    run(cfg, wait_for_checkout)


if __name__ == "__main__":
    main()
