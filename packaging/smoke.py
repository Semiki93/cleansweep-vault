"""Runs an installed copy against demo files: python packaging/smoke.py PROGRAM WORK_FOLDER"""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tests"))
import demo_data

PORT = 8799
program, work = sys.argv[1], pathlib.Path(sys.argv[2]).resolve()
demo = demo_data.build(work / "demo")
data = work / "smoke-data"
process = subprocess.Popen([program, "--no-browser", "--port", str(PORT)],
                           env={**os.environ, "CLEANSWEEP_DATA": str(data)})


def call(path, body=None, **headers):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", headers=headers,
                                     data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=30) as reply:
        return reply.read()


try:
    for _ in range(60):
        try:
            assert b"CleanSweep Vault" in call("/")
            break
        except OSError:
            assert process.poll() is None, "The program stopped early"
            time.sleep(0.5)
    else:
        raise AssertionError("The program did not start")
    assert call("/app.js") and call("/icon.svg")
    key = (data / "access.key").read_text()
    assert json.loads(call("/api/launch", {}, **{"X-CleanSweep-Key": key}))["code"]
    signed = {"Cookie": f"cleansweep_{PORT}={key}", "Content-Type": "application/json"}

    def api(path, body=None):
        return json.loads(call(path, body, **signed))

    api("/api/scan", {"paths": [str(demo)]})
    while (state := api("/api/state"))["status"] in ("scanning", "comparing"):
        time.sleep(0.2)
    assert state["status"] == "ready" and state["duplicates"]["groups"] == 1, state
    files = api("/api/files?level=safe")["files"]
    setup = next(f for f in files if f["name"] == "setup.exe")
    result = api("/api/delete", {"ids": [setup["id"]]})["results"][0]
    assert result["result"] == "moved to trash" and not os.path.exists(setup["path"]), result
    back = api("/api/restore", {"ids": [result["log"]]})["results"][0]
    assert back["ok"] and os.path.exists(setup["path"]), back

    api("/api/similar", {})
    while (state := api("/api/state"))["status"] == "matching":
        time.sleep(0.2)
    group = api("/api/similar")["groups"][0]
    assert call(f"/api/preview?id={group['items'][0]['id']}", **signed).startswith(b"\xff\xd8")

    assert api("/api/reminder") == {"available": True, "enabled": False}
    assert api("/api/reminder", {"enabled": True})["enabled"]
    # The last scan was just now, so the reminder must close by itself without asking.
    assert subprocess.run([program, "--remind"], env={**os.environ, "CLEANSWEEP_DATA": str(data)}, timeout=60).returncode == 0
    assert not api("/api/reminder", {"enabled": False})["enabled"]
    api("/api/quit", {})
    assert process.wait(20) == 0
    print("Installed copy works: start, scan, Trash, undo, photos, reminder and quit.")
finally:
    if process.poll() is None:
        process.kill()
