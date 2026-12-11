#!/usr/bin/env python3
"""Native PyQt6 desktop application for CineVault, a movie streaming app.

This is the primary UI. The local web page in app.py remains only as a
fallback for machines where Qt cannot start.
"""

import json
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QVideoWidget
    MEDIA_AVAILABLE = True
except Exception:  # QtMultimedia is a separate module
    QAudioOutput = QMediaPlayer = QVideoWidget = None
    MEDIA_AVAILABLE = False

import app as core
import media


# ---------------------------------------------------------------------------
# Background catalog loader
# ---------------------------------------------------------------------------

class CatalogWorker(QThread):
    finished_ok = pyqtSignal(object, object)

    def run(self):
        try:
            catalogs, errors = core.load_all_repos()
            self.finished_ok.emit(catalogs, errors)
        except Exception as exc:
            self.finished_ok.emit([], [{"url": "", "error": str(exc)}])


class HealthWorker(QThread):
    """Test item links in the background so the window stays usable."""

    finished_ok = pyqtSignal(object)

    def __init__(self, items, force=False):
        super().__init__()
        self.items = list(items)
        self.force = force

    def run(self):
        try:
            self.finished_ok.emit(core.check_items(self.items, use_cache=not self.force))
        except Exception:
            self.finished_ok.emit({})


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def item_version(item):
    return str(item.get("version") or "")


def item_download_url(item):
    return core.item_link(item)


