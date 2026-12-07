"""Tests for the Drive uploader (no network, no credentials)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "reel_render"))
import drive_upload as du  # noqa: E402


def _batch(tmp_path: Path) -> Path:
    b = tmp_path / "batch9_feelers"
    (b / "inputs" / "arnis").mkdir(parents=True)
    (b / "arnis_feeler_v1.mp4").write_bytes(b"x" * 10)
    (b / "REPORT.md").write_text("r")
    (b / "inputs" / "arnis" / "01.jpg").write_bytes(b"j")
    (b / ".DS_Store").write_bytes(b"")
    return b


def test_lists_every_file_including_inputs_and_skips_junk(tmp_path):
    names = [p.name for p in du.files_to_upload(_batch(tmp_path))]
    assert names == ["REPORT.md", "arnis_feeler_v1.mp4", "01.jpg"]


def test_dry_run_needs_no_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("GDRIVE_SA_KEY", raising=False)
    lines = du.upload_batch(_batch(tmp_path), "PARENT", dry_run=True)
    assert lines[1].startswith("batch9_feelers/arnis_feeler_v1.mp4")


def test_a_real_upload_without_a_key_stops_with_a_clear_message(tmp_path, monkeypatch, capsys):
    for k in ("GDRIVE_SA_KEY", "GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    assert du.main([str(_batch(tmp_path)), "--parent", "PARENT"]) == 1
    assert "GDRIVE_REFRESH_TOKEN" in capsys.readouterr().err


def test_a_bad_key_is_reported_without_echoing_it(tmp_path, monkeypatch, capsys):
    for k in ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GDRIVE_SA_KEY", "not-json-secret-123")
    assert du.main([str(_batch(tmp_path)), "--parent", "PARENT"]) == 1
    err = capsys.readouterr().err
    assert "not valid JSON" in err and "secret-123" not in err


def test_user_sign_in_is_used_when_all_three_values_are_set(monkeypatch):
    monkeypatch.setenv("GDRIVE_CLIENT_ID", "id")
    monkeypatch.setenv("GDRIVE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("GDRIVE_REFRESH_TOKEN", "1//refresh")
    s, who = du._session()
    assert who == "Nap's Google account" and s.credentials.refresh_token == "1//refresh"


class FakeDrive:
    """Drive's files API in memory: folders and files by (name, parent)."""

    def __init__(self, existing=()):
        self.items = list(existing)  # (name, parent, size, is_folder)
        self.uploaded, self.queries = [], []

    def get(self, url, params):
        self.queries.append(params["q"])
        import re
        name = re.search(r"name = '((?:[^'\\]|\\.)*)'", params["q"]).group(1).replace("\\'", "'").replace("\\\\", "\\")
        parent = re.search(r"'([^']*)' in parents", params["q"]).group(1)
        folders = "folder" in params["q"]
        hits = [{"id": f"{n}-id", "size": str(sz)} for n, par, sz, f in self.items
                if n == name and par == parent and f == folders]
        return _Resp({"files": hits})

    def post(self, url, params=None, json=None, headers=None):
        if "upload" in url:
            self.uploaded.append(json["name"])
            return _Resp({}, {"Location": "https://upload/session"})
        self.items.append((json["name"], json["parents"][0], 0, True))
        return _Resp({"id": f"{json['name']}-id"})

    def put(self, url, data=None, headers=None):
        return _Resp({"id": "new-file"})


class _Resp:
    def __init__(self, body, headers=None):
        self.body, self.headers = body, headers or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def test_a_rerun_skips_files_already_uploaded(tmp_path, monkeypatch):
    batch = _batch(tmp_path)
    # A first run stopped after the MP4: its folder and that file are already in Drive.
    drive = FakeDrive([("batch9_feelers", "PARENT", 0, True), ("arnis_feeler_v1.mp4", "batch9_feelers-id", 10, False)])
    monkeypatch.setattr(du, "_session", lambda: (drive, "test"))
    lines = du.upload_batch(batch, "PARENT")
    assert drive.uploaded == ["REPORT.md", "01.jpg"]
    assert lines[-1] == "uploaded 2 files as test, skipped 1 already in Drive"


def test_a_name_with_an_apostrophe_is_quoted(tmp_path, monkeypatch):
    b = tmp_path / "Nap's batch"
    b.mkdir()
    (b / "a.mp4").write_bytes(b"x")
    drive = FakeDrive()
    monkeypatch.setattr(du, "_session", lambda: (drive, "test"))
    du.upload_batch(b, "PARENT")
    assert "name = 'Nap\\'s batch'" in drive.queries[0] and drive.uploaded == ["a.mp4"]
