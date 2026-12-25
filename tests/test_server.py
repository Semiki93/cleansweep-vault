import http.client
import json
import time
from urllib.parse import quote

import pytest


class Client:
    def __init__(self, server):
        self.server = server
        self.cookie = f"{server.cookie}={server.key}"

    def call(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=30)
        headers = {"Cookie": self.cookie, "Content-Type": "application/json", **headers}
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        reply = connection.getresponse()
        data = reply.read()
        connection.close()
        return reply, json.loads(data) if reply.getheader("Content-Type") == "application/json" else data

    def scan(self, path):
        reply, data = self.call("POST", "/api/scan", {"paths": [str(path)]})
        assert reply.status == 200, data
        for _ in range(300):
            data = self.call("GET", "/api/state")[1]
            if data["status"] in ("ready", "idle"):
                assert data["status"] == "ready", data
                return data
            time.sleep(0.1)
        raise AssertionError("scan did not finish")


@pytest.fixture
def client(server):
    return Client(server)


def test_requires_sign_in_and_same_site(client):
    assert client.call("GET", "/api/state", Cookie="")[0].status == 401
    assert client.call("GET", "/api/state", Host="evil.example")[0].status == 403
    assert client.call("POST", "/api/scan", {}, Origin="http://evil.example")[0].status == 403


def test_launch_link_works_once(client):
    code = client.server.new_code()
    first = client.call("GET", f"/launch?code={code}", Cookie="")[0]
    assert first.status == 303 and "HttpOnly" in first.getheader("Set-Cookie")
    assert client.call("GET", f"/launch?code={code}", Cookie="")[0].status == 403


def test_delete_flow(client, demo, fake_trash):
    state = client.scan(demo)
    assert state["levels"]["safe"]["count"] >= 5
    ids = [i for i, _ in client.call("GET", "/api/ids?level=safe")[1]["files"]]
    reply, data = client.call("POST", "/api/delete", {"ids": ids})
    assert reply.status == 200 and all(r["ok"] for r in data["results"]), data
    assert "safe" not in client.call("GET", "/api/state")[1]["levels"]
    assert (demo / "Downloads" / "tax-form.pdf").exists()


def test_protected_and_unknown_ids_are_rejected(client, demo, fake_trash):
    client.scan(demo)
    files = client.call("GET", "/api/files?level=protected")[1]["files"]
    assert client.call("POST", "/api/delete", {"ids": [files[0]["id"]]})[0].status == 400
    assert client.call("POST", "/api/delete", {"ids": [999999]})[0].status == 400
    assert client.call("POST", "/api/delete", {"ids": [files[0]["id"]], "mode": "permanent"})[0].status == 400
    assert not fake_trash


def test_merge_rules(client, demo, fake_trash):
    client.scan(demo)
    group = next(g for g in client.call("GET", "/api/duplicates")[1]["groups"] if len(g["items"]) == 3)
    ids = [f["id"] for f in group["items"]]
    everything = {"groups": [{"id": group["id"], "keep": ids[0], "remove": ids}], "confirm_protected": True}
    assert client.call("POST", "/api/merge", everything)[0].status == 400
    choice = {"groups": [{"id": group["id"], "keep": ids[0], "remove": ids[1:]}]}
    assert client.call("POST", "/api/merge", choice)[0].status == 400
    assert not fake_trash
    reply, data = client.call("POST", "/api/merge", {**choice, "confirm_protected": True})
    assert reply.status == 200 and all(r["ok"] for r in data["results"]), data


def test_skipping_a_folder_lasts(client, demo):
    client.scan(demo)
    folder = str(demo / "Downloads")
    assert client.call("POST", "/api/skip", {"path": folder, "skip": True})[1]["skipped"] == [folder]
    assert "safe" not in client.call("GET", "/api/state")[1]["levels"]
    assert client.call("POST", "/api/scan", {"paths": [folder]})[0].status == 400
    assert "safe" not in client.scan(demo)["levels"]
    assert client.call("POST", "/api/skip", {"path": folder, "skip": False})[1]["skipped"] == []
    assert "safe" in client.scan(demo)["levels"]


def test_damaged_skip_list_stops_the_scan(client, demo, tmp_path):
    (tmp_path / "appdata-test" / "settings.json").write_text("{broken")
    assert client.call("POST", "/api/scan", {"paths": [str(demo)]})[0].status == 400


def test_largest_folders(client, demo):
    client.scan(demo)
    top = client.call("GET", "/api/largest")[1]
    assert [f["path"] for f in top["folders"]] == [str(demo)] and top["files"][0]["name"].startswith("sunset")
    inner = client.call("GET", f"/api/largest?path={quote(str(demo))}")[1]
    assert inner["parent"] == "" and inner["size"] == top["size"]
    assert sum(f["size"] for f in inner["folders"]) == inner["size"]
    assert client.call("GET", f"/api/largest?path={quote(str(demo.parent))}")[0].status == 400


def test_previews(client, demo):
    client.scan(demo)
    files = {f["name"]: f for f in client.call("GET", "/api/files")[1]["files"]}
    reply, data = client.call("GET", f"/api/preview?id={files['garden.png']['id']}")
    assert reply.status == 200 and data.startswith(b"\xff\xd8")
    assert client.call("GET", f"/api/preview?id={files['garden.png']['id']}", Cookie="")[0].status == 401
    for name in ("tax-form.pdf", "beach.jpg"):
        assert client.call("GET", f"/api/preview?id={files[name]['id']}")[0].status == 404


def test_select_all_leaves_out_project_files(client, demo, fake_trash):
    client.scan(demo)
    tool = client.call("GET", "/api/files?q=tool.tmp")[1]["files"][0]
    found = client.call("GET", "/api/ids?level=review")[1]
    assert found["project_files"] >= 1 and tool["id"] not in [i for i, _ in found["files"]]
    assert client.call("POST", "/api/delete", {"ids": [tool["id"]]})[1]["results"][0]["ok"]