def open_local_folder(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


STATE_COLORS = {
    "green": "#1f9d55",
    "yellow": "#e0a800",
    "red": "#d0342c",
    "unknown": "#9aa3ab",
}
STATE_NAMES = {
    "green": "Stream and download",
    "yellow": "Stream only",
    "red": "Dead",
    "unknown": "Not checked",
}


def light_html(name, entry):
    """One big light with a short reason, for the sources box."""
    entry = entry or {}
    state = entry.get("state") or "unknown"
    color = STATE_COLORS.get(state, STATE_COLORS["unknown"])
    reason = entry.get("reason") or STATE_NAMES.get(state, state)
    return (
        '<span style="color:%s;font-size:15px;">&#9679;</span> <b>%s</b>'
        '<br/><span style="color:#6b7780;font-size:11px;">%s</span>'
        % (color, name, reason)
    )


def quality_text(entry):
    """Short text about the quality that was used or asked for."""
    entry = entry or {}
    height = int(entry.get("height") or 0)
    asked = int(entry.get("quality") or 0)
    if height:
        return "%dp" % height
    if asked:
        return "%dp asked" % asked
    return ""


def dot_icon(color, size=12):
    """Small round status light, used as a list or card icon."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(1, 1, size - 2, size - 2)
    painter.end()
    return QIcon(pixmap)


def app_icon(size=128):
    """Movie-themed application icon: a film strip with a play button."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Rounded background.
    from PyQt6.QtGui import QLinearGradient, QBrush
    grad = QLinearGradient(0, 0, 0, size)
    grad.setColorAt(0.0, QColor("#7a1228"))
    grad.setColorAt(1.0, QColor("#1a060c"))
    p.setBrush(QBrush(grad))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(4, 4, size - 8, size - 8, size * 0.18, size * 0.18)
    # Film sprocket holes along top and bottom.
    p.setBrush(QColor("#000000"))
    hole = int(size * 0.10)
    gap = int(size * 0.16)
    for x in range(gap, size - gap, gap):
        p.drawRoundedRect(x, int(size * 0.08), hole, hole, 3, 3)
        p.drawRoundedRect(x, size - int(size * 0.08) - hole, hole, hole, 3, 3)
    # Play triangle.
    from PyQt6.QtGui import QPolygon
    from PyQt6.QtCore import QPoint
    tri = QPolygon([
        QPoint(int(size * 0.40), int(size * 0.34)),
        QPoint(int(size * 0.40), int(size * 0.66)),
        QPoint(int(size * 0.72), int(size * 0.50)),
    ])
    p.setBrush(QColor("#f5c542"))
    p.drawPolygon(tri)
    p.end()
    return QIcon(pixmap)


def human_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TB"


def human_time(seconds):
    if not seconds or seconds < 0:
        return ""
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s left"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s left"
    return f"{seconds // 3600}h {(seconds % 3600) // 60}m left"


def media_time(ms):
    seconds = max(0, int((ms or 0) / 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


# ---------------------------------------------------------------------------
# Item details dialog
# ---------------------------------------------------------------------------

class ItemDialog(QDialog):
    """Details for one item, with the actions people expect."""

    def __init__(self, window, item):
        super().__init__(window)
        self.window = window
        self.item = item
        self.setWindowTitle(str(item.get("name") or item.get("id") or "Item"))
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)

        title = QLabel(self.windowTitle())
        title.setObjectName("pageTitle")
        title.setWordWrap(True)
        layout.addWidget(title)

        meta = []
        if item.get("version"):
            meta.append("v" + str(item["version"]))
        if item.get("category"):
            meta.append(str(item["category"]))
        if item.get("sourceType"):
            meta.append(str(item["sourceType"]))
        if item.get("authors"):
            meta.append("by " + ", ".join(item["authors"]))
        if meta:
            line = QLabel(" · ".join(meta))
            line.setObjectName("muted")
            line.setWordWrap(True)
            layout.addWidget(line)

        desc = QLabel(str(item.get("description") or "No description."))
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.link_state = QLabel("")
        self.link_state.setWordWrap(True)
        layout.addWidget(self.link_state)

        row = QHBoxLayout()
        self.play_btn = QPushButton("Play")
        self.play_btn.clicked.connect(self.play)
        self.lib_btn = QPushButton()
        self.lib_btn.clicked.connect(self.toggle_library)
        self.fav_btn = QPushButton()
        self.fav_btn.clicked.connect(self.toggle_favorite)
        self.dl_btn = QPushButton("Download")
        self.dl_btn.clicked.connect(self.download)
        check = QPushButton("Check link")
        check.clicked.connect(self.check_link)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        for button in (self.play_btn, self.lib_btn, self.fav_btn, self.dl_btn, check, close):
            row.addWidget(button)
        layout.addLayout(row)

        self.play_btn.setEnabled(self._playable())
        self.dl_btn.setEnabled(bool(item_download_url(item)))
        self.sync_buttons()
        self.sync_status()

    def sync_status(self):
        """Show the link light, the reason and the exact size."""
        entry = self.window.health_for(self.item)
        state = entry.get("state") or "unknown"
        text = "%s: %s" % (STATE_NAMES.get(state, state), entry.get("reason") or "")
        size = int(entry.get("size") or 0)
        if size:
            text += " Size: %s." % human_bytes(size)
        self.link_state.setText("\u25cf " + text)
        self.link_state.setStyleSheet("color: %s;" % STATE_COLORS.get(state, STATE_COLORS["unknown"]))
        self.dl_btn.setText("Download %s" % human_bytes(size) if size else "Download")
        notes = []
        if entry.get("height"):
            notes.append("Quality: %dp." % entry["height"])
        if entry.get("qualityNote"):
            notes.append(entry["qualityNote"])
        if entry.get("kind") == "hls":
            notes.append("The app downloads every part and joins them into one file.")
        alternates = self.item.get("alternates") or []
        if alternates:
            names = ", ".join(str(a.get("sourceType") or "other") for a in alternates)
            notes.append("Fallback source: %s." % names)
        self.status.setText(" ".join(notes))

    def check_link(self):
        self.link_state.setText("Checking the link...")
        self.window.check_links([self.item], self.after_check)

    def after_check(self):
        self.sync_status()
        self.play_btn.setEnabled(self._playable())

    def _playable(self):
        path = str(self.item.get("path") or "")
        return bool(item_download_url(self.item) or (path and Path(path).exists()))

    def sync_buttons(self):
        iid = self.item.get("id")
        self.lib_btn.setText(
            "Remove from library" if self.window.is_in_library(iid) else "Add to library"
        )
        favorite = iid in core.load_favorites().get("ids", [])
        self.fav_btn.setText("Unfavorite" if favorite else "Favorite")

    def play(self):
        self.accept()
        self.window.play_items([self.item])

    def download(self):
        url = item_download_url(self.item)
        if not url:
            return
        core.start_download(url, self.item.get("name") or url.split("/")[-1], self.item.get("sha256"))
        self.window.downloads_page.refresh()
        self.accept()
        self.window.go_to("downloads")

    def toggle_library(self):
        if self.window.is_in_library(self.item.get("id")):
            self.window.remove_from_library(self.item.get("id"))
        else:
            self.window.add_to_library(self.item)
        self.sync_buttons()

    def toggle_favorite(self):
        iid = self.item.get("id")
        data = core.load_favorites()
        if iid in data["ids"]:
            data["ids"] = [x for x in data["ids"] if x != iid]
        else:
            data["ids"].append(iid)
        core.save_favorites(data)
        self.sync_buttons()
        self.window.refresh_library()
        self.window.refresh_home()


# ---------------------------------------------------------------------------
# Browse page
# ---------------------------------------------------------------------------

class BrowsePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)

        title = QLabel("Browse")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name, category or author...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        self.source = QComboBox()
        self.source.addItems(["All sources", "Synthetiq", "Extensions", "Custom"])
        self.source.currentIndexChanged.connect(self.apply_filter)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.window.refresh_catalogs)
        controls.addWidget(self.search, 1)
        controls.addWidget(self.source)
        controls.addWidget(refresh)
        layout.addLayout(controls)

        bulk = QHBoxLayout()
        self.bulk_selected_btn = QPushButton("Download selected")
        self.bulk_selected_btn.clicked.connect(self.download_selected_items)
        self.bulk_all_btn = QPushButton("Download all shown")
        self.bulk_all_btn.clicked.connect(self.download_all_shown)
        self.play_all_btn = QPushButton("Play all")
        self.play_all_btn.clicked.connect(self.play_all)
        self.bulk_hint = QLabel("")
        self.bulk_hint.setObjectName("muted")
        check = QPushButton("Check links")
        check.setToolTip("Test every shown link: green is stream and download, yellow is stream only, red is dead")
        check.clicked.connect(lambda: self.window.check_links(self._shown_items()))
        bulk.addWidget(self.bulk_selected_btn)
        bulk.addWidget(self.bulk_all_btn)
        bulk.addWidget(self.play_all_btn)
        bulk.addWidget(check)
        bulk.addWidget(self.bulk_hint, 1)
        layout.addLayout(bulk)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.results = QListWidget()
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.results.currentItemChanged.connect(self.show_details)
        self.results.itemSelectionChanged.connect(self._update_bulk_hint)
        split.addWidget(self.results)

        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(True)
        detail_box = QWidget()
        dlayout = QVBoxLayout(detail_box)
        dlayout.setContentsMargins(0, 0, 0, 0)
        dlayout.addWidget(self.details, 1)
        actions = QHBoxLayout()
        self.play_btn = QPushButton("Play")
        self.play_btn.clicked.connect(self.play_selected)
        self.download_btn = QPushButton("Download")
        self.download_btn.clicked.connect(self.download_selected)
        self.install_btn = QPushButton("Add to library")
        self.install_btn.clicked.connect(self.toggle_library)
        self.fav_btn = QPushButton("Favorite")
        self.fav_btn.clicked.connect(self.favorite_selected)
        actions.addWidget(self.play_btn)
        actions.addWidget(self.download_btn)
        actions.addWidget(self.install_btn)
        actions.addWidget(self.fav_btn)
        actions.addStretch(1)
        dlayout.addLayout(actions)
        split.addWidget(detail_box)
        split.setSizes([420, 560])
        layout.addWidget(split, 1)

        self._selected = None

    def apply_filter(self):
        self.results.clear()
        q = self.search.text().strip().lower()
        self._filter_query = q
        src = self.source.currentIndex()
        for it in self.window.all_items():
            if src == 1 and it.get("sourceType") != "synthetiq":
                continue
            if src == 2 and it.get("sourceType") != "cloudstream":
                continue
            if src == 3 and it.get("sourceType") in ("synthetiq", "cloudstream"):
                continue
            blob = " ".join([
                str(it.get("name") or ""),
                str(it.get("description") or ""),
                str(it.get("category") or ""),
                str(it.get("version") or ""),
                " ".join(it.get("authors") or []),
                " ".join(it.get("tvTypes") or []),
            ]).lower()
            if q and q not in blob:
                continue
            label = it.get("name") or it.get("id") or "(unnamed)"
            ver = item_version(it)
            if ver:
                label += f"  ·  v{ver}"
            li = QListWidgetItem(label)
            li.setData(Qt.ItemDataRole.UserRole, it)
            li.setIcon(self.window.status_icon(it))
            li.setIconSize(QSize(12, 12))
            li.setToolTip(self.window.health_tooltip(it))
            self.results.addItem(li)
        if self.results.count():
            self.results.setCurrentRow(0)
        else:
            self._selected = None
            self.details.setHtml("<p>No items match.</p>")
        self._update_bulk_hint()

    def show_details(self, current, previous=None):
        if current is None:
            self._selected = None
            return
        it = current.data(Qt.ItemDataRole.UserRole)
        self._selected = it
        rows = []
        rows.append(f"<h2>{it.get('name') or it.get('id')}</h2>")
        if it.get("description"):
            rows.append(f"<p>{it['description']}</p>")
        meta = []
        if it.get("version"):
            meta.append(f"version {it['version']}")
        if it.get("category"):
            meta.append(str(it["category"]))
        if it.get("contentType"):
            meta.append(str(it["contentType"]))
        if it.get("authors"):
            meta.append("by " + ", ".join(it["authors"]))
        if it.get("tvTypes"):
            meta.append(", ".join(it["tvTypes"]))
        if it.get("sourceType"):
            meta.append(it["sourceType"])
        if meta:
            rows.append("<p><i>" + " · ".join(meta) + "</i></p>")
        if it.get("sha256"):
            rows.append(f"<p><b>SHA-256:</b> {it['sha256']}</p>")
        if it.get("signatureVerified") is True:
            rows.append("<p><b>Signature:</b> verified</p>")
        elif it.get("signature"):
            rows.append("<p><b>Signature:</b> present, not verified</p>")
        if core.load_installed().get("items"):
            found = [x for x in core.load_installed()["items"] if x.get("id") == it.get("id")]
            if found:
                rows.append(f"<p><b>Installed version:</b> {found[0].get('version')}</p>")
        if it.get("changelog"):
            rows.append("<h3>Changelog</h3><pre>" + "\n".join(it["changelog"]) + "</pre>")
        entry = self.window.health_for(it)
        color = STATE_COLORS.get(entry.get("state"), STATE_COLORS["unknown"])
        state_text = "<p style='color:%s'><b>&#9679; %s</b>: %s" % (
            color,
            STATE_NAMES.get(entry.get("state"), "Not checked"),
            entry.get("reason") or "",
        )
        if entry.get("size"):
            state_text += " Size: %s." % human_bytes(entry["size"])
        if entry.get("height"):
            state_text += " Quality: %dp." % entry["height"]
        if entry.get("qualityNote"):
            state_text += " " + entry["qualityNote"]
        rows.append(state_text + "</p>")
        if it.get("alternates"):
            others = ", ".join(str(a.get("sourceType") or "other") for a in it["alternates"])
            rows.append("<p><i>Fallback source: %s</i></p>" % others)
        self.details.setHtml("".join(rows))
        self.fav_btn.setText("Unfavorite" if it.get("id") in core.load_favorites().get("ids", []) else "Favorite")
        self.install_btn.setText(
            "Remove from library" if self.window.is_in_library(it.get("id")) else "Add to library"
        )
        self.download_btn.setEnabled(bool(item_download_url(it)))
        self.play_btn.setEnabled(bool(item_download_url(it)))

    def refresh_icons(self):
        """Show the latest light after a link check."""
        for index in range(self.results.count()):
            row = self.results.item(index)
            item = row.data(Qt.ItemDataRole.UserRole) or {}
            row.setIcon(self.window.status_icon(item))
            row.setToolTip(self.window.health_tooltip(item))
        if self._selected:
            self.show_details(self.results.currentItem())

    def download_selected(self):
        if not self._selected:
            return
        it = self._selected
        url = item_download_url(it)
        if not url:
            return
        core.start_download(url, it.get("name") or url.split("/")[-1], it.get("sha256"))
        self.window.downloads_page.refresh()
        self.window.go_to("downloads")

    # --- bulk download ---

    def _update_bulk_hint(self):
        count = len(self.results.selectedItems())
        total = self.results.count()
        if count > 1:
            self.bulk_hint.setText(f"{count} selected")
        elif total:
            self.bulk_hint.setText(f"{total} result(s) shown")
        else:
            self.bulk_hint.setText("")

    def select_item(self, item_id):
        for i in range(self.results.count()):
            item = self.results.item(i)
            data = item.data(Qt.ItemDataRole.UserRole) or {}
            if data.get("id") == item_id:
                self.results.setCurrentItem(item)
                self.results.scrollToItem(item)
                return True
        return False

    def _shown_items(self):
        return [
            self.results.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.results.count())
        ]

    def download_selected_items(self):
        items = [
            item.data(Qt.ItemDataRole.UserRole)
            for item in self.results.selectedItems()
        ]
        if not items:
            self.bulk_hint.setText("Select one or more items first.")
            return
        self._start_bulk(items)

    def download_all_shown(self):
        items = self._shown_items()
        if not items:
            self.bulk_hint.setText("Nothing to download.")
            return
        self._start_bulk(items)

    def play_selected(self):
        if self._selected:
            self.window.play_items([self._selected])

    def play_all(self):
        self.window.play_items(self._shown_items())

    def _start_bulk(self, items):
        result = core.start_bulk_downloads(items)
        started = len(result["started"])
        skipped = len(result["skipped"])
        text = f"Queued {started} download(s)."
        if skipped:
            text += f" Skipped {skipped}."
        self.bulk_hint.setText(text)
        self.window.downloads_page.refresh()

    def toggle_library(self):
        if not self._selected:
            return
        iid = self._selected.get("id")
        if self.window.is_in_library(iid):
            self.window.remove_from_library(iid)
        else:
            self.window.add_to_library(self._selected)
        self.show_details(self.results.currentItem())

    def favorite_selected(self):
        if not self._selected:
            return
        iid = self._selected.get("id")
        data = core.load_favorites()
        if iid in data["ids"]:
            data["ids"] = [x for x in data["ids"] if x != iid]
        else:
            data["ids"].append(iid)
        core.save_favorites(data)
        self.show_details(self.results.currentItem())
        self.window.refresh_library()
        self.window.refresh_home()


