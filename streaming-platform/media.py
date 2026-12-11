#!/usr/bin/env python3
"""Find the real media file behind a link, read its exact size, and download it.

A page's Content-Length is the size of the page, not of the video. So this
module first finds the media link (a direct file, an HLS playlist or a DASH
manifest). For HLS it adds up the byte sizes of every segment. That sum is the
exact size the download will have, in the same way CloudStream reports it.
"""

import concurrent.futures
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
PAGE_LIMIT = 600_000
MAX_SEGMENTS = 5000

HLS_EXTS = (".m3u8",)
DASH_EXTS = (".mpd",)
FILE_EXTS = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".ts", ".flv", ".m4v")
BINARY_EXTS = (
    ".jar", ".zip", ".apk", ".dex", ".json", ".png", ".jpg", ".jpeg", ".gif",
    ".svg", ".webp", ".css", ".js", ".woff", ".woff2", ".ttf", ".ico",
)

MEDIA_RE = re.compile(
    r"""(?P<url>(?:https?:)?//[^\s"'\\<>]+?\.(?:m3u8|mpd|mp4|mkv|webm|mov|m4v|ts)"""
    r"""(?:\?[^\s"'\\<>]*)?|/[^\s"'<>]+?\.(?:m3u8|mpd|mp4|mkv|webm|mov|m4v|ts)"""
    r"""(?:\?[^\s"'<>]*)?)""",
    re.IGNORECASE,
)
IFRAME_RE = re.compile(
    r"""<(?:iframe|embed)[^>]+src\s*=\s*["']([^"']+)["']""", re.IGNORECASE
)
ATTR_RE = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')


class Cancelled(Exception):
    """The user stopped the download."""


# ---------------------------------------------------------------------------
# Small HTTP helpers
# ---------------------------------------------------------------------------

def _open(req, timeout):
    """Open a URL with the app DNS resolver when app.py is loaded."""
    try:
        import app as core
        return core.open_url(req, timeout=timeout)
    except Exception:
        return urllib.request.urlopen(req, timeout=timeout)


def is_media_url(url):
    path = urllib.parse.urlparse(str(url or "")).path.lower()
    return path.endswith(HLS_EXTS + DASH_EXTS + FILE_EXTS)


def is_binary_url(url):
    path = urllib.parse.urlparse(str(url or "")).path.lower()
    return path.endswith(BINARY_EXTS)


def kind_for(url):
    path = urllib.parse.urlparse(str(url or "")).path.lower()
    if path.endswith(HLS_EXTS):
        return "hls"
    if path.endswith(DASH_EXTS):
        return "dash"
    return "file"


def link_alive(url, timeout=10):
    """Return True when the link answers with a normal status code."""
    base_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        req = urllib.request.Request(
            url, headers=dict(base_headers, **extra), method=method
        )
        try:
            with _open(req, timeout) as resp:
                if 200 <= int(resp.status) < 400:
                    return True
        except Exception:
            continue
    return False


