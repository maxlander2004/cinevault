"""Smoke test for the native PyQt6 window.

The window is built in a child process with the "offscreen" platform so the
test needs no display. When Qt or its system libraries are missing, the test
skips instead of failing.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

try:
    import PyQt6.QtWidgets  # noqa: F401
    import PyQt6.QtCore  # noqa: F401
except ImportError as exc:  # missing package or missing system libraries
    pytest.skip(
        "PyQt6 or its system libraries are not available: %s" % exc,
        allow_module_level=True,
    )

PROJECT_DIR = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import QtMsgType, qInstallMessageHandler
from PyQt6.QtWidgets import QApplication, QPushButton
import app as core
import desktop

# Keep the test offline: do not start the catalog download worker.
desktop.MainWindow.refresh_catalogs = lambda self: None

problems = []

# Collect uncaught Python errors raised inside Qt slots.
def record_exception(exc_type, exc_value, exc_tb):
    problems.append("uncaught exception: %s: %s" % (exc_type.__name__, exc_value))

sys.excepthook = record_exception

# Collect Qt critical and fatal messages.
def record_qt_message(msg_type, context, message):
    if msg_type in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
        problems.append("Qt message: %s" % message)

qInstallMessageHandler(record_qt_message)

app = QApplication([])
win = desktop.MainWindow()
win.show()
app.processEvents()

count = win.stack.count()
titles = [win.nav.item(i).text() for i in range(win.nav.count())]
assert count == 5, "expected 5 pages, got %r" % (count,)
assert win.stack.currentWidget() is win.home_page, "home page is not active"
assert titles == ["Home", "Browse", "Library", "Downloads", "Settings"], titles

# Visit every page. Each switch refreshes that page, so a broken page raises here.
pages = [
    (1, "Browse", win.browse_page),
    (2, "Library", win.library_page),
    (3, "Downloads", win.downloads_page),
    (4, "Settings", win.settings_page),
    (0, "Home", win.home_page),
]
for row, name, page in pages:
    win.nav.setCurrentRow(row)
    app.processEvents()
    assert win.stack.currentIndex() == row, "%s: wrong page shown" % name
    assert win.stack.currentWidget() is page, "%s: wrong widget" % name
    assert page.isVisible(), "%s: page is not visible" % name
    assert page.width() > 0 and page.height() > 0, "%s: page has no size" % name

# The Settings page must offer the network choices.
settings = win.settings_page
app.processEvents()
assert settings.dns_mode.count() == len(core.DNS_LABELS), "wrong DNS choices"
assert settings.dns_mode.currentData() in core.DNS_LABELS, "bad DNS mode value"
buttons = [b.text() for b in settings.findChildren(QPushButton)]
assert "Test DNS" in buttons, "Settings has no DNS test button: %r" % buttons
assert settings.dns_result.text(), "Settings does not say which DNS the app uses"
assert "Connect VPN" in buttons, "Settings has no VPN button: %r" % buttons
assert settings.vpn_connect.isEnabled() is False or core.warp_cli(), "VPN connect enabled without WARP"
assert "Test all sources" in buttons, "Settings has no test-all button: %r" % buttons
assert settings.quality.count() == len(core.QUALITY_CHOICES), "wrong quality choices"
assert settings.quality.currentData() == core.video_quality(), "quality box shows the wrong value"

# ---------------------------------------------------------------------------
# Bulk download against a local test server
# ---------------------------------------------------------------------------

PAYLOADS = {
    "alpha.jar": b"PK\x03\x04 alpha payload " * 500,
    "beta.jar": b"PK\x03\x04 beta payload " * 700,
    "gamma.jar": b"PK\x03\x04 gamma payload " * 600,
    "delta.jar": b"PK\x03\x04 delta payload " * 800,
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def do_GET(self):
        body = PAYLOADS.get(self.path.lstrip("/"))
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/java-archive")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/" % server.server_address[1]

test_items = [
    {"id": name, "name": "Test " + name, "url": base + name, "sourceType": "custom"}
    for name in PAYLOADS
]
win.catalogs = [{"url": "test", "name": "Local test", "items": test_items}]
win.browse_page.search.clear()
win.browse_page.source.setCurrentIndex(0)
win.browse_page.apply_filter()
win.go_to("browse")
app.processEvents()
assert win.stack.currentWidget() is win.browse_page, "browse page is not active"
assert win.browse_page.results.count() == len(test_items), (
    "browse shows %d items, expected %d" % (win.browse_page.results.count(), len(test_items))
)

# Home must show Netflix-style shelves and switch to one grid.
win.go_to("home")
app.processEvents()
home = win.home_page
assert home.search is not None, "home has no search bar"
assert home.shelves.count() >= 2, "home has no shelves"
home.toggle_btn.setChecked(True)
app.processEvents()
assert home.toggle_btn.text() == "Rows", "home toggle did not change the layout"
assert home.shelves.count() >= 2, "home grid is empty"
home.toggle_btn.setChecked(False)
app.processEvents()
assert win.downloads_page.cancel_all_btn.text() == "Cancel all", "downloads has no Cancel all"

# The floating sources box must swap the primary and secondary lanes.
assert win.source_button.isVisible(), "sources button is not shown"
assert win.source_panel.primary_btn.text().startswith("Primary"), win.source_panel.primary_btn.text()
before = core.source_priority()
win.source_panel.swap()
app.processEvents()
assert core.source_priority() != before, "the lanes did not swap"
win.source_panel.swap()
app.processEvents()
assert core.source_priority() == before, "the lanes did not swap back"
assert win.settings_page.priority.count() == 2, "settings has no content priority choice"
assert win.source_panel.quality.currentData() == core.video_quality(), "sources box quality is wrong"
assert win.source_panel.server_light.text(), "sources box has no server light"
assert win.source_panel.repo_light.text(), "sources box has no repository light"

# Every row has a light, even before a link test.
assert not win.browse_page.results.item(0).icon().isNull(), "browse rows have no status light"
entry = core.check_item(win.catalogs[0]["items"][0], timeout=8)
assert entry["state"] in ("yellow", "green"), entry
win.health.update({core.health_key(win.catalogs[0]["items"][0]): entry})
win.browse_page.refresh_icons()
app.processEvents()
assert not win.browse_page.results.item(0).icon().isNull(), "browse row lost its light"


def wait_for_downloads(timeout=60):
    # Pump Qt events until every download is done, failed or cancelled.
    entries = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        with core.DOWNLOADS_LOCK:
            entries = [dict(e) for e in core.DOWNLOADS.values()]
        if entries and all(e.get("status") in ("done", "failed", "cancelled") for e in entries):
            return entries
        time.sleep(0.05)
    raise SystemExit("downloads did not finish within %ss: %r" % (timeout, entries))


# Press "Download selected" with two items selected.
results = win.browse_page.results
results.clearSelection()
results.setCurrentItem(results.item(0))
results.item(1).setSelected(True)
app.processEvents()
assert len(results.selectedItems()) == 2, "could not select two browse items"
win.browse_page.bulk_selected_btn.click()
app.processEvents()
hint = win.browse_page.bulk_hint.text()
assert hint.startswith("Queued 2 download(s)."), "selected bulk hint: %r" % hint
entries = wait_for_downloads()
assert len(entries) == 2, "expected 2 downloads, got %d" % len(entries)
assert all(e.get("status") == "done" for e in entries), [
    (e.get("name"), e.get("status"), e.get("error")) for e in entries
]
assert win.stack.currentWidget() is win.browse_page, "bulk selected left the browse page"

# Press "Download all shown". The two files already on disk must be skipped.
results.clearSelection()
win.browse_page.bulk_all_btn.click()
app.processEvents()
hint = win.browse_page.bulk_hint.text()
assert hint == "Queued 2 download(s). Skipped 2.", "all-shown bulk hint: %r" % hint
entries = wait_for_downloads()
assert len(entries) == 4, "expected 4 downloads, got %d" % len(entries)
not_done = [(e.get("name"), e.get("status"), e.get("error")) for e in entries
            if e.get("status") != "done"]
assert not not_done, "downloads did not finish: %r" % (not_done,)

# Every file must be on disk with the exact bytes the server sent.
dest = core.download_dir()
for name, body in PAYLOADS.items():
    path = dest / core.download_filename(base + name, "Test " + name)
    assert path.exists(), "missing downloaded file: %s" % path
    data = path.read_bytes()
    assert data == body, "%s has %d bytes, expected %d" % (name, len(data), len(body))

server.shutdown()
win.close()
if problems:
    raise SystemExit("page errors: " + " | ".join(problems))
print("SMOKE OK pages=%d bulk=%d" % (count, len(PAYLOADS)))
"""


def test_main_window_builds_offscreen(tmp_path):
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["QT_LOGGING_RULES"] = "qt.qpa.*=false"
    # Keep settings, cache and downloads out of the real user folders.
    env["HOME"] = str(tmp_path)
    env["XDG_DATA_HOME"] = str(tmp_path / "data")
    env["XDG_CACHE_HOME"] = str(tmp_path / "cache")
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)

    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=str(PROJECT_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )

    output = (result.stdout or "") + (result.stderr or "")
    # Skip only when Qt itself cannot load. Missing system libraries show up as a
    # shared-object load error; a missing Qt platform plugin is reported by Qt.
    # Any other error, such as a broken import in desktop.py or app.py, fails.
    qt_load_markers = (
        "cannot open shared object file",
        "could not load the Qt platform plugin",
        "This application failed to start because no Qt platform plugin",
    )
    if result.returncode != 0 and any(m in (result.stderr or "") for m in qt_load_markers):
        pytest.skip("Qt system libraries are not available: " + output.strip()[-400:])

    assert result.returncode == 0, output
    assert "SMOKE OK" in result.stdout, output
