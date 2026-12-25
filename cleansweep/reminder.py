"""An optional monthly reminder, checked once each time the user signs in."""
import sys
import time

from . import store
from .platforms import current as platform

DAY = 86400
EVERY = 30 * DAY


def available():
    return bool(getattr(sys, "frozen", False))


def enabled():
    return available() and platform.reminder_enabled()


def set_enabled(on):
    if not available():
        raise ValueError("Reminders need the installed app.")
    if on:
        store.update_settings(reminded=time.time())
    platform.set_reminder(sys.executable, on)


def is_due(now=None):
    settings = store.settings()
    last = max(settings.get("last_scan", 0), settings.get("reminded", 0))
    return (now or time.time()) - last >= EVERY


def run():
    """Show the reminder if it is due. Returns True if the user wants to open the app."""
    if not is_due():
        return False
    store.update_settings(reminded=time.time())
    return platform.ask("It has been a month since your last CleanSweep scan. Open CleanSweep Vault now?")