def fetch_text(url, timeout=15, limit=PAGE_LIMIT, referer=None):
    """Fetch a small text page. Return (text, final_url)."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,*/*",
        "Accept-Encoding": "identity",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with _open(req, timeout) as resp:
        raw = resp.read(limit)
        final = resp.geturl() or url
    return raw.decode("utf-8", "replace"), final


def file_size(url, timeout=15):
    """Exact size of one file, or 0 when the server does not say."""
    base_headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        req = urllib.request.Request(
            url, headers=dict(base_headers, **extra), method=method
        )
        try:
            with _open(req, timeout) as resp:
                content_range = resp.headers.get("Content-Range") or ""
                if "/" in content_range:
                    total = content_range.rsplit("/", 1)[1].strip()
                    if total.isdigit():
                        return int(total)
                length = int(resp.headers.get("Content-Length") or 0)
                if length:
                    return length
        except Exception:
            continue
    return 0


# ---------------------------------------------------------------------------
# Find the media link
# ---------------------------------------------------------------------------

def extract_media_links(text, base_url):
    """Return media links in a page, best first. Relative links are resolved."""
    found = []
    for match in MEDIA_RE.finditer(text):
        raw = match.group("url").replace("\\/", "/").rstrip("\\/.,;")
        url = urllib.parse.urljoin(base_url, raw)
        if url.startswith(("http://", "https://")) and url not in found:
            found.append(url)
    order = {".m3u8": 0, ".mp4": 1, ".mkv": 2, ".webm": 3, ".m4v": 4, ".mov": 5}
    found.sort(key=lambda u: order.get(urllib.parse.urlparse(u).path.lower()[-5:], 2))
    # Prefer playlists, then files, and keep the page order inside each group.
    playlists = [u for u in found if urllib.parse.urlparse(u).path.lower().endswith(HLS_EXTS)]
    others = [u for u in found if u not in playlists]
    return playlists + others


def extract_frame_links(text, base_url):
    """Return iframe and embed links in a page."""
    out = []
    for raw in IFRAME_RE.findall(text):
        url = urllib.parse.urljoin(base_url, raw.replace("\\/", "/"))
        if url.startswith(("http://", "https://")) and url not in out:
            out.append(url)
    return out


def resolve_media(url, timeout=15, depth=2):
    """Find the media behind a link.

    Return {"url", "kind", "page"}, where kind is "file", "hls" or "dash".
    Return None when the link holds no video.
    """
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        return None
    if is_media_url(url):
        return {"url": url, "kind": kind_for(url), "page": url}
    if is_binary_url(url):
        return None
    try:
        text, final = fetch_text(url, timeout=timeout)
    except Exception:
        return None
    head = text.lstrip()[:4000]
    if head.startswith("#EXTM3U"):
        return {"url": final, "kind": "hls", "page": url}
    if "<MPD" in head or "urn:mpeg:dash" in head:
        return {"url": final, "kind": "dash", "page": url}
    links = extract_media_links(text, final)
    if links:
        return {"url": links[0], "kind": kind_for(links[0]), "page": url}
    if depth > 0:
        for frame in extract_frame_links(text, final)[:3]:
            if is_binary_url(frame):
                continue
            if is_media_url(frame):
                return {"url": frame, "kind": kind_for(frame), "page": url}
            inner = resolve_media(frame, timeout=timeout, depth=depth - 1)
            if inner:
                inner["page"] = url
                return inner
    return None


def best_media_url(source):
    """Return the link a player should open. For HLS pick the best variant."""
    if not source:
        return ""
    if source.get("kind") != "hls":
        return source["url"]
    try:
        text, final = fetch_text(source["url"], timeout=15)
        variant = pick_variant(parse_hls(text, final))
    except Exception:
        return source["url"]
    return variant["url"] if variant else source["url"]


# ---------------------------------------------------------------------------
# HLS playlists
# ---------------------------------------------------------------------------

def _attrs(line):
    out = {}
    for key, value in ATTR_RE.findall(line):
        out[key] = value.strip('"')
    return out


def parse_hls(text, base_url):
    """Parse one HLS playlist."""
    result = {"variants": [], "segments": [], "encrypted": False}
    pending_variant = None
    pending_duration = 0.0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-STREAM-INF:"):
            pending_variant = _attrs(line)
        elif line.startswith("#EXT-X-KEY:"):
            if _attrs(line).get("METHOD", "NONE").upper() != "NONE":
                result["encrypted"] = True
        elif line.startswith("#EXTINF:"):
            value = line.split(":", 1)[1].split(",")[0].strip()
            try:
                pending_duration = float(value)
            except ValueError:
                pending_duration = 0.0
        elif line.startswith("#"):
            continue
        else:
            url = urllib.parse.urljoin(base_url, line)
            if pending_variant is not None:
                height = 0
                resolution = pending_variant.get("RESOLUTION", "")
                if "x" in resolution:
                    try:
                        height = int(resolution.rsplit("x", 1)[1])
                    except ValueError:
                        height = 0
                try:
                    bandwidth = int(pending_variant.get("BANDWIDTH") or 0)
                except ValueError:
                    bandwidth = 0
                result["variants"].append({
                    "url": url,
                    "height": height,
                    "bandwidth": bandwidth,
                    "resolution": resolution,
                })
                pending_variant = None
            else:
                result["segments"].append({"url": url, "duration": pending_duration})
                pending_duration = 0.0
    return result


def pick_variant(playlist):
    """Return the best quality variant, or None."""
    variants = [v for v in playlist.get("variants") or [] if v.get("url")]
    if not variants:
        return None
    return max(variants, key=lambda v: (v.get("height") or 0, v.get("bandwidth") or 0))


def hls_playlist(url, timeout=15):
    """Load a playlist and follow a master playlist to the media playlist.

    Return (media_playlist_url, playlist).
    """
    text, final = fetch_text(url, timeout=timeout)
    playlist = parse_hls(text, final)
    for _ in range(3):
        if playlist["segments"] or not playlist["variants"]:
            break
        variant = pick_variant(playlist)
        text, final = fetch_text(variant["url"], timeout=timeout)
        playlist = parse_hls(text, final)
    return final, playlist


def _segment_sizes(urls, timeout=12, workers=8):
    if not urls:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda u: file_size(u, timeout=min(timeout, 10)), urls))


def _iso_duration(text):
    match = re.search(r'mediaPresentationDuration="([^"]+)"', text)
    if not match:
        return 0.0
    value = match.group(1)
    hours = re.search(r"(\d+(?:\.\d+)?)H", value)
    minutes = re.search(r"(\d+(?:\.\d+)?)M", value)
    seconds = re.search(r"(\d+(?:\.\d+)?)S", value)
    total = 0.0
    if hours:
        total += float(hours.group(1)) * 3600
    if minutes:
        total += float(minutes.group(1)) * 60
    if seconds:
        total += float(seconds.group(1))
    return total


def _dash_bandwidth(text):
    values = [int(b) for b in re.findall(r'bandwidth="(\d+)"', text)]
    return max(values) if values else 0


# ---------------------------------------------------------------------------
# Exact size
# ---------------------------------------------------------------------------

def probe_size(source, timeout=20):
    """Return {"size", "exact", "note"} for a media source."""
    kind = source.get("kind") or "file"
    url = source.get("url") or ""
    if kind == "file":
        size = file_size(url, timeout=timeout)
        return {"size": size, "exact": bool(size), "note": "" if size else "The server did not give a size"}
    if kind == "dash":
        try:
            text, _final = fetch_text(url, timeout=timeout)
        except Exception:
            return {"size": 0, "exact": False, "note": "Could not read this stream"}
        duration = _iso_duration(text)
        bandwidth = _dash_bandwidth(text)
        if duration and bandwidth:
            return {
                "size": int(duration * bandwidth / 8),
                "exact": False,
                "note": "This is an estimate for this stream",
            }
        return {"size": 0, "exact": False, "note": "This stream did not give a size"}
    try:
        _url, playlist = hls_playlist(url, timeout=timeout)
    except Exception:
        return {"size": 0, "exact": False, "note": "Could not read this stream"}
    segments = playlist["segments"][:MAX_SEGMENTS]
    if playlist["encrypted"]:
        return {"size": 0, "exact": False, "note": "This stream is encrypted"}
    if not segments:
        return {"size": 0, "exact": False, "note": "This stream has no parts"}
    sizes = _segment_sizes([s["url"] for s in segments], timeout=timeout)
    known = [s for s in sizes if s]
    total = sum(known)
    if len(known) == len(sizes) and total:
        return {"size": total, "exact": True, "note": ""}
    duration = sum(s["duration"] for s in segments)
    if duration and known:
        average = total / len(known)
        return {
            "size": int(average * len(segments)),
            "exact": False,
            "note": "Some parts did not give a size, so this is an estimate",
        }
    if total:
        return {"size": total, "exact": False, "note": "Some parts did not give a size"}
    return {"size": 0, "exact": False, "note": "This stream did not give a size"}


def probe_url(url, timeout=20):
    """Find the media behind a link and return its size info and source."""
    source = resolve_media(url, timeout=timeout) or {"url": url, "kind": "file", "page": url}
    info = probe_size(source, timeout=timeout)
    info["source"] = source
    return info


# ---------------------------------------------------------------------------
# HLS download
# ---------------------------------------------------------------------------

def download_hls(source, dest, on_progress=None, cancelled=None, timeout=30):
    """Download every HLS segment into one file. Return the final path."""
    dest = Path(dest)
    if dest.suffix.lower() not in (".mp4", ".ts"):
        dest = dest.with_suffix(".mp4")
    playlist_url, playlist = hls_playlist(source["url"], timeout=timeout)
    if playlist["encrypted"]:
        raise ValueError("This stream is encrypted, so it can stream but not download")
    segments = playlist["segments"]
    if not segments:
        raise ValueError("This stream has no parts")

    part = dest.with_name(dest.name + ".part")
    written = 0
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
        "Referer": source.get("page") or playlist_url,
    }
    try:
        with open(part, "wb") as handle:
            for segment in segments:
                if cancelled and cancelled():
                    raise Cancelled()
                req = urllib.request.Request(segment["url"], headers=headers)
                with _open(req, timeout) as resp:
                    while True:
                        if cancelled and cancelled():
                            raise Cancelled()
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        handle.write(chunk)
                        written += len(chunk)
                        if on_progress:
                            on_progress(written)
    except Exception:
        try:
            part.unlink()
        except OSError:
            pass
        raise

    final = dest
    if dest.suffix.lower() == ".mp4" and shutil.which("ffmpeg"):
        fixed = dest.with_name(dest.stem + ".fixed.mp4")
        result = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(part),
             "-c", "copy", "-bsf:a", "aac_adtstoasc", str(fixed)],
            capture_output=True,
        )
        if result.returncode == 0 and fixed.exists() and fixed.stat().st_size:
            fixed.replace(dest)
            part.unlink()
        else:
            try:
                fixed.unlink()
            except OSError:
                pass
            final = dest.with_suffix(".ts")
            part.replace(final)
    else:
        final = dest.with_suffix(".ts")
        part.replace(final)
    if on_progress:
        on_progress(written)
    return final
