import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import webbrowser

from . import reminder, store
from .server import Server


def prepare_installed_app():
    """Set up what only the packaged Windows and Linux builds need."""
    if os.name == "nt":
        import ctypes

        # The installer looks for this name to know the app is still open.
        ctypes.windll.kernel32.CreateMutexW(None, False, "CleanSweepVault")
    else:
        # The browser must use the system's libraries, not the ones packed with the app.
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if original:
            os.environ["LD_LIBRARY_PATH"] = original
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)


def stop_with(message):
    """Show a startup problem even when there is no console window."""
    if getattr(sys, "frozen", False):
        if os.name == "nt":
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "CleanSweep Vault", 0x10)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", "CleanSweep Vault", message], check=False)
    raise SystemExit(message)


def running_code(port):
    """Ask a copy that is already running for a sign-in link."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/launch", data=b"", method="POST",
                                     headers={"X-CleanSweep-Key": store.access_key()})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=5) as reply:
            return json.load(reply)["code"]
    except (OSError, ValueError, KeyError):
        return None


def main():
    parser = argparse.ArgumentParser(prog="cleansweep", description="CleanSweep Vault")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="print the link instead of opening it")
    parser.add_argument("--remind", action="store_true", help="show the monthly reminder if it is due, then stop")
    options = parser.parse_args()
    if options.remind and not reminder.run():
        return
    if getattr(sys, "frozen", False):
        prepare_installed_app()
    try:
        store.data_dir()
    except OSError as problem:
        stop_with(f"CleanSweep cannot create its data folder. Free some disk space, then try again. {problem}")

    server = None
    try:
        server = Server(options.port)
        code = server.new_code()
    except OSError:
        code = running_code(options.port)
        if not code:
            stop_with(f"Port {options.port} is already in use, by another program or by a CleanSweep that is still "
                      "running. Close it first, or start with --port 8766.")

    link = f"http://127.0.0.1:{options.port}/launch?code={code}"
    if options.no_browser:
        print(link, flush=True)
    else:
        webbrowser.open(link)
    if server:
        print("CleanSweep Vault is running. Use Quit in the app, or press Ctrl+C here, to stop it.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
