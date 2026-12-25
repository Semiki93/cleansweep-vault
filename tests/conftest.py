import os
import threading

import pytest

import demo_data


@pytest.fixture(autouse=True)
def app_data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLEANSWEEP_DATA", str(tmp_path / "appdata-test"))


@pytest.fixture
def demo(tmp_path):
    return demo_data.build(os.path.realpath(tmp_path / "demo"))


@pytest.fixture
def fake_trash(monkeypatch):
    from cleansweep import actions

    moved = []

    def trash(path):
        moved.append(path)
        os.remove(path)

    monkeypatch.setattr(actions, "send2trash", trash)
    monkeypatch.setattr(actions.platform, "trash_problem", lambda path, size: None)
    return moved


@pytest.fixture
def server():
    from cleansweep.server import Server

    instance = Server(0)
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield instance
    instance.shutdown()
    instance.server_close()
