import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from src.services import direct_download as dd

DATA = os.urandom(3_000_001)


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(dd, "RETRY_WAIT_S", 0)
    state = {"ranges": True, "cut": 1}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            start, end = map(int, self.headers["Range"][6:].split("-"))
            body = DATA[start:end + 1] if state["ranges"] else DATA
            self.send_response(206 if state["ranges"] else 200)
            if state["ranges"]:
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if start > 0 and state["cut"]:  # corta una parte por la mitad
                state["cut"] -= 1
                body = body[:len(body) // 2]
            try:
                self.wfile.write(body)
            except OSError:
                pass
            self.close_connection = True

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{httpd.server_port}/v/mi%20video.mp4?q=1"
    yield state
    httpd.shutdown()
    httpd.server_close()


def test_parts_resume_and_never_overwrite(server, tmp_path):
    seen = []
    for expected in ("mi video.mp4", "mi video (1).mp4"):
        path = dd.download_direct(server["url"], str(tmp_path), seen.append)
        assert os.path.basename(path) == expected
        assert open(path, "rb").read() == DATA
    assert seen[-1]["downloaded_bytes"] == len(DATA)
    assert len(os.listdir(tmp_path)) == 2


def test_without_range_support_returns_none(server, tmp_path):
    server["ranges"] = False
    assert dd.download_direct(server["url"], str(tmp_path), print) is None
    assert os.listdir(tmp_path) == []


def test_cancel_leaves_no_partial_file(server, tmp_path):
    def cancel(info):
        raise RuntimeError("cancelada")
    with pytest.raises(RuntimeError, match="cancelada"):
        dd.download_direct(server["url"], str(tmp_path), cancel)
    assert os.listdir(tmp_path) == []


def test_only_mp4_links():
    assert dd.is_direct_mp4("https://x.com/a.MP4?d=1")
    assert not dd.is_direct_mp4("https://youtu.be/abc")
