import argparse
import json
import urllib.request
import webbrowser

from . import store
from .server import Server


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
    options = parser.parse_args()

    server = None
    try:
        server = Server(options.port)
        code = server.new_code()
    except OSError:
        code = running_code(options.port)
        if not code:
            raise SystemExit(f"Port {options.port} is used by another program. Try --port 8766.") from None

    link = f"http://127.0.0.1:{options.port}/launch?code={code}"
    if options.no_browser:
        print(link, flush=True)
    else:
        webbrowser.open(link)
    if server:
        print("CleanSweep Vault is running. Keep this window open; press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
