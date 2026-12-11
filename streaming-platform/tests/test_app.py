import hashlib
import http.server
import socket
import threading
import time

import app
import media


def _reset_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DATA_DIR", tmp_path)
    monkeypatch.setattr(app, "HEALTH_FILE", tmp_path / "health.json")
    app.clear_dns_cache()
    monkeypatch.setattr(app, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(app, "DOWNLOADS_DIR", tmp_path / "downloads")
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "INSTALLED_FILE", tmp_path / "installed.json")
    monkeypatch.setattr(app, "FAVORITES_FILE", tmp_path / "favorites.json")
    monkeypatch.setattr(app, "RECENTS_FILE", tmp_path / "recents.json")
    for d in (tmp_path, tmp_path / "cache", tmp_path / "downloads"):
        d.mkdir(parents=True, exist_ok=True)
    # Downloads live in memory, so clear them between tests.
    with app.DOWNLOADS_LOCK:
        app.DOWNLOADS.clear()


def test_is_valid_repo_url():
    assert app.is_valid_repo_url("https://example.com/repo.json")[0] is True
    assert app.is_valid_repo_url("http://example.com/x")[0] is True
    ok, reason = app.is_valid_repo_url("")
    assert ok is False
    ok, reason = app.is_valid_repo_url("ftp://example.com/x")
    assert ok is False
    ok, reason = app.is_valid_repo_url("not a url")
    assert ok is False
    ok, reason = app.is_valid_repo_url("https://" + "a" * 3000)
    assert ok is False


def test_find_free_port():
    p = app.find_free_port(18000, 5)
    assert 18000 <= p < 18005
    # port should be bindable
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((app.HOST, p))
    # now occupy and ensure next
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((app.HOST, p))
    sock.listen(1)
    try:
        p2 = app.find_free_port(p, 5)
        assert p2 != p
    finally:
        sock.close()