# ---------------------------------------------------------------------------
# Home page
# ---------------------------------------------------------------------------

class HomePage(QWidget):
    """Netflix-style home: a search bar, a layout toggle and content rows."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.grid_mode = False
        self.setObjectName("home")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 16)
        layout.setSpacing(14)

        head = QHBoxLayout()
        brand = QLabel("KINDVAULT")
        brand.setObjectName("homeBrand")
        head.addWidget(brand)
        head.addStretch(1)
        self.toggle_btn = QPushButton("Grid")
        self.toggle_btn.setObjectName("homeToggle")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setToolTip("Switch between content rows and one grid")
        self.toggle_btn.toggled.connect(self.set_grid_mode)
        head.addWidget(self.toggle_btn)
        layout.addLayout(head)

        self.search = QLineEdit()
        self.search.setObjectName("homeSearch")
        self.search.setPlaceholderText("Search by name, category or author...")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.run_search)
        layout.addWidget(self.search)

        self.status = QLabel("Loading catalogs...")
        self.status.setObjectName("homeStatus")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.holder = QWidget()
        self.holder.setObjectName("homeHolder")
        self.shelves = QVBoxLayout(self.holder)
        self.shelves.setContentsMargins(0, 0, 0, 0)
        self.shelves.setSpacing(18)
        self.scroll.setWidget(self.holder)
        layout.addWidget(self.scroll, 1)

        foot = QHBoxLayout()
        refresh = QPushButton("Refresh catalogs")
        refresh.clicked.connect(self.window.refresh_catalogs)
        foot.addWidget(refresh)
        foot.addStretch(1)
        layout.addLayout(foot)

    def set_grid_mode(self, checked):
        self.grid_mode = checked
        self.toggle_btn.setText("Rows" if checked else "Grid")
        self.refresh()

    def run_search(self):
        text = self.search.text().strip()
        if not text:
            return
        self.window.browse_page.search.setText(text)
        self.window.go_to("browse")

    def _card(self, item):
        name = str(item.get("name") or item.get("id") or "Untitled")
        meta = []
        if item.get("version"):
            meta.append("v" + str(item["version"]))
        if item.get("category"):
            meta.append(str(item["category"]))
        card = QPushButton(name if not meta else name + "\n" + " · ".join(meta))
        card.setObjectName("homeCard")
        card.setFixedSize(168, 92)
        card.setIcon(self.window.status_icon(item))
        card.setIconSize(QSize(10, 10))
        card.setToolTip(str(item.get("description") or name))
        card.clicked.connect(lambda _, it=item: self.window.open_item(it))
        return card

    def _shelf(self, title, items, grid=False):
        block = QWidget()
        box = QVBoxLayout(block)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("shelfTitle")
        box.addWidget(label)
        if grid:
            holder = QWidget()
            grid_box = QGridLayout(holder)
            grid_box.setContentsMargins(0, 0, 0, 0)
            grid_box.setSpacing(10)
            columns = 6
            for index, item in enumerate(items[:60]):
                grid_box.addWidget(self._card(item), index // columns, index % columns)
            grid_box.setColumnStretch(columns, 1)
            box.addWidget(holder)
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setFixedHeight(118)
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(10)
            for item in items[:30]:
                row.addWidget(self._card(item))
            row.addStretch(1)
            scroll.setWidget(row_widget)
            box.addWidget(scroll)
        return block

    def _clear_shelves(self):
        while self.shelves.count():
            entry = self.shelves.takeAt(0)
            widget = entry.widget()
            if widget:
                widget.deleteLater()

    def refresh(self):
        items = self.window.all_items()
        by_id = {item.get("id"): item for item in items}
        self._clear_shelves()
        if not items:
            if self.window._worker:
                self.status.setText("Loading catalogs...")
            else:
                self.status.setText("No catalog data yet. Press Refresh catalogs.")
            return
        if self.window.errors:
            self.status.setText(
                "Loaded %d item(s). %d repository error(s)."
                % (len(items), len(self.window.errors))
            )
        else:
            self.status.setText("Loaded %d item(s)." % len(items))

        installed = core.load_installed().get("items", [])
        favorites = core.load_favorites().get("ids", [])
        recents = core.load_recents().get("ids", [])
        recents_items = [by_id[i] for i in recents if i in by_id]
        library_items = [by_id.get(x.get("id"), x) for x in installed]
        favorite_items = [by_id[i] for i in favorites if i in by_id]

        if self.grid_mode:
            self.shelves.addWidget(self._shelf("All items", items, grid=True))
        else:
            if recents_items:
                self.shelves.addWidget(self._shelf("Continue watching", recents_items))
            if library_items:
                self.shelves.addWidget(self._shelf("My library", library_items))
            if favorite_items:
                self.shelves.addWidget(self._shelf("Favorites", favorite_items))
            groups = {}
            for item in items:
                group = str(item.get("category") or "").strip() or "More"
                groups.setdefault(group, []).append(item)
            for name in list(groups)[:12]:
                self.shelves.addWidget(self._shelf(name, groups[name]))
        self.shelves.addStretch(1)


# ---------------------------------------------------------------------------
# Library page
# ---------------------------------------------------------------------------

class LibraryPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Library")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        self.tabs = QTabWidget()
        self.installed_list = QListWidget()
        self.favorites_list = QListWidget()
        self.recents_list = QListWidget()
        self.updates_list = QListWidget()
        self.tabs.addTab(self.installed_list, "Installed")
        self.tabs.addTab(self.favorites_list, "Favorites")
        self.tabs.addTab(self.recents_list, "Recent")
        self.tabs.addTab(self.updates_list, "Updates")
        layout.addWidget(self.tabs, 1)

        row = QHBoxLayout()
        play_all = QPushButton("Play all")
        play_all.clicked.connect(self.play_all)
        play_selected = QPushButton("Play selected")
        play_selected.clicked.connect(self.play_selected)
        download_all = QPushButton("Download all")
        download_all.setToolTip("Download every item in the library")
        download_all.clicked.connect(self.download_all)
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_installed)
        export = QPushButton("Export installed list")
        export.clicked.connect(self.window.settings_page.export_installed)
        download_updates = QPushButton("Download updates")
        download_updates.clicked.connect(self.download_updates)
        row.addWidget(play_all)
        row.addWidget(play_selected)
        row.addWidget(download_all)
        row.addWidget(remove)
        row.addWidget(export)
        row.addWidget(download_updates)
        row.addStretch(1)
        layout.addLayout(row)

        self._updates = []

    def _add(self, widget, item, label):
        row = QListWidgetItem(label)
        row.setData(Qt.ItemDataRole.UserRole, item)
        row.setIcon(self.window.status_icon(item))
        row.setIconSize(QSize(12, 12))
        row.setToolTip(self.window.health_tooltip(item))
        widget.addItem(row)

    def refresh(self):
        items = {i.get("id"): i for i in self.window.all_items()}
        self.installed_list.clear()
        for x in core.load_installed().get("items", []):
            it = items.get(x.get("id"), x)
            self._add(self.installed_list, it, f"{x.get('name')}  ·  installed v{x.get('version') or '?'}")
        self.favorites_list.clear()
        for iid in core.load_favorites().get("ids", []):
            it = items.get(iid)
            if it:
                self._add(self.favorites_list, it, f"{it.get('name')}  ·  v{it.get('version') or '?'}")
        self.recents_list.clear()
        for iid in core.load_recents().get("ids", []):
            it = items.get(iid)
            if it:
                self._add(self.recents_list, it, f"{it.get('name')}  ·  v{it.get('version') or '?'}")
        self._updates = core.installed_updates(self.window.catalogs)
        self.updates_list.clear()
        for u in self._updates:
            self._add(
                self.updates_list, u,
                f"{u.get('name')}  ·  installed {u.get('installed') or '?'}  ·  latest {u.get('latest') or '?'}",
            )
        self.tabs.setTabText(3, f"Updates ({len(self._updates)})" if self._updates else "Updates")

    def _current_items(self):
        widget = self.tabs.currentWidget()
        return [
            widget.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(widget.count())
            if widget.item(i).data(Qt.ItemDataRole.UserRole)
        ]

    def play_all(self):
        self.window.play_items(self._current_items())

    def play_selected(self):
        widget = self.tabs.currentWidget()
        self.window.play_items([
            row.data(Qt.ItemDataRole.UserRole) for row in widget.selectedItems()
        ])

    def download_all(self):
        items = [item for item in self._current_items() if item_download_url(item)]
        if not items:
            return
        result = core.start_bulk_downloads(items)
        self.window.downloads_page.refresh()
        self.window.go_to("downloads")
        self.window.home_page.status.setText(
            "Queued %d download(s) from the library." % len(result["started"])
        )

    def download_updates(self):
        if not self._updates:
            return
        result = core.start_bulk_downloads(self._updates)
        started = len(result["started"])
        self.window.downloads_page.refresh()
        self.window.go_to("downloads")
        self.window.home_page.status.setText(f"Queued {started} update download(s).")

    def remove_installed(self):
        row = self.installed_list.currentItem()
        if row is None:
            return
        item = row.data(Qt.ItemDataRole.UserRole) or {}
        self.window.remove_from_library(item.get("id"))
        self.refresh()


# ---------------------------------------------------------------------------
# Downloads page
# ---------------------------------------------------------------------------

class DownloadsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Downloads")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        self.summary = QLabel("No downloads yet.")
        self.summary.setObjectName("muted")
        layout.addWidget(self.summary)

        row = QHBoxLayout()
        open_btn = QPushButton("Open download folder")
        open_btn.clicked.connect(lambda: open_local_folder(core.download_dir()))
        self.retry_btn = QPushButton("Retry failed")
        self.retry_btn.clicked.connect(self.retry_failed)
        self.cancel_all_btn = QPushButton("Cancel all")
        self.cancel_all_btn.clicked.connect(self.cancel_all)
        clear_btn = QPushButton("Clear finished")
        clear_btn.clicked.connect(self.clear_finished)
        row.addWidget(open_btn)
        row.addWidget(self.retry_btn)
        row.addWidget(self.cancel_all_btn)
        row.addWidget(clear_btn)
        row.addStretch(1)
        layout.addLayout(row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.holder = QWidget()
        self.rows = QVBoxLayout(self.holder)
        self.rows.addStretch(1)
        self.scroll.setWidget(self.holder)
        layout.addWidget(self.scroll, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(700)

    def clear_finished(self):
        core.clear_finished_downloads()
        self.refresh()

    def retry_failed(self):
        ids = core.retry_failed_downloads()
        self.refresh()
        if not ids:
            self.summary.setText("No failed downloads to retry.")

    def cancel_all(self):
        core.cancel_all_downloads()
        self.refresh()

    def refresh(self):
        with core.DOWNLOADS_LOCK:
            entries = [dict(v) for v in core.DOWNLOADS.values()]
        counts = {}
        for e in entries:
            counts[e.get("status")] = counts.get(e.get("status"), 0) + 1
        if entries:
            parts = [f"{counts[s]} {s}" for s in ("downloading", "queued", "done", "failed", "cancelled") if counts.get(s)]
            self.summary.setText(" · ".join(parts))
        else:
            self.summary.setText("No downloads yet.")
        self.retry_btn.setEnabled(bool(counts.get("failed") or counts.get("cancelled")))
        while self.rows.count():
            child = self.rows.takeAt(0)
            w = child.widget()
            if w:
                w.deleteLater()
        for d in entries:
            box = QWidget()
            box.setObjectName("downloadRow")
            l = QVBoxLayout(box)
            l.setContentsMargins(10, 8, 10, 8)
            head = QHBoxLayout()
            name = QLabel(d.get("name") or d.get("url"))
            status = QLabel(d.get("status") or "")
            head.addWidget(name, 1)
            head.addWidget(status)
            l.addLayout(head)
            bar = QProgressBar()
            total = d.get("total") or 0
            if total:
                bar.setMaximum(100)
                bar.setValue(int(d.get("progress", 0) * 100 / total))
            else:
                bar.setMaximum(0)
                bar.setValue(0)
            l.addWidget(bar)
            foot = QHBoxLayout()
            info = QLabel(self._row_info(d))
            info.setObjectName("muted")
            foot.addWidget(info, 1)
            if d.get("status") in ("queued", "downloading"):
                cancel = QPushButton("Cancel")
                cancel.clicked.connect(lambda _, i=d["id"]: core.cancel_download(i))
                foot.addWidget(cancel)
            if d.get("path"):
                play_btn = QPushButton("Play")
                play_btn.clicked.connect(lambda _, e=dict(d): self.window.play_items([e]))
                foot.addWidget(play_btn)
                open_btn = QPushButton("Show file")
                open_btn.clicked.connect(lambda _, p=d["path"]: open_local_folder(Path(p).parent))
                foot.addWidget(open_btn)
            l.addLayout(foot)
            if d.get("error"):
                err = QLabel(d["error"])
                err.setObjectName("error")
                l.addWidget(err)
            self.rows.addWidget(box)
        self.rows.addStretch(1)

    def _row_info(self, d):
        status = d.get("status") or ""
        total = d.get("total") or 0
        exact = d.get("exact")
        marker = ""
        if total:
            marker = " · exact size" if exact else " · estimated"
        quality = quality_text(d)
        if quality:
            marker += " · " + quality
        note = d.get("qualityNote") or ""
        if note:
            marker += " · " + note
        if status == "queued":
            return "Waiting for a free slot" + (" · " + human_bytes(total) if total else "") + marker
        if status == "cancelled":
            return "Cancelled"
        if status == "downloading":
            parts = [f"{human_bytes(d.get('progress'))} of {human_bytes(total)}" if total else human_bytes(d.get('progress'))]
            if d.get("speed"):
                parts.append(human_bytes(d["speed"]) + "/s")
            if d.get("eta"):
                parts.append(human_time(d["eta"]))
            return " · ".join(parts) + marker
        if status == "done":
            return human_bytes(d.get("progress") or total) + " saved" + marker
        return note


# ---------------------------------------------------------------------------
# Settings page
# ---------------------------------------------------------------------------

class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Settings")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        repos_group = QWidget()
        rl = QVBoxLayout(repos_group)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("Repositories"))
        self.repo_list = QListWidget()
        rl.addWidget(self.repo_list, 1)
        row = QHBoxLayout()
        add = QPushButton("Add repository")
        add.clicked.connect(self.add_repo)
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_repo)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch(1)
        rl.addLayout(row)
        layout.addWidget(repos_group, 1)

        form = QFormLayout()
        self.priority = QComboBox()
        self.priority.addItem("Synthetic server first", "server")
        self.priority.addItem("CloudStream repositories first", "repo")
        self.priority.setToolTip("The primary lane is used first. The other lane is the fallback.")
        self.priority.currentIndexChanged.connect(self.save_priority)
        form.addRow("Content priority", self.priority)
        self.quality = QComboBox()
        for value in core.QUALITY_CHOICES:
            self.quality.addItem("%dp" % value, value)
        self.quality.setToolTip(
            "Playback and downloads use this quality. If a stream does not have it, "
            "the app takes the next quality that is there."
        )
        self.quality.currentIndexChanged.connect(self.save_quality)
        form.addRow("Video quality", self.quality)
        self.link_summary = QLabel("")
        self.link_summary.setObjectName("muted")
        self.link_summary.setWordWrap(True)
        form.addRow("Links", self.link_summary)
        self.download_label = QLabel()
        change = QPushButton("Change download folder")
        change.clicked.connect(self.change_download_dir)
        self.data_label = QLabel()
        dlrow = QHBoxLayout()
        dlrow.addWidget(self.download_label, 1)
        dlrow.addWidget(change)
        form.addRow("Download folder", dlrow)
        data_row = QHBoxLayout()
        data_row.addWidget(self.data_label, 1)
        open_data = QPushButton("Open")
        open_data.clicked.connect(lambda: open_local_folder(core.DATA_DIR))
        data_row.addWidget(open_data)
        form.addRow("App data", data_row)
        layout.addLayout(form)

        network = QWidget()
        nl = QVBoxLayout(network)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.addWidget(QLabel("DNS"))
        dns_row = QHBoxLayout()
        self.dns_mode = QComboBox()
        for key, label in core.DNS_LABELS.items():
            self.dns_mode.addItem(label, key)
        self.dns_mode.currentIndexChanged.connect(self.save_dns)
        self.dns_custom = QLineEdit()
        self.dns_custom.setPlaceholderText("Custom DNS server, for example 1.1.1.1")
        self.dns_custom.editingFinished.connect(self.save_dns)
        dns_test = QPushButton("Test DNS")
        dns_test.clicked.connect(self.test_dns)
        dns_row.addWidget(self.dns_mode)
        dns_row.addWidget(self.dns_custom, 1)
        dns_row.addWidget(dns_test)
        nl.addLayout(dns_row)
        self.dns_result = QLabel("")
        self.dns_result.setObjectName("muted")
        self.dns_result.setWordWrap(True)
        nl.addWidget(self.dns_result)

        nl.addSpacing(10)
        nl.addWidget(QLabel("Cloudflare WARP (VPN)"))
        vpn_row = QHBoxLayout()
        self.vpn_status = QLabel("Checking WARP...")
        self.vpn_status.setObjectName("muted")
        self.vpn_status.setWordWrap(True)
        self.vpn_connect = QPushButton("Connect VPN")
        self.vpn_connect.clicked.connect(self.connect_vpn)
        self.vpn_disconnect = QPushButton("Disconnect VPN")
        self.vpn_disconnect.clicked.connect(self.disconnect_vpn)
        vpn_get = QPushButton("Get WARP")
        vpn_get.setToolTip("Open the Cloudflare WARP download page")
        vpn_get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(core.WARP_SITE)))
        vpn_row.addWidget(self.vpn_status, 1)
        vpn_row.addWidget(self.vpn_connect)
        vpn_row.addWidget(self.vpn_disconnect)
        vpn_row.addWidget(vpn_get)
        nl.addLayout(vpn_row)
        layout.addWidget(network)

        bottom = QHBoxLayout()
        cache = QPushButton("Clear cache")
        cache.clicked.connect(self.clear_cache)
        export = QPushButton("Export installed")
        export.clicked.connect(self.export_installed)
        export_setup = QPushButton("Export setup")
        export_setup.setToolTip("Save repositories, installed items, favorites and recents")
        export_setup.clicked.connect(self.export_setup_file)
        import_setup = QPushButton("Import setup")
        import_setup.clicked.connect(self.import_setup_file)
        check_all = QPushButton("Test all sources")
        check_all.setToolTip(
            "Test every link in the server and the repositories at once. "
            "The app shows a light for each result"
        )
        check_all.clicked.connect(self.check_all_links)
        about = QPushButton("About")
        about.clicked.connect(self.show_about)
        bottom.addWidget(check_all)
        bottom.addWidget(about)
        bottom.addWidget(cache)
        bottom.addWidget(export)
        bottom.addWidget(export_setup)
        bottom.addWidget(import_setup)
        bottom.addStretch(1)
        layout.addLayout(bottom)

        self.refresh()

    def refresh(self):
        self.repo_list.clear()
        summary = core.repo_health(self.window.catalogs, self.window.errors)
        for repo in core.load_settings().get("repos", []):
            url = repo.get("url")
            entry = summary.get(url) or {}
            state = entry.get("state") or "unknown"
            row = QListWidgetItem(url)
            row.setIcon(dot_icon(STATE_COLORS.get(state, STATE_COLORS["unknown"])))
            row.setIconSize(QSize(12, 12))
            row.setToolTip("%s: %s" % (STATE_NAMES.get(state, state), entry.get("reason") or ""))
            self.repo_list.addItem(row)
        self.priority.blockSignals(True)
        self.priority.setCurrentIndex(0 if core.source_priority() == "server" else 1)
        self.priority.blockSignals(False)
        self.quality.blockSignals(True)
        index = self.quality.findData(core.video_quality())
        self.quality.setCurrentIndex(index if index >= 0 else 0)
        self.quality.blockSignals(False)
        self.link_summary.setText(self._link_summary())
        self.download_label.setText(str(core.download_dir()))
        self.data_label.setText(str(core.DATA_DIR))
        self._set_dns_value()
        self._show_dns_status()
        self.refresh_vpn_status()

    def show_about(self):
        QMessageBox.about(
            self,
            "About CineVault",
            "<h2>CineVault</h2>"
            "<p>A native desktop app to stream movies.</p>"
            "<p>Play and download at the quality you choose, from 320p up to 4K. "
            "If a stream does not have that quality, the app uses the next one that is there.</p>"
            "<p>Version 1.6.0</p>"
        )

        # --- DNS ---

    def _set_dns_value(self):
        s = core.load_settings()
        mode = core.dns_mode()
        index = self.dns_mode.findData(mode)
        self.dns_mode.blockSignals(True)
        self.dns_mode.setCurrentIndex(index if index >= 0 else 0)
        self.dns_mode.blockSignals(False)
        self.dns_custom.blockSignals(True)
        self.dns_custom.setText(str(s.get("dns_custom") or ""))
        self.dns_custom.blockSignals(False)
        self.dns_custom.setEnabled(mode == "custom")

    def save_dns(self):
        mode = self.dns_mode.currentData() or "system"
        custom = self.dns_custom.text().strip()
        if mode == "custom":
            ok, reason = core.is_valid_dns_server(custom)
            if not ok:
                self.dns_result.setText(reason)
                return
        s = core.load_settings()
        s["dns_mode"] = mode
        s["dns_custom"] = custom
        core.save_settings(s)
        core.clear_dns_cache()
        self._set_dns_value()
        self._show_dns_status()

    def _show_dns_status(self):
        fallback = core.last_dns_fallback()
        if fallback:
            self.dns_result.setText(
                "%s did not answer. The app used system DNS for %s."
                % (fallback["server"], fallback["host"])
            )
            return
        server = core.dns_server()
        self.dns_result.setText("DNS server: %s" % server if server else "Using system DNS.")

    def test_dns(self):
        self.dns_result.setText("Testing DNS...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = core.check_dns("cloudflare.com")
        finally:
            QApplication.restoreOverrideCursor()
        if not result["ok"]:
            self.dns_result.setText("DNS test failed (%s): %s" % (result["server"], result["error"]))
        elif result["fallback"]:
            self.dns_result.setText(
                "%s did not answer. The app used system DNS. cloudflare.com is %s"
                % (result["fallback_server"], ", ".join(result["addresses"]))
            )
        else:
            self.dns_result.setText(
                "DNS works (%s, %d ms). cloudflare.com is %s"
                % (result["server"], result["ms"], ", ".join(result["addresses"]))
            )

    # --- Cloudflare WARP ---

    def refresh_vpn_status(self):
        status = core.warp_status()
        state = status.get("state")
        if not status.get("installed"):
            self.vpn_status.setText("Cloudflare WARP is not installed. Press Get WARP.")
            self.vpn_connect.setEnabled(False)
            self.vpn_disconnect.setEnabled(False)
            return
        labels = {
            "connected": "VPN is on",
            "disconnected": "VPN is off",
            "connecting": "VPN is connecting",
            "unregistered": "WARP is installed but not registered. Connect sets it up.",
            "unknown": "VPN state unknown",
        }
        self.vpn_status.setText(labels.get(state, "VPN state: %s" % state))
        self.vpn_connect.setEnabled(state in ("disconnected", "unregistered", "unknown"))
        self.vpn_disconnect.setEnabled(state == "connected")

    def connect_vpn(self):
        self.vpn_status.setText("Connecting Cloudflare WARP...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = core.warp_connect()
        finally:
            QApplication.restoreOverrideCursor()
        self.refresh_vpn_status()
        if not result.get("ok"):
            self.vpn_status.setText(result.get("message") or "Could not connect")
            QMessageBox.warning(self, "Cloudflare WARP", result.get("message") or "Could not connect")

    def disconnect_vpn(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = core.warp_disconnect()
        finally:
            QApplication.restoreOverrideCursor()
        self.refresh_vpn_status()
        if not result.get("ok"):
            self.vpn_status.setText(result.get("message") or "Could not disconnect")
            QMessageBox.warning(self, "Cloudflare WARP", result.get("message") or "Could not disconnect")

    def save_priority(self):
        lane = self.priority.currentData() or "server"
        core.set_source_priority(lane)
        self.window.refresh_catalogs()
        self.window.refresh_all()
        self.link_summary.setText(self._link_summary())

    def save_quality(self):
        value = self.quality.currentData()
        core.set_video_quality(value)
        self.link_summary.setText(self._link_summary())
        self.window.refresh_library()

    def _link_summary(self):
        counts = {"green": 0, "yellow": 0, "red": 0}
        for item in self.window.all_items():
            entry = self.window.health_for(item)
            if entry.get("state") in counts:
                counts[entry["state"]] += 1
        quality = "Quality %dp." % core.video_quality()
        if not any(counts.values()):
            return quality + " No link checks yet. Press Test all sources."
        return "%s Primary: %s. Green %d, yellow %d, red %d." % (
            quality, core.LANES[core.source_priority()],
            counts["green"], counts["yellow"], counts["red"],
        )

    def check_all_links(self):
        """Test every link in every lane at once, fresh, and light them all."""
        count = self.window.test_all()
        if not count:
            self.link_summary.setText("There is no item to test. Press Refresh catalogs.")
            return
        self.link_summary.setText("Testing %d link(s) at %dp..." % (count, core.video_quality()))

    def add_repo(self):
        from PyQt6.QtWidgets import QInputDialog
        url, ok = QInputDialog.getText(self, "Add repository", "Repository URL")
        if not ok or not url.strip():
            return
        url = url.strip()
        good, reason = core.is_valid_repo_url(url)
        if not good:
            QMessageBox.warning(self, "Invalid URL", reason)
            return
        s = core.load_settings()
        if not any(x.get("url") == url for x in s["repos"]):
            s["repos"].append({"url": url, "kind": "auto"})
            core.save_settings(s)
        self.refresh()
        self.window.refresh_catalogs()

    def remove_repo(self):
        row = self.repo_list.currentRow()
        if row < 0:
            return
        s = core.load_settings()
        if row < len(s["repos"]):
            del s["repos"][row]
            core.save_settings(s)
        self.refresh()
        self.window.refresh_catalogs()

    def change_download_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Choose download folder", str(core.download_dir()))
        if d:
            core.set_download_dir(d)
            self.refresh()

    def clear_cache(self):
        for p in core.CACHE_DIR.glob("*.json"):
            try:
                p.unlink()
            except Exception:
                pass
        QMessageBox.information(self, "Cache", "Catalog cache cleared.")

    def export_installed(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export installed list", "installed.json", "JSON (*.json)")
        if not path:
            return
        Path(path).write_text(json.dumps(core.load_installed(), indent=2), encoding="utf-8")

    def export_setup_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export setup", "streaming-setup.json", "JSON (*.json)")
        if not path:
            return
        Path(path).write_text(json.dumps(core.export_setup(), indent=2), encoding="utf-8")
        QMessageBox.information(self, "Setup saved", f"Saved to {path}")

    def import_setup_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import setup", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", f"Could not read the file: {exc}")
            return
        ok, message = core.import_setup(data)
        if not ok:
            QMessageBox.warning(self, "Import failed", message)
            return
        self.refresh()
        self.window.refresh_all()
        self.window.refresh_catalogs()
        QMessageBox.information(self, "Setup imported", message)


# ---------------------------------------------------------------------------
# Media player (MX Player style grid playlist)
# ---------------------------------------------------------------------------

class PlayerWindow(QDialog):
    """Stream a list of links and show the playlist as a grid."""

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setObjectName("player")
        self.setWindowTitle("Player")
        self.resize(1060, 660)
        self.items = [dict(i) for i in items]
        self.index = -1
        self.duration = 0

        main = QHBoxLayout(self)
        main.setContentsMargins(12, 12, 12, 12)

        stage = QVBoxLayout()
        self.video = QVideoWidget()
        self.video.setMinimumSize(480, 270)
        self.video.setStyleSheet("background: #000000;")
        stage.addWidget(self.video, 1)

        self.message = QLabel("")
        self.message.setObjectName("playerLabel")
        self.message.setWordWrap(True)
        stage.addWidget(self.message)

        controls = QHBoxLayout()
        self.play_btn = QPushButton("Pause")
        self.play_btn.setFixedWidth(80)
        self.play_btn.clicked.connect(self.toggle_play)
        stop_btn = QPushButton("Stop")
        stop_btn.clicked.connect(self.stop)
        prev_btn = QPushButton("Previous")
        prev_btn.clicked.connect(lambda: self.step(-1))
        next_btn = QPushButton("Next")
        next_btn.clicked.connect(lambda: self.step(1))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(self.seek)
        self.time_label = QLabel("0:00 / 0:00")
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(80)
        self.volume.setFixedWidth(90)
        full_btn = QPushButton("Fullscreen")
        full_btn.clicked.connect(self.toggle_fullscreen)
        controls.addWidget(self.play_btn)
        controls.addWidget(stop_btn)
        controls.addWidget(prev_btn)
        controls.addWidget(next_btn)
        controls.addWidget(self.slider, 1)
        controls.addWidget(self.time_label)
        controls.addWidget(QLabel("Volume"))
        controls.addWidget(self.volume)
        controls.addWidget(full_btn)
        stage.addLayout(controls)
        main.addLayout(stage, 1)

        side = QVBoxLayout()
        side.addWidget(QLabel("Playlist"))
        self.playlist = QListWidget()
        self.playlist.setObjectName("playlist")
        self.playlist.setViewMode(QListWidget.ViewMode.IconMode)
        self.playlist.setGridSize(QSize(124, 92))
        self.playlist.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.playlist.setMovement(QListWidget.Movement.Static)
        self.playlist.setWordWrap(True)
        self.playlist.setFixedWidth(280)
        for number, item in enumerate(self.items):
            row = QListWidgetItem(item.get("name") or "Stream %d" % (number + 1))
            row.setToolTip(item.get("url") or "")
            self.playlist.addItem(row)
        self.playlist.currentRowChanged.connect(self.load_row)
        side.addWidget(self.playlist, 1)
        main.addLayout(side)

        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.volume.valueChanged.connect(lambda value: self.audio.setVolume(value / 100.0))
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self.on_position)
        self.player.durationChanged.connect(self.on_duration)
        self.player.playbackStateChanged.connect(self.on_state)
        self.player.mediaStatusChanged.connect(self.on_media_status)
        self.player.errorOccurred.connect(self.on_error)
        if self.items:
            self.playlist.setCurrentRow(0)
        self.play_btn.setFocus()

    def load_row(self, row):
        if not (0 <= row < len(self.items)):
            return
        self.index = row
        item = self.items[row]
        self.message.setText("Loading %s..." % (item.get("name") or "stream"))
        self.player.setSource(QUrl(item.get("url") or ""))
        self.player.play()
        self.setWindowTitle("Player – %s" % (item.get("name") or "Stream"))

    def step(self, delta):
        row = self.index + delta
        if 0 <= row < len(self.items):
            self.playlist.setCurrentRow(row)
        elif self.player:
            self.player.stop()

    def toggle_play(self):
        if self.index < 0 and self.items:
            self.playlist.setCurrentRow(0)
        elif self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop(self):
        self.player.stop()
        self.slider.setValue(0)

    def seek(self, position):
        self.player.setPosition(position)

    def on_position(self, position):
        self.slider.setValue(position)
        self.time_label.setText(
            "%s / %s" % (media_time(position), media_time(self.duration))
        )

    def on_duration(self, duration):
        self.duration = duration
        self.slider.setRange(0, duration)

    def on_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText("Pause" if playing else "Play")

    def on_media_status(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.step(1)

    def on_error(self, error, text):
        self.message.setText("Cannot play this link: %s" % (text or error))

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.showNormal()
            return
        if event.key() == Qt.Key.Key_Space:
            self.toggle_play()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Floating sources box
# ---------------------------------------------------------------------------

class SourcesPanel(QDialog):
    """The floating box: swap primary and secondary, see what is installed."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setObjectName("sourcesPanel")
        self.setWindowTitle("Sources")
        self.setMinimumWidth(430)
        self.setMinimumHeight(540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)

        head = QHBoxLayout()
        title = QLabel("Sources")
        title.setObjectName("pageTitle")
        head.addWidget(title)
        head.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        head.addWidget(close)
        layout.addLayout(head)

        # One big light for each lane, so the user sees the health at once.
        lights = QHBoxLayout()
        self.server_light = QLabel("")
        self.repo_light = QLabel("")
        for light in (self.server_light, self.repo_light):
            light.setTextFormat(Qt.TextFormat.RichText)
            light.setWordWrap(True)
            light.setMinimumHeight(52)
        lights.addWidget(self.server_light, 1)
        lights.addWidget(self.repo_light, 1)
        layout.addLayout(lights)

        switch = QHBoxLayout()
        self.primary_btn = QPushButton()
        self.primary_btn.setObjectName("laneButton")
        self.secondary_btn = QPushButton()
        self.secondary_btn.setObjectName("laneButton")
        self.primary_btn.clicked.connect(self.swap_primary)
        self.secondary_btn.clicked.connect(self.swap_secondary)
        switch.addWidget(self.primary_btn, 1)
        switch.addWidget(self.secondary_btn, 1)
        layout.addLayout(switch)

        self.hint = QLabel("")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        quality_row = QHBoxLayout()
        quality_row.addWidget(QLabel("Quality"))
        self.quality = QComboBox()
        for value in core.QUALITY_CHOICES:
            self.quality.addItem("%dp" % value, value)
        self.quality.setToolTip(
            "Playback and downloads use this quality. If a stream does not have it, "
            "the app takes the next quality that is there."
        )
        self.quality.currentIndexChanged.connect(self.save_quality)
        quality_row.addWidget(self.quality, 1)
        layout.addLayout(quality_row)

        self.installed_label = QLabel("Installed")
        layout.addWidget(self.installed_label)
        self.installed = QListWidget()
        self.installed.itemClicked.connect(self.open_item)
        layout.addWidget(self.installed, 1)

        layout.addWidget(QLabel("Repositories"))
        self.repos = QListWidget()
        self.repos.setMaximumHeight(140)
        self.repos.itemClicked.connect(lambda _row: self.window.go_to("settings"))
        layout.addWidget(self.repos)

        row = QHBoxLayout()
        check = QPushButton("Test all")
        check.setToolTip("Test every link in both lanes at once")
        check.clicked.connect(self.test_all)
        settings = QPushButton("Settings")
        settings.clicked.connect(lambda: (self.accept(), self.window.go_to("settings")))
        row.addWidget(check)
        row.addWidget(settings)
        row.addStretch(1)
        layout.addLayout(row)
        self.refresh()

    def test_all(self):
        """Test every item in both lanes and light them all."""
        count = self.window.test_all()
        self.hint.setText(
            "Testing %d link(s) at %dp..." % (count, core.video_quality())
            if count else "There is no item to test. Press Refresh catalogs."
        )

    def save_quality(self):
        core.set_video_quality(self.quality.currentData())
        self.window.refresh_library()

    def swap_primary(self):
        self.swap()

    def swap_secondary(self):
        self.swap()

    def swap(self):
        """Make the other lane primary."""
        lane = core.ordered_lanes()[1]
        core.set_source_priority(lane)
        self.window.refresh_all()
        self.window.refresh_catalogs()
        self.refresh()

    def open_item(self, row):
        item = row.data(Qt.ItemDataRole.UserRole)
        if item:
            self.accept()
            self.window.open_item(item)

    def refresh(self):
        lanes = core.ordered_lanes()
        self.primary_btn.setText("Primary\n%s" % core.LANES[lanes[0]])
        self.secondary_btn.setText("Secondary\n%s" % core.LANES[lanes[1]])
        self.hint.setText(
            "Tap a lane to swap it. The %s lane shows first and its link is used first. "
            "The other lane is the fallback." % core.LANES[lanes[0]]
        )
        self.quality.blockSignals(True)
        index = self.quality.findData(core.video_quality())
        self.quality.setCurrentIndex(index if index >= 0 else 0)
        self.quality.blockSignals(False)
        lane_lights = core.lane_health(self.window.catalogs, self.window.errors)
        self.server_light.setText(light_html("Synthetic server", lane_lights.get("server")))
        self.repo_light.setText(light_html("Repositories", lane_lights.get("repo")))

        installed_ids = {x.get("id") for x in core.load_installed().get("items", [])}
        items = [item for lane in lanes for item in self.window.all_items() if core.item_lane(item) == lane]
        shown = [item for item in items if item.get("id") in installed_ids]
        if shown:
            self.installed_label.setText("Installed (%d)" % len(shown))
        else:
            shown = items[:60]
            self.installed_label.setText("Installed\nNothing installed yet. These are the catalog items.")
        self.installed.clear()
        for item in shown:
            entry = self.window.health_for(item)
            state = entry.get("state") or "unknown"
            row = QListWidgetItem(item.get("name") or item.get("id") or "Item")
            row.setIcon(dot_icon(STATE_COLORS.get(state, STATE_COLORS["unknown"])))
            row.setIconSize(QSize(12, 12))
            row.setData(Qt.ItemDataRole.UserRole, item)
            row.setToolTip("%s: %s" % (STATE_NAMES.get(state, state), entry.get("reason") or ""))
            self.installed.addItem(row)

        summary = core.repo_health(self.window.catalogs, self.window.errors)
        counts = {cat.get("sourceUrl"): len(cat.get("items") or []) for cat in self.window.catalogs}
        self.repos.clear()
        for repo in core.load_settings().get("repos", []):
            url = repo.get("url")
            entry = summary.get(url) or {}
            state = entry.get("state") or "unknown"
            row = QListWidgetItem("%s  (%d items)" % (url, counts.get(url, 0)) if url in counts else url)
            row.setIcon(dot_icon(STATE_COLORS.get(state, STATE_COLORS["unknown"])))
            row.setIconSize(QSize(12, 12))
            row.setToolTip("%s: %s" % (STATE_NAMES.get(state, state), entry.get("reason") or ""))
            self.repos.addItem(row)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CineVault")
        self.resize(1180, 760)

        self.catalogs = []
        self.errors = []
        self._worker = None
        self.player = None
        self.health = {}
        self._health_worker = None
        self._health_callbacks = []

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header.setObjectName("header")
        hlayout = QHBoxLayout(header)
        hlayout.setContentsMargins(18, 12, 18, 12)
        brand = QLabel("CINEVAULT")
        brand.setObjectName("brand")
        hlayout.addWidget(brand)
        hlayout.addStretch(1)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFlow(QListWidget.Flow.LeftToRight)
        self.nav.setWrapping(False)
        self.nav.setFixedHeight(44)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for name in ("Home", "Browse", "Library", "Downloads", "Settings"):
            self.nav.addItem(name)
        self.nav.currentRowChanged.connect(self._nav_changed)
        hlayout.addWidget(self.nav)
        layout.addWidget(header)

        self.stack = QStackedWidget()
        self.home_page = HomePage(self)
        self.browse_page = BrowsePage(self)
        self.library_page = LibraryPage(self)
        self.downloads_page = DownloadsPage(self)
        self.settings_page = SettingsPage(self)
        for p in (self.home_page, self.browse_page, self.library_page, self.downloads_page, self.settings_page):
            self.stack.addWidget(p)
        layout.addWidget(self.stack, 1)

        self.setCentralWidget(root)
        self.nav.setCurrentRow(0)

        # Floating square button, bottom right, like the CloudStream sources box.
        self.source_button = QPushButton("\u25a6")
        self.source_button.setObjectName("sourceFab")
        self.source_button.setFixedSize(54, 54)
        self.source_button.setToolTip("Sources: swap primary and secondary, see installed plugins")
        self.source_button.setParent(self)
        self.source_button.clicked.connect(self.open_sources)
        self.source_panel = SourcesPanel(self)
        self.source_button.show()
        self.source_button.raise_()

        # Menu bar
        menu = self.menuBar()
        file_menu = menu.addMenu("File")
        refresh_action = QAction("Refresh catalogs", self)
        refresh_action.setShortcut(QKeySequence("Ctrl+R"))
        refresh_action.triggered.connect(self.refresh_catalogs)
        file_menu.addAction(refresh_action)
        quit_action = QAction("Quit", self)
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        search_action = QAction("Search", self)
        search_action.setShortcut(QKeySequence("Ctrl+F"))
        search_action.triggered.connect(self.focus_search)
        file_menu.addAction(search_action)

        open_menu = menu.addMenu("Open")
        data_action = QAction("App data folder", self)
        data_action.triggered.connect(lambda: open_local_folder(core.DATA_DIR))
        open_menu.addAction(data_action)
        dl_action = QAction("Download folder", self)
        dl_action.triggered.connect(lambda: open_local_folder(core.download_dir()))
        open_menu.addAction(dl_action)
        stream_action = QAction("Play stream link...", self)
        stream_action.triggered.connect(self.play_stream_link)
        open_menu.addAction(stream_action)

        # Ctrl+1 to Ctrl+5 switch pages.
        for row in range(5):
            act = QAction(self)
            act.setShortcut(QKeySequence(f"Ctrl+{row + 1}"))
            act.triggered.connect(lambda _=False, r=row: self.nav.setCurrentRow(r))
            self.addAction(act)

        self.apply_style()
        self.source_button.move(self.width() - 78, self.height() - 78)
        self.refresh_all()
        self.refresh_catalogs()

    def apply_style(self):
        self.setStyleSheet("""
            QWidget { background: #0b0f1a; color: #e6e9f0; font-family: "Segoe UI", "Helvetica Neue", system-ui, sans-serif; }
            QMainWindow { background: #0b0f1a; }
            QWidget#header { background: #121826; border-bottom: 1px solid #1f2a3d; }
            QLabel#brand { color: #f5a623; font-family: system-ui, sans-serif; font-size: 18px; font-weight: 800; letter-spacing: 3px; }
            QListWidget#nav { background: transparent; border: none; font-family: system-ui, sans-serif; font-size: 13px; }
            QListWidget#nav::item { padding: 8px 14px; margin: 0 4px; border-radius: 8px; color: #e6e9f0; }
            QListWidget#nav::item:selected { background: #f5a623; color: #0b0f1a; }
            QLabel#pageTitle { font-size: 26px; font-weight: 700; color: #f5a623; }
            QLabel#muted { color: #9aa3b2; font-family: system-ui, sans-serif; font-size: 12px; }
            QLabel#error { color: #ff6b6b; font-family: system-ui, sans-serif; font-size: 12px; }
            QWidget#downloadRow { background: #121826; border: 1px solid #1f2a3d; border-radius: 10px; }
            QPushButton { background: #f5a623; color: #0b0f1a; border: 1px solid #f5a623; border-radius: 8px; padding: 7px 12px; font-family: system-ui, sans-serif; font-size: 12px; font-weight: 600; }
            QPushButton:hover { background: #ffb84d; }
            QLineEdit, QComboBox, QListWidget, QTextBrowser { background: #121826; border: 1px solid #1f2a3d; border-radius: 8px; font-family: system-ui, sans-serif; font-size: 13px; color: #e6e9f0; }
            QListWidget::item { padding: 6px; }
            QListWidget::item:selected { background: #1f2a3d; color: #f5a623; }
            QTabWidget::pane { border: 1px solid #1f2a3d; }
            QProgressBar { border: 1px solid #1f2a3d; border-radius: 6px; text-align: center; height: 16px; background: #121826; }
            QProgressBar::chunk { background: #f5a623; }

            QWidget#home { background: #050810; }
            QWidget#homeHolder { background: #050810; }
            QLabel#homeBrand { color: #f5a623; font-family: system-ui, sans-serif; font-size: 16px; font-weight: 800; letter-spacing: 3px; }
            QLineEdit#homeSearch { background: #121826; color: #e6e9f0; border: 1px solid #1f2a3d; border-radius: 20px; padding: 8px 14px; font-size: 14px; }
            QLabel#homeStatus { color: #9aa3b2; font-family: system-ui, sans-serif; font-size: 12px; }
            QLabel#shelfTitle { color: #f5a623; font-family: system-ui, sans-serif; font-size: 18px; font-weight: 700; }
            QWidget#homeHolder QWidget, QWidget#home QScrollArea QWidget { background: transparent; }
            QPushButton#homeToggle { background: #121826; color: #e6e9f0; border: 1px solid #1f2a3d; border-radius: 18px; padding: 6px 16px; }
            QPushButton#homeToggle:checked { background: #f5a623; color: #0b0f1a; border-color: #f5a623; }
            QPushButton#homeCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1a2236, stop:1 #0b0f1a); color: #e6e9f0; border: 1px solid #1f2a3d; border-radius: 10px; text-align: left; padding: 10px; font-family: system-ui, sans-serif; font-size: 12px; font-weight: 600; }
            QPushButton#homeCard:hover { border: 1px solid #f5a623; }
            QWidget#home QScrollArea { background: #050810; border: none; }
            QWidget#home QScrollBar:horizontal { background: #050810; height: 8px; }
            QWidget#home QScrollBar::handle:horizontal { background: #1f2a3d; border-radius: 4px; }

            QDialog#player { background: #050810; }
            QDialog#player QLabel { color: #d8d8e0; font-family: system-ui, sans-serif; font-size: 12px; }
            QLabel#playerLabel { color: #9aa3b2; }
            QListWidget#playlist { background: #121826; color: #e0e0e0; border: 1px solid #1f2a3d; border-radius: 8px; }
            QListWidget#playlist::item { padding: 6px; border-radius: 6px; }
            QListWidget#playlist::item:selected { background: #f5a623; color: #0b0f1a; }

            QPushButton#sourceFab { background: #f5a623; color: #0b0f1a; border: none; border-radius: 14px; font-size: 22px; }
            QPushButton#sourceFab:hover { background: #ffb84d; }
            QDialog#sourcesPanel { background: #0b0f1a; }
            QPushButton#laneButton { background: #121826; color: #e6e9f0; border: 1px solid #1f2a3d; border-radius: 10px; padding: 8px; text-align: left; }
            QPushButton#laneButton:hover { background: #1f2a3d; border-color: #f5a623; }
        """)

    # --- navigation ---

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "source_button"):
            self.source_button.move(
                self.width() - self.source_button.width() - 24,
                self.height() - self.source_button.height() - 24,
            )
            self.source_button.raise_()

    def open_sources(self):
        self.source_panel.refresh()
        self.source_panel.show()
        self.source_panel.raise_()

    # --- link lights ---

    def health_for(self, item):
        entry = self.health.get(core.health_key(item))
        if not entry:
            entry = core.cached_health(item)
        if not entry:
            return {"state": "unknown", "size": 0, "reason": "Not checked yet."}
        return entry

    def status_icon(self, item):
        state = self.health_for(item).get("state") or "unknown"
        return dot_icon(STATE_COLORS.get(state, STATE_COLORS["unknown"]))

    def health_tooltip(self, item):
        entry = self.health_for(item)
        state = entry.get("state") or "unknown"
        text = "%s: %s" % (STATE_NAMES.get(state, state), entry.get("reason") or "")
        if entry.get("size"):
            text += "  %s" % human_bytes(entry["size"])
        if entry.get("height"):
            text += "  %dp" % entry["height"]
        if entry.get("qualityNote"):
            text += "  " + entry["qualityNote"]
        return text

    def check_links(self, items, on_done=None, force=False):
        items = [item for item in items if item]
        if not items:
            return
        if on_done:
            self._health_callbacks.append(on_done)
        if self._health_worker and self._health_worker.isRunning():
            return
        self._health_worker = HealthWorker(items, force=force)
        self._health_worker.finished_ok.connect(self._health_ready)
        self._health_worker.start()

    def test_all(self):
        """Test every link in every lane at once. Return how many were queued."""
        items = self.all_items()
        self.check_links(items, self._after_test_all, force=True)
        return len(items)

    def _after_test_all(self):
        self.settings_page.refresh()
        if self.source_panel.isVisible():
            self.source_panel.refresh()

    def _health_ready(self, result):
        self.health.update(result or {})
        self._health_worker = None
        self.browse_page.refresh_icons()
        self.library_page.refresh()
        self.home_page.refresh()
        self.settings_page.refresh()
        if self.source_panel.isVisible():
            self.source_panel.refresh()
        callbacks, self._health_callbacks = self._health_callbacks, []
        for callback in callbacks:
            try:
                callback()
            except Exception:
                pass

    def _nav_changed(self, row):
        self.stack.setCurrentIndex(row)
        if row == 0:
            self.home_page.refresh()
        elif row == 1:
            self.browse_page.apply_filter()
        elif row == 2:
            self.refresh_library()
        elif row == 3:
            self.downloads_page.refresh()
        elif row == 4:
            self.settings_page.refresh()

    def go_to(self, name):
        idx = {"home": 0, "browse": 1, "library": 2, "downloads": 3, "settings": 4}.get(name, 0)
        self.nav.setCurrentRow(idx)

    def focus_search(self):
        self.go_to("browse")
        self.browse_page.search.setFocus()
        self.browse_page.search.selectAll()

    def show_item(self, item_id):
        """Jump to an item in Browse."""
        self.go_to("browse")
        if not self.browse_page.select_item(item_id):
            self.browse_page.search.clear()
            self.browse_page.source.setCurrentIndex(0)
            self.browse_page.apply_filter()
            self.browse_page.select_item(item_id)

    # --- library and playback ---

    def is_in_library(self, item_id):
        return any(
            x.get("id") == item_id for x in core.load_installed().get("items", [])
        )

    def add_to_library(self, item):
        iid = item.get("id")
        data = core.load_installed()
        if not any(x.get("id") == iid for x in data["items"]):
            data["items"].append({
                "id": iid,
                "name": item.get("name"),
                "version": item.get("version"),
                "url": item_download_url(item),
                "sha256": item.get("sha256"),
                "installedAt": time.time(),
            })
            core.save_installed(data)
        self.touch_recent(iid)
        self.refresh_library()
        self.refresh_home()

    def remove_from_library(self, item_id):
        data = core.load_installed()
        data["items"] = [x for x in data["items"] if x.get("id") != item_id]
        core.save_installed(data)
        self.refresh_library()
        self.refresh_home()

    def touch_recent(self, item_id):
        if not item_id:
            return
        data = core.load_recents()
        ids = [x for x in data.get("ids", []) if x != item_id]
        ids.insert(0, item_id)
        data["ids"] = ids[:20]
        core.save_recents(data)

    def open_item(self, item):
        ItemDialog(self, item).exec()

    def play_stream_link(self):
        from PyQt6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getText(
            self, "Play stream", "Stream link or file path"
        )
        if not ok or not text.strip():
            return
        text = text.strip()
        if "://" not in text:
            path = Path(text)
            if not path.exists():
                QMessageBox.warning(
                    self, "Play stream", "Enter a full link or an existing file path."
                )
                return
            text = QUrl.fromLocalFile(str(path)).toString()
        name = text.rsplit("/", 1)[-1] or "Stream"
        self.play_items([{"name": name, "url": text}])

    def stream_for(self, item):
        """Return the best link to play: a local file, then the real media link."""
        path = str(item.get("path") or "")
        if path and Path(path).exists():
            return QUrl.fromLocalFile(path).toString()
        found = core.resolve_item_stream(item)
        if found:
            wanted = core.video_quality()
            return media.best_media_url(found["source"], wanted) or found["link"]
        return item_download_url(item)

    def play_items(self, items):
        """Open the player with every item that has a link or a local file."""
        if not MEDIA_AVAILABLE:
            QMessageBox.warning(
                self,
                "Media player",
                "The media player is not available. Install PyQt6 with QtMultimedia.",
            )
            return
        playable = []
        for item in items:
            url = self.stream_for(item)
            if not url:
                continue
            playable.append({
                "name": str(item.get("name") or "Stream"),
                "url": url,
                "id": item.get("id"),
            })
        if not playable:
            QMessageBox.information(self, "Play", "No item has a playable link.")
            return
        self.touch_recent(playable[0].get("id"))
        self.refresh_home()
        self.player = PlayerWindow(playable, self)
        self.player.show()
        self.player.raise_()

    # --- data ---

    def all_items(self):
        """Every item, primary lane first, with duplicate titles merged."""
        return core.collect_items(self.catalogs)

    def refresh_catalogs(self):
        if self._worker and self._worker.isRunning():
            return
        self._worker = CatalogWorker()
        self._worker.finished_ok.connect(self._catalogs_ready)
        self._worker.start()

    def _catalogs_ready(self, catalogs, errors):
        self.catalogs = catalogs
        self.errors = errors
        self._worker = None
        self.browse_page.apply_filter()
        self.refresh_all()

    def refresh_all(self):
        self.refresh_home()
        self.refresh_library()
        self.settings_page.refresh()

    def refresh_home(self):
        self.home_page.refresh()

    def refresh_library(self):
        self.library_page.refresh()


def log_crash(exc_type, exc_value, exc_tb):
    """Write uncaught errors to a log file, then show the default traceback."""
    try:
        path = core.DATA_DIR / "crash.log"
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"{exc_type.__name__}: {exc_value}\n")
            import traceback
            traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("CineVault")
    app.setApplicationDisplayName("CineVault")
    icon = app_icon()
    app.setWindowIcon(icon)
    sys.excepthook = log_crash
    win = MainWindow()
    win.setWindowIcon(icon)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run()
