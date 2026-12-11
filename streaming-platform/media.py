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

# Video quality the user can pick. 320 is the lowest.
QUALITY_CHOICES = (320, 360, 480, 540, 720, 1080, 1440, 2160)
DEFAULT_QUALITY = 720
MIN_QUALITY = QUALITY_CHOICES[0]
MAX_QUALITY = QUALITY_CHOICES[-1]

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


def best_media_url(source, quality=DEFAULT_QUALITY):
    """Return the link a player should open at the quality the user wants."""
    if not source:
        return ""
    if source.get("kind") != "hls":
        return source["url"]
    try:
        choice = hls_choice(source["url"], quality)
    except Exception:
        return source["url"]
    variant = choice.get("variant")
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


def normalise_quality(value, default=DEFAULT_QUALITY):
    """Return a quality the app can use. Snap a value to the nearest step."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if number <= MIN_QUALITY:
        return MIN_QUALITY
    if number >= MAX_QUALITY:
        return MAX_QUALITY
    return min(QUALITY_CHOICES, key=lambda q: (abs(q - number), q))


def quality_label(quality):
    return "%dp" % normalise_quality(quality)


def choose_variant(playlist, quality=None):
    """Pick the variant for a wanted quality. Return (variant, note).

    The exact height wins. If it is not there, the app takes the closest
    height below it. If nothing is below, it takes the closest height above.
    The note tells the user what happened, so a download still starts.
    """
    variants = [v for v in playlist.get("variants") or [] if v.get("url")]
    if not variants:
        return None, ""
    if quality is None:
        return pick_variant(playlist), ""
    wanted = normalise_quality(quality)
    exact = [v for v in variants if (v.get("height") or 0) == wanted]
    if exact:
        return exact[0], ""
    below = [v for v in variants if 0 < (v.get("height") or 0) < wanted]
    if below:
        pick = max(below, key=lambda v: (v.get("height") or 0, v.get("bandwidth") or 0))
        return pick, "%dp is not here. You get %dp, the next quality below." % (
            wanted, pick.get("height") or 0)
    above = [v for v in variants if (v.get("height") or 0) > wanted]
    if above:
        pick = min(above, key=lambda v: (v.get("height") or 0, -(v.get("bandwidth") or 0)))
        return pick, "%dp is not here. You get %dp, the lowest quality above." % (
            wanted, pick.get("height") or 0)
    pick = max(variants, key=lambda v: v.get("bandwidth") or 0)
    return pick, "This stream does not name its quality. You get its best link."


def hls_choice(url, quality=None, timeout=15):
    """Follow a master playlist to the media playlist for one quality.

    Return {"url", "playlist", "variant", "note"}.
    """
    text, final = fetch_text(url, timeout=timeout)
    playlist = parse_hls(text, final)
    chosen, note = None, ""
    for _ in range(3):
        if playlist["segments"] or not playlist["variants"]:
            break
        chosen, note = choose_variant(playlist, quality)
        if not chosen:
            break
        text, final = fetch_text(chosen["url"], timeout=timeout)
        playlist = parse_hls(text, final)
    return {"url": final, "playlist": playlist, "variant": chosen, "note": note}


def hls_playlist(url, timeout=15, quality=None):
    """Load a playlist and follow a master playlist to the media playlist.

    Return (media_playlist_url, playlist).
    """
    choice = hls_choice(url, quality, timeout=timeout)
    return choice["url"], choice["playlist"]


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

def _size_info(size=0, exact=False, note="", height=0, quality_note="", media_url=""):
    return {
        "size": int(size or 0),
        "exact": bool(exact),
        "note": note,
        "height": int(height or 0),
        "qualityNote": quality_note,
        "media_url": media_url,
    }


def probe_size(source, timeout=20, quality=None):
    """Return the size of one media source at the wanted quality.

    Return {"size", "exact", "note", "height", "qualityNote", "media_url"}.
    """
    kind = source.get("kind") or "file"
    url = source.get("media_url") or source.get("url") or ""
    if kind == "file":
        size = file_size(url, timeout=timeout)
        return _size_info(
            size, bool(size),
            "" if size else "The server did not give a size",
            media_url=url,
        )
    if kind == "dash":
        try:
            text, _final = fetch_text(url, timeout=timeout)
        except Exception:
            return _size_info(note="Could not read this stream", media_url=url)
        duration = _iso_duration(text)
        bandwidth = _dash_bandwidth(text)
        if duration and bandwidth:
            return _size_info(
                int(duration * bandwidth / 8), False,
                "This is an estimate for this stream", media_url=url,
            )
        return _size_info(note="This stream did not give a size", media_url=url)
    try:
        choice = hls_choice(url, quality, timeout=timeout)
    except Exception:
        return _size_info(note="Could not read this stream", media_url=url)
    playlist = choice["playlist"]
    height = (choice.get("variant") or {}).get("height") or 0
    quality_note = choice.get("note") or ""
    media_url = choice["url"]
    segments = playlist["segments"][:MAX_SEGMENTS]
    if playlist["encrypted"]:
        return _size_info(note="This stream is encrypted", height=height,
                          quality_note=quality_note, media_url=media_url)
    if not segments:
        return _size_info(note="This stream has no parts", height=height,
                          quality_note=quality_note, media_url=media_url)
    sizes = _segment_sizes([s["url"] for s in segments], timeout=timeout)
    known = [s for s in sizes if s]
    total = sum(known)
    if len(known) == len(sizes) and total:
        return _size_info(total, True, height=height,
                          quality_note=quality_note, media_url=media_url)
    duration = sum(s["duration"] for s in segments)
    if duration and known:
        average = total / len(known)
        return _size_info(
            int(average * len(segments)), False,
            "Some parts did not give a size, so this is an estimate",
            height=height, quality_note=quality_note, media_url=media_url,
        )
    if total:
        return _size_info(total, False, "Some parts did not give a size",
                          height=height, quality_note=quality_note, media_url=media_url)
    return _size_info(note="This stream did not give a size", height=height,
                      quality_note=quality_note, media_url=media_url)


def probe_url(url, timeout=20, quality=None):
    """Find the media behind a link and return its size info and source."""
    source = resolve_media(url, timeout=timeout) or {"url": url, "kind": "file", "page": url}
    info = probe_size(source, timeout=timeout, quality=quality)
    info["source"] = source
    return info


# ---------------------------------------------------------------------------
# HLS download
# ---------------------------------------------------------------------------

def download_hls(source, dest, on_progress=None, cancelled=None, timeout=30, quality=None):
    """Download every HLS segment of one quality into a file. Return the path."""
    dest = Path(dest)
    if dest.suffix.lower() not in (".mp4", ".ts"):
        dest = dest.with_suffix(".mp4")
    choice = hls_choice(
        source.get("media_url") or source["url"], quality, timeout=timeout
    )
    playlist_url, playlist = choice["url"], choice["playlist"]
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