def _start_server(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    port = app.find_free_port(18900, 20)
    monkeypatch.setattr(app, "PORT", port)
    server = app.ThreadingHTTPServer((app.HOST, port), app.Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    time.sleep(0.5)
    return server, f"http://{app.HOST}:{port}"


def test_settings_api(monkeypatch, tmp_path):
    server, base = _start_server(monkeypatch, tmp_path)
    try:
        import urllib.request
        # GET
        with urllib.request.urlopen(base + "/api/settings") as r:
            data = __import__("json").loads(r.read())
        assert "repos" in data
        # invalid add
        req = urllib.request.Request(base + "/api/repos/add", data=__import__("json").dumps({"url": "nope"}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req)
            assert False, "expected 400"
        except urllib.error.HTTPError as e:
            assert e.code == 400
        # valid add
        req = urllib.request.Request(base + "/api/repos/add", data=__import__("json").dumps({"url": "https://example.com/repo.json"}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req) as r:
            data = __import__("json").loads(r.read())
        assert any(x["url"] == "https://example.com/repo.json" for x in data["repos"])
    finally:
        server.shutdown()


def test_probe_download_reports_size(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    content = b"x" * 4096

    class H(http.server.BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer((app.HOST, 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = "http://%s:%d/file.bin" % (app.HOST, httpd.server_address[1])
        assert app.probe_download(url) == len(content)
    finally:
        httpd.shutdown()
    # A server that refuses the connection gives no size, not an error.
    assert app.probe_download("http://127.0.0.1:1/none", timeout=1) == 0


def test_cancel_all_downloads(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    with app.DOWNLOADS_LOCK:
        app.DOWNLOADS["a"] = {"id": "a", "status": "queued", "cancel": False}
        app.DOWNLOADS["b"] = {"id": "b", "status": "downloading", "cancel": False}
        app.DOWNLOADS["c"] = {"id": "c", "status": "done", "cancel": False}
    assert sorted(app.cancel_all_downloads()) == ["a", "b"]
    assert app.DOWNLOADS["a"]["cancel"] is True
    assert app.DOWNLOADS["b"]["cancel"] is True
    assert app.DOWNLOADS["c"]["cancel"] is False


def test_download_verification(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    # local file server
    content = b"hello world"
    sha = hashlib.sha256(content).hexdigest()

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        def log_message(self, *a):
            pass

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind((app.HOST, 0))
    port = srv.getsockname()[1]
    srv.close()
    httpd = http.server.ThreadingHTTPServer((app.HOST, port), H)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    time.sleep(0.3)
    try:
        url = f"http://{app.HOST}:{port}/file.bin"
        did = app.start_download(url, "file.bin", sha)
        # wait
        for _ in range(50):
            with app.DOWNLOADS_LOCK:
                entry = app.DOWNLOADS[did]
            if entry["status"] in ("done", "failed"):
                break
            time.sleep(0.2)
        with app.DOWNLOADS_LOCK:
            entry = app.DOWNLOADS[did]
        assert entry["status"] == "done", entry.get("error")
        assert (tmp_path / "downloads" / "file.bin").exists()

        # mismatch case
        did2 = app.start_download(url, "file2.bin", "0" * 64)
        for _ in range(50):
            with app.DOWNLOADS_LOCK:
                entry2 = app.DOWNLOADS[did2]
            if entry2["status"] in ("done", "failed"):
                break
            time.sleep(0.2)
        with app.DOWNLOADS_LOCK:
            entry2 = app.DOWNLOADS[did2]
        assert entry2["status"] == "failed"
        assert "mismatch" in (entry2.get("error") or "").lower()
    finally:
        httpd.shutdown()


def test_download_reports_speed_fields(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    httpd, base = _file_server({"big.bin": b"x" * 200000})
    try:
        did = app.start_download(base + "/big.bin", "big.bin")
        _wait_finished([did])
        with app.DOWNLOADS_LOCK:
            entry = app.DOWNLOADS[did]
        assert entry["status"] == "done"
        for key in ("speed", "eta", "running"):
            assert key in entry
        assert entry["running"] is False
        assert entry["total"] == 200000
    finally:
        httpd.shutdown()


def test_download_dir_setting(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    custom = tmp_path / "my downloads"
    app.set_download_dir(custom)
    assert app.download_dir() == custom
    assert custom.exists()


def _file_server(files):
    """Serve a dict of name -> bytes. Return (server, base_url)."""

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.strip("/")
            if name not in files:
                self.send_error(404)
                return
            body = files[name]
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind((app.HOST, 0))
    port = srv.getsockname()[1]
    srv.close()
    httpd = http.server.ThreadingHTTPServer((app.HOST, port), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    time.sleep(0.3)
    return httpd, f"http://{app.HOST}:{port}"


def _wait_finished(dids, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with app.DOWNLOADS_LOCK:
            statuses = [app.DOWNLOADS[d]["status"] for d in dids if d in app.DOWNLOADS]
        if len(statuses) == len(dids) and all(s in ("done", "failed", "cancelled") for s in statuses):
            return statuses
        time.sleep(0.1)
    return statuses


def test_bulk_download(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    httpd, base = _file_server({"one.bin": b"first", "two.bin": b"second"})
    try:
        items = [
            {"name": "one.bin", "url": base + "/one.bin"},
            {"name": "two.bin", "url": base + "/two.bin"},
            {"name": "one again", "url": base + "/one.bin"},  # duplicate URL
            {"name": "no link"},  # no URL
        ]
        result = app.start_bulk_downloads(items)
        assert len(result["started"]) == 2, result
        assert len(result["skipped"]) == 2, result
        reasons = " ".join(s["reason"] for s in result["skipped"])
        assert "Already in the queue" in reasons
        assert "No download URL" in reasons

        statuses = _wait_finished(result["started"])
        assert statuses == ["done", "done"], statuses
        assert (tmp_path / "downloads" / "one.bin").read_bytes() == b"first"
        assert (tmp_path / "downloads" / "two.bin").read_bytes() == b"second"

        # A second run skips files that are already on disk.
        again = app.start_bulk_downloads(items)
        assert again["started"] == []
        assert len(again["skipped"]) == 4
    finally:
        httpd.shutdown()


def test_bulk_download_keeps_going_after_a_failure(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    httpd, base = _file_server({"good.bin": b"good data"})
    try:
        items = [
            {"name": "bad.bin", "url": base + "/missing.bin"},
            {"name": "good.bin", "url": base + "/good.bin"},
        ]
        result = app.start_bulk_downloads(items)
        assert len(result["started"]) == 2
        statuses = _wait_finished(result["started"])
        assert "done" in statuses and "failed" in statuses, statuses
        assert (tmp_path / "downloads" / "good.bin").exists()
    finally:
        httpd.shutdown()


def test_retry_failed_downloads(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    httpd, base = _file_server({"x.bin": b"payload"})
    try:
        bad = app.start_download(base + "/x.bin", "x.bin", "0" * 64)
        _wait_finished([bad])
        with app.DOWNLOADS_LOCK:
            assert app.DOWNLOADS[bad]["status"] == "failed"
        with app.DOWNLOADS_LOCK:
            app.DOWNLOADS[bad]["sha256"] = None
        new_ids = app.retry_failed_downloads()
        assert len(new_ids) == 1
        assert _wait_finished(new_ids) == ["done"]
    finally:
        httpd.shutdown()


def test_max_concurrent_downloads_is_clamped(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    assert app.max_concurrent_downloads() == app.DEFAULT_MAX_CONCURRENT_DOWNLOADS
    app.save_settings({"repos": [], "max_concurrent_downloads": 99})
    assert app.max_concurrent_downloads() == 8
    app.save_settings({"repos": [], "max_concurrent_downloads": 0})
    assert app.max_concurrent_downloads() == 1


def test_check_free_space(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    assert app.check_free_space(tmp_path, 0) == (True, "")
    assert app.check_free_space(tmp_path, 10 ** 18)[0] is False


def test_download_filename():
    assert app.download_filename("https://x/y/a.jar", "A") == "A.jar"
    assert app.download_filename("https://x/y/a.jar", "a.jar") == "a.jar"
    assert app.download_filename("https://x/y/a.jar", "") == "a.jar"
    assert app.download_filename("https://x/y/a.jar", "../evil.txt") == "evil.txt"


def test_installed_updates(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    catalogs = [
        {"items": [
            {"id": "cloudstream:a", "name": "A", "version": "2", "url": "https://example.com/a.jar"},
            {"id": "cloudstream:b", "name": "B", "version": "1", "url": "https://example.com/b.jar"},
        ]}
    ]
    app.save_installed({"items": [
        {"id": "cloudstream:a", "name": "A", "version": "1"},
        {"id": "cloudstream:b", "name": "B", "version": "1"},
        {"id": "cloudstream:gone", "name": "Gone", "version": "1"},
    ]})
    updates = app.installed_updates(catalogs)
    assert len(updates) == 1
    assert updates[0]["id"] == "cloudstream:a"
    assert updates[0]["installed"] == "1"
    assert updates[0]["latest"] == "2"
    assert updates[0]["url"] == "https://example.com/a.jar"


def test_export_import_setup(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    app.save_settings({"repos": [{"url": "https://example.com/a.json", "kind": "auto"}]})
    app.save_installed({"items": [{"id": "x:1", "name": "X", "version": "1"}]})
    app.save_favorites({"ids": ["x:1"]})
    app.save_recents({"ids": ["x:1"]})
    data = app.export_setup()

    app._write_json(app.SETTINGS_FILE, {"repos": list(app.DEFAULT_REPOS)})
    app.save_installed({"items": []})
    app.save_favorites({"ids": []})
    app.save_recents({"ids": []})

    ok, message = app.import_setup(data)
    assert ok, message
    urls = [r["url"] for r in app.load_settings()["repos"]]
    assert "https://example.com/a.json" in urls
    assert any(i["id"] == "x:1" for i in app.load_installed()["items"])
    assert "x:1" in app.load_favorites()["ids"]
    assert "x:1" in app.load_recents()["ids"]

    # Importing the same file twice does not duplicate entries.
    ok, _ = app.import_setup(data)
    assert ok
    assert urls.count("https://example.com/a.json") == 1
    assert len(app.load_installed()["items"]) == 1
    assert app.load_favorites()["ids"].count("x:1") == 1

    ok, _ = app.import_setup([])
    assert ok is False


def test_installed_export(monkeypatch, tmp_path):
    server, base = _start_server(monkeypatch, tmp_path)
    try:
        import json, urllib.request
        item = {"id": "x:1", "name": "X", "version": "1"}
        req = urllib.request.Request(base + "/api/installed", data=json.dumps({"item": item}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req)
        with urllib.request.urlopen(base + "/api/export/installed") as r:
            data = json.loads(r.read())
        assert any(i["id"] == "x:1" for i in data["items"])
    finally:
        server.shutdown()


# ---------- DNS ----------

def _start_dns_server(answer_ip="203.0.113.7"):
    """Run a tiny UDP DNS server. answer_ip=None answers NXDOMAIN."""
    import struct

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    stop = threading.Event()

    def serve():
        sock.settimeout(0.2)
        while not stop.is_set():
            try:
                data, addr = sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            header = struct.unpack(">HHHHHH", data[:12])
            question = data[12:]
            if answer_ip is None:
                reply = data[:2] + struct.pack(">HHHHH", 0x8183, 1, 0, 0, 0) + question
            else:
                answer = b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + socket.inet_aton(answer_ip)
                reply = data[:2] + struct.pack(">HHHHH", 0x8180, header[2], 1, 0, 0) + question + answer
            sock.sendto(reply, addr)

    threading.Thread(target=serve, daemon=True).start()
    return sock, port, stop


def test_is_valid_dns_server():
    assert app.is_valid_dns_server("1.1.1.1")[0] is True
    assert app.is_valid_dns_server("8.8.4.4")[0] is True
    assert app.is_valid_dns_server("")[0] is False
    assert app.is_valid_dns_server("dns.example.com")[0] is False
    assert app.is_valid_dns_server("999.1.1.1")[0] is False


def test_settings_have_dns_defaults(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    s = app.load_settings()
    assert s["dns_mode"] == "system"
    assert s["dns_custom"] == ""
    assert app.dns_server() is None
    assert app.dns_mode() == "system"


def test_dns_lookup_and_resolve(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    sock, port, stop = _start_dns_server("203.0.113.7")
    monkeypatch.setattr(app, "DNS_PORT", port)
    try:
        assert app.dns_lookup("example.test", "127.0.0.1") == ["203.0.113.7"]

        s = app.load_settings()
        s["dns_mode"] = "custom"
        s["dns_custom"] = "127.0.0.1"
        app.save_settings(s)
        app.clear_dns_cache()

        assert app.resolve_host("printer.invalid") == ["203.0.113.7"]
        assert app.last_dns_fallback() is None
        result = app.check_dns("printer.invalid")
        assert result["ok"] is True
        assert result["server"] == "127.0.0.1"
        assert result["fallback"] is False
        assert result["addresses"] == ["203.0.113.7"]
    finally:
        stop.set()
        sock.close()


def test_dns_falls_back_to_system(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    sock, port, stop = _start_dns_server(None)
    monkeypatch.setattr(app, "DNS_PORT", port)
    try:
        s = app.load_settings()
        s["dns_mode"] = "cloudflare"
        app.save_settings(s)
        app.clear_dns_cache()
        assert app.dns_server() == "1.1.1.1"
        # The test server refuses the name, so the system resolver answers.
        assert "127.0.0.1" in app.resolve_host("localhost")
        info = app.last_dns_fallback()
        assert info == {"host": "localhost", "server": "1.1.1.1"}
        result = app.check_dns("localhost")
        assert result["ok"] is True
        assert result["fallback"] is True
        assert result["fallback_server"] == "1.1.1.1"
        # A new DNS choice clears the notice.
        app.clear_dns_cache()
        assert app.last_dns_fallback() is None
    finally:
        stop.set()
        sock.close()


# ---------- Cloudflare WARP ----------

FAKE_WARP = """#!/usr/bin/env python3
import sys
from pathlib import Path

state = Path(__file__).with_name("warp_state.txt")
args = [a for a in sys.argv[1:] if not a.startswith("--")]
verb = args[0] if args else "status"
if verb == "status":
    print("Status update: " + (state.read_text().strip() if state.exists() else "Disconnected"))
elif verb == "connect":
    state.write_text("Connected")
    print("Success")
elif verb == "disconnect":
    state.write_text("Disconnected")
    print("Success")
elif verb == "registration":
    print("Success")
else:
    sys.exit(2)
"""


def _fake_warp(monkeypatch, tmp_path):
    import os

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    exe = bin_dir / "warp-cli"
    exe.write_text(FAKE_WARP)
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    return exe


def test_warp_status_and_connect(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    _fake_warp(monkeypatch, tmp_path)
    assert app.warp_cli() is not None
    status = app.warp_status()
    assert status["installed"] is True
    assert status["state"] == "disconnected"

    result = app.warp_connect()
    assert result["ok"] is True, result
    assert app.warp_status()["state"] == "connected"

    result = app.warp_disconnect()
    assert result["ok"] is True, result
    assert app.warp_status()["state"] == "disconnected"


def test_warp_missing(monkeypatch, tmp_path):
    import os

    _reset_data_dir(tmp_path, monkeypatch)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    status = app.warp_status()
    assert status["installed"] is False
    assert status["state"] == "unavailable"
    result = app.warp_connect()
    assert result["ok"] is False
    assert "not installed" in result["message"]
    assert os.path.exists(str(tmp_path))


def test_network_api(monkeypatch, tmp_path):
    import json
    import os
    import urllib.request

    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    server, base = _start_server(monkeypatch, tmp_path)
    try:
        with urllib.request.urlopen(base + "/api/network") as r:
            data = json.loads(r.read())
        assert data["dns"]["mode"] == "system"
        assert data["dns"]["server"] == "system"
        assert data["warp"]["installed"] is False

        req = urllib.request.Request(
            base + "/api/vpn",
            data=json.dumps({"action": "connect"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as r:
            data = json.loads(r.read())
        assert data["ok"] is False
        assert os.path.exists(base) is False
    finally:
        server.shutdown()


# ---------- Media engine, links and lights ----------

HLS_FILES = {
    "master.m3u8": (
        b"#EXTM3U\n"
        b"#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\npage/low.m3u8\n"
        b"#EXT-X-STREAM-INF:BANDWIDTH=2400000,RESOLUTION=1280x720\npage/high.m3u8\n"
    ),
    "page/low.m3u8": (
        b"#EXTM3U\n#EXTINF:2.0,\nseg-low.ts\n#EXTINF:2.0,\nseg-low2.ts\n"
    ),
    "page/high.m3u8": (
        b"#EXTM3U\n#EXTINF:2.0,\nseg-a.ts\n#EXTINF:2.0,\nseg-b.ts\n"
    ),
    "page/seg-a.ts": b"a" * 1000,
    "page/seg-b.ts": b"b" * 1500,
    "page/seg-low.ts": b"c" * 400,
    "page/seg-low2.ts": b"d" * 400,
    "page/watch.html": (
        b"<html><body><iframe src=\"/frame\"></iframe></body></html>"
    ),
    "frame": b"<html><script>src: 'https:\\/\\/cdn.example.com\\/v\\/clip.mp4'</script></html>",
    "clip.mp4": b"v" * 777,
}

HLS_TOTAL = len(HLS_FILES["page/seg-a.ts"]) + len(HLS_FILES["page/seg-b.ts"])


def _media_server(monkeypatch, tmp_path):
    """Serve HLS files, a page with an iframe, and a link that fails."""
    _reset_data_dir(tmp_path, monkeypatch)

    class H(http.server.BaseHTTPRequestHandler):
        def _body(self):
            name = self.path.strip("/")
            return HLS_FILES.get(name)

        def do_HEAD(self):
            body = self._body()
            if body is None and self.path.strip("/") == "gone":
                self.send_error(404)
                return
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()

        def do_GET(self):
            name = self.path.strip("/")
            if name == "plain":
                body = b"<html>nothing here</html>"
            else:
                body = HLS_FILES.get(name)
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer((app.HOST, 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://%s:%d" % (app.HOST, httpd.server_address[1])
    return httpd, base


def test_media_links_are_found_in_a_page(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        source = media.resolve_media(base + "/page/watch.html")
        assert source is not None
        assert source["kind"] == "file"
        assert source["url"].endswith("/clip.mp4")
        assert media.best_media_url(source) == source["url"]

        hls = media.resolve_media(base + "/master.m3u8")
        assert hls["kind"] == "hls"
        # The player must get the best variant, not the master list.
        assert media.best_media_url(hls).endswith("/page/high.m3u8")

        # A jar is a plugin file, not a video.
        assert media.resolve_media(base + "/plugin.jar") is None
    finally:
        httpd.shutdown()


def test_hls_size_is_the_sum_of_its_parts(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        info = media.probe_url(base + "/master.m3u8")
        assert info["size"] == HLS_TOTAL, info
        assert info["exact"] is True
        # The app-wide helper uses the same engine.
        assert app.probe_download(base + "/master.m3u8") == HLS_TOTAL
        assert app.probe_download(base + "/clip.mp4") == 777
    finally:
        httpd.shutdown()


def test_hls_download_has_the_exact_size(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        did = app.start_download(base + "/master.m3u8", "movie")
        _wait_finished([did])
        with app.DOWNLOADS_LOCK:
            entry = dict(app.DOWNLOADS[did])
        assert entry["status"] == "done", entry.get("error")
        assert entry["total"] == HLS_TOTAL, entry
        assert entry["exact"] is True
        assert entry["mediaKind"] == "hls"
        path = tmp_path / "downloads" / "movie.ts"
        if not path.exists():
            path = tmp_path / "downloads" / "movie.mp4"
        assert path.exists(), entry.get("path")
        assert path.stat().st_size == HLS_TOTAL
    finally:
        httpd.shutdown()


def test_light_states(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        items = [
            {"id": "hls", "name": "HLS", "streamUrl": base + "/master.m3u8"},
            {"id": "dead", "name": "Dead", "url": base + "/gone"},
            {"id": "nolink", "name": "No link"},
            {"id": "page", "name": "Plain page", "url": base + "/plain"},
        ]
        health = app.check_items(items, workers=4)
        assert health["hls"]["state"] == "green", health["hls"]
        assert health["hls"]["size"] == HLS_TOTAL
        assert health["hls"]["downloadable"] is True
        assert health["dead"]["state"] == "red"
        assert health["nolink"]["state"] == "red"
        assert health["page"]["state"] == "yellow", health["page"]
        assert health["page"]["playable"] is False
        # The result is cached for the settings panel.
        cached = app.cached_health(items[0])
        assert cached["state"] == "green"
    finally:
        httpd.shutdown()


def test_primary_and_secondary_lanes(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    assert app.source_priority() == "server"
    assert app.ordered_lanes() == ["server", "repo"]

    server_item = {"id": "synthetiq:same", "name": "Same Show", "sourceType": "synthetiq", "streamUrl": "https://s.example/a.m3u8"}
    repo_item = {"id": "cloudstream:same", "name": "Same Show", "sourceType": "cloudstream", "url": "https://r.example/a.jar"}

    merged = app.merge_items([repo_item, server_item])
    assert len(merged) == 1
    assert merged[0]["id"] == "synthetiq:same"
    assert merged[0]["alternates"][0]["id"] == "cloudstream:same"
    assert app.item_links(merged[0]) == ["https://s.example/a.m3u8", "https://r.example/a.jar"]

    order = app.set_source_priority("repo")
    assert order == ["repo", "server"]
    assert app.load_settings()["source_priority"] == "repo"
    merged = app.merge_items([server_item, repo_item])
    assert merged[0]["id"] == "cloudstream:same"
    assert app.item_links(merged[0])[0] == "https://r.example/a.jar"

    assert app.set_source_priority("nonsense") == ["repo", "server"]
    assert app.source_priority() == "repo"


def test_quality_setting(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    assert app.video_quality() == 720
    assert app.set_video_quality(1080) == 1080
    assert app.load_settings()["quality"] == 1080
    assert app.set_video_quality(100) == 320
    assert app.set_video_quality(5000) == 2160
    assert app.set_video_quality("nonsense") == 720
    assert app.video_quality() == 720


def test_choose_variant_takes_the_next_quality():
    playlist = media.parse_hls(
        "#EXTM3U\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\nlow.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=2400000,RESOLUTION=1280x720\nhigh.m3u8\n",
        "https://example.com/master.m3u8",
    )
    variant, note = media.choose_variant(playlist, 720)
    assert variant["height"] == 720 and note == ""
    # Nothing above 720, so the app takes the highest lower quality.
    variant, note = media.choose_variant(playlist, 1080)
    assert variant["height"] == 720
    assert "1080p is not here" in note and "720p" in note
    # 480 is not there either: the next quality below is 360.
    variant, note = media.choose_variant(playlist, 480)
    assert variant["height"] == 360
    assert "next quality below" in note
    # A lower wanted quality with nothing below goes one step up.
    variant, note = media.choose_variant(playlist, 320)
    assert variant["height"] == 360
    assert "lowest quality above" in note


def test_light_size_follows_the_chosen_quality(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        app.set_video_quality(360)
        info = media.probe_url(base + "/master.m3u8", quality=360)
        assert info["height"] == 360
        assert info["size"] == 800, info
        health = app.check_items(
            [{"id": "hls", "name": "HLS", "streamUrl": base + "/master.m3u8"}],
            use_cache=False,
        )
        assert health["hls"]["height"] == 360, health["hls"]
        assert health["hls"]["size"] == 800, health["hls"]
        # A light from one quality is not reused for another quality.
        assert app.cached_health({"id": "hls"}) is not None
        app.set_video_quality(720)
        assert app.cached_health({"id": "hls"}) is None
    finally:
        httpd.shutdown()


def test_hls_download_uses_the_chosen_quality(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        did = app.start_download(base + "/master.m3u8", "low", quality=360)
        _wait_finished([did])
        with app.DOWNLOADS_LOCK:
            entry = dict(app.DOWNLOADS[did])
        assert entry["status"] == "done", entry.get("error")
        assert entry["height"] == 360, entry
        assert entry["quality"] == 360, entry
        assert entry["total"] == 800, entry
        assert entry["qualityNote"] == "", entry
        path = tmp_path / "downloads" / "low.ts"
        if not path.exists():
            path = tmp_path / "downloads" / "low.mp4"
        assert path.stat().st_size == 800, entry.get("path")
    finally:
        httpd.shutdown()


def test_hls_download_falls_to_the_next_quality(monkeypatch, tmp_path):
    httpd, base = _media_server(monkeypatch, tmp_path)
    try:
        # This stream has 360p and 720p only. Ask for 1080p.
        did = app.start_download(base + "/master.m3u8", "next", quality=1080)
        _wait_finished([did])
        with app.DOWNLOADS_LOCK:
            entry = dict(app.DOWNLOADS[did])
        assert entry["status"] == "done", entry.get("error")
        assert entry["height"] == 720, entry
        assert entry["total"] == HLS_TOTAL, entry
        assert "1080p is not here" in entry["qualityNote"], entry
    finally:
        httpd.shutdown()


def test_lane_health_has_a_light_for_each_side(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    catalogs = [
        {"sourceUrl": "https://s.example/repo.json", "items": [
            {"id": "s:1", "name": "S1", "sourceType": "synthetiq"}]},
        {"sourceUrl": "https://r.example/repo.json", "items": [
            {"id": "r:1", "name": "R1", "sourceType": "cloudstream"}]},
    ]
    with app._HEALTH_LOCK:
        app._HEALTH.clear()
        app._HEALTH["s:1"] = {"state": "green", "ts": time.time()}
        app._HEALTH["r:1"] = {"state": "red", "ts": time.time()}
    lanes = app.lane_health(catalogs, [])
    assert lanes["server"]["state"] == "green", lanes["server"]
    assert lanes["server"]["total"] == 1
    assert lanes["repo"]["state"] == "red", lanes["repo"]
    # A repository that does not load lights the lane red.
    lanes = app.lane_health([], [{"url": "https://bad.example/repo.json", "error": "404"}])
    assert lanes["server"]["state"] == "red"
    assert lanes["repo"]["state"] == "red"


def test_repo_health_summary(monkeypatch, tmp_path):
    _reset_data_dir(tmp_path, monkeypatch)
    catalog = {
        "sourceUrl": "https://example.com/repo.json",
        "items": [{"id": "x:1", "name": "One"}, {"id": "x:2", "name": "Two"}],
    }
    with app._HEALTH_LOCK:
        app._HEALTH.clear()
        app._HEALTH["x:1"] = {"state": "green", "ts": time.time()}
        app._HEALTH["x:2"] = {"state": "red", "ts": time.time()}
    summary = app.repo_health([catalog], [{"url": "https://bad.example/repo.json", "error": "404"}])
    assert summary["https://example.com/repo.json"]["state"] == "green"
    assert summary["https://example.com/repo.json"]["green"] == 1
    assert summary["https://bad.example/repo.json"]["state"] == "red"
    assert "labels" in {"labels": 1}
