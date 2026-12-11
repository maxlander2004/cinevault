#!/usr/bin/env python3
"""Desktop streaming platform reader.

Reads Synthetiq-Modules and CloudStream extension repositories, plus any custom
repositories the user adds. Runs a local web UI and tries to open it in a PyQt6
desktop window, falling back to the default browser when PyQt6 is missing.
"""

import concurrent.futures
import hashlib
import http.client
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import media

HOST = "127.0.0.1"
PORT = 8765

def _default_data_dir():
    """Return the proper per-user application data folder."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "StreamingPlatformReader"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "StreamingPlatformReader"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "StreamingPlatformReader"


def _default_download_dir():
    """Return the user's Downloads folder, in a named subfolder."""
    return Path.home() / "Downloads" / "StreamingPlatformReader"


DATA_DIR = _default_data_dir()
CACHE_DIR = DATA_DIR / "cache"
DOWNLOADS_DIR = _default_download_dir()
SETTINGS_FILE = DATA_DIR / "settings.json"
INSTALLED_FILE = DATA_DIR / "installed.json"
FAVORITES_FILE = DATA_DIR / "favorites.json"
RECENTS_FILE = DATA_DIR / "recents.json"

for d in (DATA_DIR, CACHE_DIR, DOWNLOADS_DIR):
    d.mkdir(parents=True, exist_ok=True)

DEFAULT_DNS_MODE = "system"

DEFAULT_REPOS = [
    {"url": "https://raw.githubusercontent.com/kas021/Synthetiq-Modules/main/repository.json", "kind": "auto"},
    {"url": "https://raw.githubusercontent.com/recloudstream/extensions/master/repo.json", "kind": "auto"},
]

# Two lanes of sources. The user picks which one is primary; the other is the
# fallback. The synthetic server is primary by default.
LANES = {
    "server": "Synthetic server",
    "repo": "CloudStream repositories",
}
DEFAULT_SOURCE_PRIORITY = "server"

# Video quality the user picks. Playback and downloads both use it.
DEFAULT_QUALITY = media.DEFAULT_QUALITY
QUALITY_CHOICES = list(media.QUALITY_CHOICES)

SOURCE_LANE = {
    "synthetiq": "server",
    "generic": "server",
    "cloudstream": "repo",
}

CACHE_TTL = 300
DOWNLOADS = {}
DOWNLOADS_LOCK = threading.Lock()


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_settings():
    s = _read_json(SETTINGS_FILE, {"repos": list(DEFAULT_REPOS)})
    if "repos" not in s or not s["repos"]:
        s["repos"] = list(DEFAULT_REPOS)
    s.setdefault("dns_mode", DEFAULT_DNS_MODE)
    s.setdefault("dns_custom", "")
    s.setdefault("source_priority", DEFAULT_SOURCE_PRIORITY)
    s["quality"] = media.normalise_quality(s.get("quality"), DEFAULT_QUALITY)
    return s


def download_dir():
    """Return the active download folder, creating it if needed."""
    s = load_settings()
    d = s.get("download_dir")
    p = Path(d) if d else DOWNLOADS_DIR
    p.mkdir(parents=True, exist_ok=True)
    return p


def set_download_dir(path):
    s = load_settings()
    s["download_dir"] = str(path)
    save_settings(s)


def save_settings(s):
    _write_json(SETTINGS_FILE, s)


def load_installed():
    return _read_json(INSTALLED_FILE, {"items": []})


def save_installed(d):
    _write_json(INSTALLED_FILE, d)


def load_favorites():
    return _read_json(FAVORITES_FILE, {"ids": []})


def save_favorites(d):
    _write_json(FAVORITES_FILE, d)


def load_recents():
    return _read_json(RECENTS_FILE, {"ids": []})


def save_recents(d):
    _write_json(RECENTS_FILE, d)


def installed_updates(catalogs):
    """Items whose installed version differs from the catalog version."""
    latest = {}
    for cat in catalogs:
        for it in cat.get("items") or []:
            if it.get("id"):
                latest[it["id"]] = it
    out = []
    for old in load_installed().get("items", []):
        cur = latest.get(old.get("id"))
        if not cur:
            continue
        old_v = str(old.get("version") or "")
        new_v = str(cur.get("version") or "")
        if old_v != new_v:
            out.append({
                "id": old.get("id"),
                "name": cur.get("name") or old.get("name"),
                "installed": old_v,
                "latest": new_v,
                "url": cur.get("url") or cur.get("jarUrl"),
                "sha256": cur.get("sha256"),
            })
    return out


def item_lane(item):
    """Return "server" or "repo" for an item."""
    return SOURCE_LANE.get(str(item.get("sourceType") or ""), "server")


def source_priority():
    """Return the lane that comes first: "server" or "repo"."""
    value = str(load_settings().get("source_priority") or DEFAULT_SOURCE_PRIORITY)
    return value if value in LANES else DEFAULT_SOURCE_PRIORITY


def set_source_priority(lane):
    """Make one lane primary and the other secondary. Return the new order."""
    if lane not in LANES:
        return ordered_lanes()
    s = load_settings()
    s["source_priority"] = lane
    save_settings(s)
    return ordered_lanes()


def video_quality():
    """Return the quality the user picked for playback and downloads."""
    return media.normalise_quality(load_settings().get("quality"), DEFAULT_QUALITY)


def set_video_quality(value):
    """Save one quality from 320 up. Return the value the app will use."""
    quality = media.normalise_quality(value, DEFAULT_QUALITY)
    s = load_settings()
    s["quality"] = quality
    save_settings(s)
    return quality


def ordered_lanes():
    """Return the lane names, primary first."""
    primary = source_priority()
    return [primary] + [name for name in LANES if name != primary]


def _title_key(item):
    name = str(item.get("name") or "").strip().lower()
    return "".join(ch for ch in name if ch.isalnum())


def merge_items(items):
    """Order items by lane, and merge the same title into one entry.

    The primary lane wins. The other copy is kept in "alternates" so the app
    can fall back to it when the primary link fails.
    """
    lanes = ordered_lanes()

    def rank(item):
        lane = item_lane(item)
        return lanes.index(lane) if lane in lanes else len(lanes)

    merged = []
    seen = {}
    for item in sorted(items, key=rank):
        key = _title_key(item)
        if key and key in seen:
            seen[key].setdefault("alternates", []).append(item)
            continue
        copy = dict(item)
        copy.setdefault("alternates", [])
        merged.append(copy)
        if key:
            seen[key] = copy
    return merged


def collect_items(catalogs):
    """All catalog items, in lane order, with duplicate titles merged."""
    items = []
    for catalog in catalogs or []:
        items.extend(catalog.get("items") or [])
    return merge_items(items)


def export_setup():
    """Return all user data as one JSON-ready dict."""
    return {
        "version": 1,
        "settings": load_settings(),
        "installed": load_installed(),
        "favorites": load_favorites(),
        "recents": load_recents(),
    }


def import_setup(data):
    """Merge an exported setup into the current data. Return (ok, message)."""
    if not isinstance(data, dict):
        return False, "This is not a setup file"
    settings = load_settings()
    added_repos = 0
    for repo in (data.get("settings") or {}).get("repos") or []:
        url = repo.get("url")
        if not url:
            continue
        if not any(r.get("url") == url for r in settings["repos"]):
            settings["repos"].append({"url": url, "kind": repo.get("kind", "auto")})
            added_repos += 1
    # Keep the download folder of this machine.
    save_settings(settings)

    installed = load_installed()
    known = {x.get("id") for x in installed.get("items", [])}
    added_installed = 0
    for item in (data.get("installed") or {}).get("items") or []:
        if item.get("id") and item["id"] not in known:
            installed["items"].append(item)
            known.add(item["id"])
            added_installed += 1
    save_installed(installed)

    favorites = load_favorites()
    for iid in (data.get("favorites") or {}).get("ids") or []:
        if iid not in favorites["ids"]:
            favorites["ids"].append(iid)
    save_favorites(favorites)

    recents = load_recents()
    for iid in reversed((data.get("recents") or {}).get("ids") or []):
        if iid not in recents["ids"]:
            recents["ids"].insert(0, iid)
    recents["ids"] = recents["ids"][:20]
    save_recents(recents)

    message = f"Added {added_repos} repositories and {added_installed} installed items."
    return True, message


def cache_key(url):
    return hashlib.sha256(url.encode()).hexdigest()


def cache_get(url):
    p = CACHE_DIR / (cache_key(url) + ".json")
    if not p.exists():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        if time.time() - obj.get("ts", 0) < CACHE_TTL:
            return obj.get("data")
    except Exception:
        return None
    return None


def cache_set(url, data):
    p = CACHE_DIR / (cache_key(url) + ".json")
    try:
        p.write_text(json.dumps({"ts": time.time(), "data": data}), encoding="utf-8")
    except Exception:
        pass


def fetch_json(url, use_cache=True):
    if use_cache:
        c = cache_get(url)
        if c is not None:
            return c
    req = urllib.request.Request(url, headers={"User-Agent": "streaming-platform-reader/1.0"})
    with open_url(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    cache_set(url, data)
    return data


STREAM_KEYS = (
    "streamUrl", "stream", "videoUrl", "downloadUrl", "mediaUrl", "file",
)


def _stream_link(entry):
    """Return a direct media link in a catalog entry, or ""."""
    for key in STREAM_KEYS:
        value = entry.get(key)
        if isinstance(value, str) and media.is_media_url(value):
            return value
    return ""


def item_link(item):
    """Return the main link of an item: its stream first, then its file."""
    stream = item.get("streamUrl")
    if stream:
        return stream
    return item.get("url") or item.get("jarUrl") or ""


def item_links(item):
    """Return the primary link, then the links of the other lane."""
    out = []
    for entry in [item] + list(item.get("alternates") or []):
        link = item_link(entry)
        if link and link not in out:
            out.append(link)
    return out


def resolve_item_stream(item, timeout=15):
    """Find a working stream for an item, primary link first.

    Return {"link", "source"} or None.
    """
    for link in item_links(item):
        source = media.resolve_media(link, timeout=timeout)
        if source:
            return {"link": link, "source": source}
    return None


def verify_synthetiq_signature(pub_jwk, signature_b64, payload):
    """Best-effort ECDSA P-256 verification. Returns True only on success."""
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.backends import default_backend
        import base64 as b64

        def b64u(s):
            return b64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

        x = int.from_bytes(b64u(pub_jwk["x"]), "big")
        y = int.from_bytes(b64u(pub_jwk["y"]), "big")
        pub = ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key(default_backend())
        sig = b64.b64decode(signature_b64)
        pub.verify(sig, payload, ec.ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False


def normalize_synthetiq(data, url):
    pub = data.get("publicKeyJwk")
    bundle = data.get("bundle") or {}
    items = []
    for m in data.get("modules", []) or []:
        sig = m.get("signature")
        verified = False
        if pub and sig:
            # Best-effort: verify over the sha256 string.
            try:
                verified = verify_synthetiq_signature(pub, sig, (m.get("sha256") or "").encode())
            except Exception:
                verified = False
        items.append({
            "id": "synthetiq:" + (m.get("moduleId") or m.get("name") or ""),
            "sourceType": "synthetiq",
            "sourceUrl": url,
            "name": m.get("name"),
            "description": (m.get("presentation") or {}).get("purpose"),
            "version": m.get("version"),
            "category": (m.get("presentation") or {}).get("category"),
            "language": (m.get("presentation") or {}).get("language"),
            "languages": (m.get("presentation") or {}).get("languages"),
            "recommended": (m.get("presentation") or {}).get("recommended"),
            "contentType": m.get("contentType"),
            "minAppVersion": m.get("minAppVersion"),
            "url": m.get("packageUrl"),
            "sha256": m.get("sha256"),
            "signature": sig,
            "signatureVerified": verified,
            "streamUrl": _stream_link(m),
            "changelog": m.get("changelog", []),
            "iconUrl": (m.get("presentation") or {}).get("iconUrl"),
        })
    return {
        "sourceType": "synthetiq",
        "sourceUrl": url,
        "name": data.get("name") or "Synthetiq Modules",
        "bundleVersion": bundle.get("version"),
        "items": items,
    }


def normalize_cloudstream(data, url):
    # data is repo.json; fetch pluginLists.
    plugins = []
    for pl in data.get("pluginLists", []) or []:
        try:
            lst = fetch_json(pl)
            if isinstance(lst, list):
                plugins.extend(lst)
        except Exception:
            pass
    items = []
    for p in plugins:
        items.append({
            "id": "cloudstream:" + (p.get("internalName") or p.get("name") or ""),
            "sourceType": "cloudstream",
            "sourceUrl": url,
            "name": p.get("name"),
            "description": p.get("description"),
            "version": p.get("version"),
            "authors": p.get("authors", []),
            "tvTypes": p.get("tvTypes", []),
            "status": p.get("status"),
            "apiVersion": p.get("apiVersion"),
            "iconUrl": p.get("iconUrl"),
            "url": p.get("url"),
            "jarUrl": p.get("jarUrl"),
            "fileSize": p.get("fileSize"),
            "sha256": (p.get("fileHash") or "").replace("sha256-", ""),
            "signature": None,
            "signatureVerified": None,
            "streamUrl": _stream_link(p),
        })
    return {
        "sourceType": "cloudstream",
        "sourceUrl": url,
        "name": data.get("name") or "CloudStream Extensions",
        "items": items,
    }


def load_repo(url):
    data = fetch_json(url)
    if isinstance(data, dict) and "modules" in data:
        return normalize_synthetiq(data, url)
    if isinstance(data, dict) and "pluginLists" in data:
        return normalize_cloudstream(data, url)
    if isinstance(data, list):
        # generic list
        items = []
        for e in data:
            items.append({
                "id": "generic:" + str(e.get("name") or e.get("id") or uuid.uuid4()),
                "sourceType": "generic",
                "sourceUrl": url,
                "name": e.get("name"),
                "description": e.get("description"),
                "version": e.get("version"),
                "url": e.get("url") or e.get("packageUrl"),
                "sha256": e.get("sha256"),
                "streamUrl": _stream_link(e),
            })
        return {"sourceType": "generic", "sourceUrl": url, "name": url, "items": items}
    raise ValueError("Unrecognized repository format")


def is_valid_repo_url(url):
    """Validate a repository URL. Return (ok, reason)."""
    if not isinstance(url, str) or not url.strip():
        return False, "URL is required"
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        return False, "URL must start with http:// or https://"
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False, "Invalid URL"
    if not parsed.netloc:
        return False, "Invalid URL host"
    if len(url) > 2000:
        return False, "URL is too long"
    return True, ""


# ---------- DNS ----------

# Public DNS servers a user can pick in Settings. The app sends its own DNS
# queries to the chosen server and connects to the address it returns.
DNS_SERVERS = {
    "cloudflare": "1.1.1.1",
    "google": "8.8.8.8",
    "quad9": "9.9.9.9",
}
DNS_LABELS = {
    "system": "System DNS",
    "cloudflare": "Cloudflare (1.1.1.1)",
    "google": "Google (8.8.8.8)",
    "quad9": "Quad9 (9.9.9.9)",
    "custom": "Custom",
}
DNS_PORT = 53
DNS_TTL = 300
_DNS_CACHE = {}
_DNS_LOCK = threading.Lock()
_DNS_LAST = {"host": "", "server": ""}
_DNS_LAST_LOCK = threading.Lock()


def dns_server():
    """Return the IPv4 address of the chosen DNS server, or None for system DNS."""
    s = load_settings()
    mode = str(s.get("dns_mode") or DEFAULT_DNS_MODE).strip().lower()
    if mode in DNS_SERVERS:
        return DNS_SERVERS[mode]
    if mode == "custom":
        address = str(s.get("dns_custom") or "").strip()
        return address if is_valid_dns_server(address)[0] else None
    return None


def dns_mode():
    s = load_settings()
    return str(s.get("dns_mode") or DEFAULT_DNS_MODE).strip().lower()


def is_valid_dns_server(text):
    """Check a custom DNS server address. Return (ok, reason)."""
    text = str(text or "").strip()
    if not text:
        return False, "DNS server address is required"
    try:
        socket.inet_aton(text)
    except OSError:
        return False, "DNS server must be an IPv4 address, for example 1.1.1.1"
    if text != socket.inet_ntoa(socket.inet_aton(text)):
        return False, "DNS server must be an IPv4 address, for example 1.1.1.1"
    return True, ""


def clear_dns_cache():
    with _DNS_LOCK:
        _DNS_CACHE.clear()
    with _DNS_LAST_LOCK:
        _DNS_LAST.update(host="", server="")


def last_dns_fallback():
    """Return the name the app had to resolve with system DNS, or None.

    The setting is cleared when the DNS choice changes, so Settings can show
    that the chosen server did not answer.
    """
    with _DNS_LAST_LOCK:
        return dict(_DNS_LAST) if _DNS_LAST["server"] else None


def _dns_query_packet(host, txid):
    try:
        name = host.encode("idna")
    except UnicodeError:
        name = host.encode("ascii", "replace")
    qname = b"".join(bytes([len(label)]) + label for label in name.split(b".") if label)
    qname += b"\x00"
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    return header + qname + struct.pack(">HH", 1, 1)


def _dns_read_name(data, offset):
    """Read a DNS name. Return (name, offset after the name)."""
    labels = []
    end = offset
    jumped = False
    for _ in range(64):
        if offset >= len(data):
            raise ValueError("Truncated DNS name")
        length = data[offset]
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(data):
                raise ValueError("Truncated DNS pointer")
            if not jumped:
                end = offset + 2
            jumped = True
            offset = ((length & 0x3F) << 8) | data[offset + 1]
            continue
        if length == 0:
            if not jumped:
                end = offset + 1
            break
        labels.append(data[offset + 1:offset + 1 + length].decode("ascii", "replace"))
        offset += 1 + length
    return ".".join(labels), end


def _dns_parse_answers(data, txid):
    """Return every IPv4 address in a DNS answer. Raise on a bad reply."""
    if len(data) < 12:
        raise ValueError("Short DNS reply")
    rid, flags, qdcount, ancount, _, _ = struct.unpack(">HHHHHH", data[:12])
    if rid != txid:
        raise ValueError("DNS reply id does not match the query")
    if not flags & 0x8000:
        raise ValueError("DNS reply is not a response")
    if flags & 0x000F:
        raise ValueError("DNS server returned error code %d" % (flags & 0x000F))
    offset = 12
    for _ in range(qdcount):
        _, offset = _dns_read_name(data, offset)
        offset += 4
    addresses = []
    for _ in range(ancount):
        _, offset = _dns_read_name(data, offset)
        if offset + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[offset:offset + 10])
        offset += 10
        rdata = data[offset:offset + rdlen]
        offset += rdlen
        if rtype == 1 and rdlen == 4:
            addresses.append(socket.inet_ntoa(rdata))
    return addresses


def dns_lookup(host, server=None, timeout=3.0):
    """Ask one DNS server for the IPv4 addresses of host."""
    server = server or dns_server()
    if not server:
        return []
    txid = int.from_bytes(os.urandom(2), "big")
    packet = _dns_query_packet(host, txid)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(packet, (server, DNS_PORT))
        data, _addr = sock.recvfrom(4096)
    return _dns_parse_answers(data, txid)


def resolve_host(host, use_cache=True):
    """Resolve host with the chosen DNS server, then fall back to the system."""
    host = str(host or "").strip().strip("[]")
    if not host:
        return []
    try:
        socket.inet_aton(host)
        return [host]
    except OSError:
        pass
    key = host.lower()
    now = time.time()
    if use_cache:
        with _DNS_LOCK:
            hit = _DNS_CACHE.get(key)
            if hit and hit[0] > now:
                return list(hit[1])
    server = dns_server()
    addresses = []
    if server:
        try:
            addresses = dns_lookup(host, server)
        except Exception:
            addresses = []
    fell_back = bool(server) and not addresses
    if fell_back:
        with _DNS_LAST_LOCK:
            _DNS_LAST.update(host=host, server=server)
    if not addresses:
        try:
            addresses = [info[4][0] for info in socket.getaddrinfo(host, None, socket.AF_INET)]
        except Exception:
            addresses = []
    addresses = [a for a in dict.fromkeys(addresses) if a]
    if addresses and use_cache and not fell_back:
        with _DNS_LOCK:
            _DNS_CACHE[key] = (now + DNS_TTL, tuple(addresses))
    return addresses


def check_dns(host="cloudflare.com"):
    """Resolve one name and report how it went."""
    host = (host or "cloudflare.com").strip()
    started = time.time()
    addresses = resolve_host(host, use_cache=False)
    fallback = last_dns_fallback()
    if not fallback or fallback["host"].lower() != host.lower():
        fallback = None
    return {
        "host": host,
        "mode": dns_mode(),
        "server": dns_server() or "system",
        "addresses": addresses,
        "ok": bool(addresses),
        "fallback": bool(fallback),
        "fallback_server": fallback["server"] if fallback else "",
        "error": "" if addresses else "No address returned",
        "ms": int((time.time() - started) * 1000),
    }


def _open_socket(host, port, timeout=None):
    """Connect to host after resolving it with the chosen DNS server."""
    last_error = None
    for address in resolve_host(host):
        try:
            return socket.create_connection((address, port), timeout)
        except OSError as exc:
            last_error = exc
    if last_error:
        raise last_error
    raise OSError("Could not resolve %s" % host)


class _ResolvedHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = _open_socket(self.host, self.port, self.timeout)
        if self._tunnel_host:
            self._tunnel()


class _ResolvedHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        sock = _open_socket(self.host, self.port, self.timeout)
        if self._tunnel_host:
            self.sock = sock
            self._tunnel()
            sock = self.sock
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _ResolvedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_ResolvedHTTPConnection, req)


class _ResolvedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        kwargs = {}
        if getattr(self, "_context", None) is not None:
            kwargs["context"] = self._context
        check = getattr(self, "_check_hostname", None)
        if check is not None:
            kwargs["check_hostname"] = check
        return self.do_open(_ResolvedHTTPSConnection, req, **kwargs)


_OPENER = None
_OPENER_LOCK = threading.Lock()


def url_opener():
    """Return one urllib opener that uses the app DNS resolver."""
    global _OPENER
    with _OPENER_LOCK:
        if _OPENER is None:
            _OPENER = urllib.request.build_opener(_ResolvedHTTPHandler, _ResolvedHTTPSHandler)
        return _OPENER


def open_url(req, timeout=30):
    """Open a URL with the app DNS resolver."""
    return url_opener().open(req, timeout=timeout)


# ---------- Cloudflare WARP (VPN) ----------

WARP_SITE = "https://1.1.1.1/"


def warp_cli():
    """Return the path of the Cloudflare WARP command line tool, or None."""
    return shutil.which("warp-cli")


def _warp_run(args, timeout=25):
    """Run warp-cli. Return (output, error). Some versions require --accept-tos."""
    exe = warp_cli()
    if not exe:
        return None, "Cloudflare WARP is not installed"
    last_error = ""
    for extra in (["--accept-tos"], []):
        cmd = [exe] + extra + list(args)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "warp-cli did not answer in time"
        except Exception as exc:
            return None, str(exc)
        out = ((proc.stdout or "") + (proc.stderr or "")).strip()
        if proc.returncode == 0:
            return out, None
        last_error = out or "warp-cli exited with code %d" % proc.returncode
    return None, last_error


def _warp_state(text):
    low = (text or "").lower()
    if "registration" in low and ("missing" in low or "not registered" in low or "no registration" in low):
        return "unregistered"
    if "disconnected" in low:
        return "disconnected"
    if "connecting" in low or "reconnecting" in low:
        return "connecting"
    if "connected" in low:
        return "connected"
    if "disabled" in low:
        return "disconnected"
    return "unknown"


def warp_status():
    """Return the Cloudflare WARP state for the UI."""
    out, error = _warp_run(["status"], timeout=8)
    if out is None:
        return {
            "installed": bool(warp_cli()),
            "state": "unavailable",
            "error": error,
            "raw": "",
        }
    return {
        "installed": True,
        "state": _warp_state(out),
        "error": "",
        "raw": out,
    }


def warp_connect():
    """Turn Cloudflare WARP on. Register the client first when needed."""
    current = warp_status()
    if not current["installed"]:
        return {"ok": False, "message": "Cloudflare WARP is not installed. Get it from %s" % WARP_SITE}
    if current["state"] == "unregistered":
        _out, error = _warp_run(["registration", "new"], timeout=60)
        if error:
            return {"ok": False, "message": "Registration failed: %s" % error}
    _out, error = _warp_run(["connect"], timeout=45)
    if error:
        return {"ok": False, "message": "Could not connect: %s" % error}
    for _ in range(20):
        time.sleep(0.5)
        status = warp_status()
        if status["state"] in ("connected", "disconnected"):
            break
    if status["state"] != "connected":
        return {"ok": False, "message": "WARP did not connect yet. Check the WARP app.", "status": status}
    return {"ok": True, "message": "Connected to Cloudflare WARP.", "status": status}


def warp_disconnect():
    """Turn Cloudflare WARP off."""
    if not warp_cli():
        return {"ok": False, "message": "Cloudflare WARP is not installed. Get it from %s" % WARP_SITE}
    _out, error = _warp_run(["disconnect"], timeout=45)
    if error:
        return {"ok": False, "message": "Could not disconnect: %s" % error}
    return {"ok": True, "message": "Disconnected from Cloudflare WARP.", "status": warp_status()}


def find_free_port(start=PORT, span=20):
    """Find a free TCP port starting at start."""
    for p in range(start, start + span):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, p))
                return p
            except OSError:
                continue
    raise RuntimeError("No free port found")


def load_all_repos():
    settings = load_settings()
    catalogs = []
    errors = []
    for repo in settings.get("repos", []):
        url = repo.get("url")
        try:
            cat = load_repo(url)
            catalogs.append(cat)
        except Exception as exc:
            errors.append({"url": url, "error": str(exc)})
    return catalogs, errors


# ---------- Link health ----------

HEALTH_FILE = DATA_DIR / "health.json"
HEALTH_TTL = 6 * 3600
HEALTH_LABELS = {
    "green": "Stream and download",
    "yellow": "Stream only",
    "red": "Dead",
    "unknown": "Not checked",
}
_HEALTH = {}
_HEALTH_LOCK = threading.Lock()


def _health_load():
    data = _read_json(HEALTH_FILE, {})
    with _HEALTH_LOCK:
        _HEALTH.clear()
        if isinstance(data, dict):
            _HEALTH.update(data)


def _health_save():
    with _HEALTH_LOCK:
        data = dict(_HEALTH)
    try:
        _write_json(HEALTH_FILE, data)
    except Exception:
        pass


_health_load()


def health_key(item):
    return str(item.get("id") or item_link(item) or item.get("name") or "")


def cached_health(item, ttl=HEALTH_TTL):
    """Return a stored check result that is still fresh, or None."""
    with _HEALTH_LOCK:
        entry = _HEALTH.get(health_key(item))
    if entry and time.time() - float(entry.get("ts") or 0) < ttl:
        # A size from another quality is not the size the user asked for.
        if entry.get("quality") not in (None, video_quality()):
            return None
        return dict(entry)
    return None


def _health_result(item, state, reason, link="", size=0, source=None, height=0, quality_note=""):
    playable = bool(source)
    wanted = video_quality()
    return {
        "id": health_key(item),
        "link": link,
        "state": state,
        "label": HEALTH_LABELS.get(state, state),
        "reason": reason,
        "size": int(size or 0),
        "kind": (source or {}).get("kind", ""),
        "stream_url": media.best_media_url(source, wanted) if source else "",
        "quality": wanted,
        "height": int(height or 0),
        "qualityNote": quality_note or "",
        "playable": playable,
        "downloadable": playable and bool(size),
        "ts": time.time(),
    }


def check_item(item, timeout=12, use_cache=True):
    """Test one item's link. Return its light state and the reasons."""
    if use_cache:
        hit = cached_health(item)
        if hit:
            return hit
    link = item_link(item)
    if not link:
        return _health_result(item, "red", "This item has no link.")
    if not media.link_alive(link, timeout=timeout):
        return _health_result(item, "red", "The link does not answer.", link)
    source = media.resolve_media(link, timeout=timeout)
    if not source:
        return _health_result(
            item, "yellow", "The link works, but it holds no video link.", link
        )
    info = media.probe_size(source, timeout=timeout, quality=video_quality())
    size = info.get("size") or 0
    height = info.get("height") or 0
    quality_note = info.get("qualityNote") or ""
    if size:
        return _health_result(
            item, "green", "Stream and download work.", link, size, source,
            height, quality_note,
        )
    return _health_result(
        item, "yellow",
        info.get("note") or "It streams, but the size is unknown.",
        link, 0, source, height, quality_note,
    )


def check_items(items, workers=6, timeout=12, use_cache=True):
    """Test many items at the same time. Return {key: result}."""
    unique = {}
    for item in items:
        key = health_key(item)
        if key and key not in unique:
            unique[key] = item
    out = {}
    if not unique:
        return out
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(12, workers))) as pool:
        futures = {
            pool.submit(check_item, item, timeout, use_cache): key
            for key, item in unique.items()
        }
        for future in concurrent.futures.as_completed(futures):
            key = futures[future]
            try:
                out[key] = future.result()
            except Exception as exc:
                out[key] = {
                    "id": key, "state": "red", "label": HEALTH_LABELS["red"],
                    "reason": str(exc), "size": 0, "ts": time.time(),
                }
    with _HEALTH_LOCK:
        _HEALTH.update(out)
    _health_save()
    return out


def _lane_state(counts, total):
    if counts["green"]:
        return "green", "%d of %d links stream and download." % (counts["green"], total)
    if counts["yellow"]:
        return "yellow", "%d of %d links stream but have no exact size." % (counts["yellow"], total)
    if counts["red"]:
        return "red", "Every checked link is dead."
    if total:
        return "unknown", "Not checked yet."
    return "red", "This lane has no items."


def lane_health(catalogs, errors=None):
    """One light for each lane, the synthetic server and the repositories."""
    out = {}
    for lane in LANES:
        counts = {"green": 0, "yellow": 0, "red": 0}
        total = 0
        repos = 0
        for cat in catalogs or []:
            items = [it for it in cat.get("items") or [] if item_lane(it) == lane]
            if not items:
                continue
            repos += 1
            total += len(items)
            for item in items:
                entry = cached_health(item)
                if entry and entry.get("state") in counts:
                    counts[entry["state"]] += 1
        state, reason = _lane_state(counts, total)
        if not repos and errors:
            state = "red"
            reason = "%s did not load." % LANES[lane]
        out[lane] = dict(counts, state=state, reason=reason, total=total, repos=repos)
    return out


def test_all(catalogs=None, errors=None, workers=12):
    """Test every link in every lane at once, fresh. Return all the lights."""
    if catalogs is None:
        catalogs, errors = load_all_repos()
    errors = errors or []
    items = collect_items(catalogs)
    results = check_items(items, workers=workers, use_cache=False)
    return {
        "items": len(items),
        "checked": len(results),
        "health": results,
        "repos": repo_health(catalogs, errors),
        "lanes": lane_health(catalogs, errors),
        "quality": video_quality(),
    }


def repo_health(catalogs, errors):
    """Summarise the light state of each repository URL."""
    out = {}
    for err in errors or []:
        out[err.get("url") or ""] = {
            "state": "red",
            "reason": err.get("error") or "This repository did not load",
            "green": 0, "yellow": 0, "red": 0,
        }
    for cat in catalogs or []:
        counts = {"green": 0, "yellow": 0, "red": 0}
        for item in cat.get("items") or []:
            entry = cached_health(item)
            if entry and entry.get("state") in counts:
                counts[entry["state"]] += 1
        if counts["green"]:
            state, reason = "green", "Stream and download work."
        elif counts["yellow"]:
            state, reason = "yellow", "These items stream but have no exact size."
        elif counts["red"]:
            state, reason = "red", "Every checked link is dead."
        else:
            state, reason = "unknown", "Not checked yet."
        out[cat.get("sourceUrl") or ""] = dict(counts, state=state, reason=reason)
    return out


# ---------- Download manager ----------

DEFAULT_MAX_CONCURRENT_DOWNLOADS = 3


def max_concurrent_downloads():
    """How many downloads may run at the same time. 1 to 8."""
    try:
        value = int(load_settings().get("max_concurrent_downloads", DEFAULT_MAX_CONCURRENT_DOWNLOADS))
    except Exception:
        value = DEFAULT_MAX_CONCURRENT_DOWNLOADS
    return max(1, min(8, value))


def download_filename(url, name):
    """Build a safe file name. Add the URL extension when the name has none."""
    base = Path(str(name or "").strip() or url.split("/")[-1] or "download").name
    if "." not in base:
        ext = Path(urllib.parse.urlparse(str(url or "")).path).suffix
        if ext:
            base += ext
    return base


def probe_download(url, timeout=20):
    """Return the exact media size in bytes, or 0 when it is unknown.

    A page link is followed to its media file first, so the size is the size
    of the video and not the size of the page.
    """
    try:
        return media.probe_url(url, timeout=timeout, quality=video_quality()).get("size") or 0
    except Exception:
        return 0


def _media_dest(url, name):
    """Path for a media download. HLS parts are merged into one MP4."""
    path = download_dir() / (download_filename(url, name) or "download")
    if path.suffix.lower() in ("", ".m3u8", ".mpd"):
        path = path.with_suffix(".mp4")
    return path


def check_free_space(dest_dir, need_bytes):
    """Check the download folder has room. Return (ok, reason)."""
    if not need_bytes:
        return True, ""
    try:
        free = shutil.disk_usage(str(dest_dir)).free
    except Exception:
        return True, ""
    if free < need_bytes:
        return False, f"Not enough free space: need {need_bytes} bytes, have {free} bytes"
    return True, ""


def _acquire_download_slot(entry):
    """Wait for a free download slot. Return False when cancelled while waiting."""
    limit = max_concurrent_downloads()
    while True:
        with DOWNLOADS_LOCK:
            if entry.get("cancel"):
                return False
            running = sum(1 for e in DOWNLOADS.values() if e.get("running"))
            if running < limit:
                entry["running"] = True
                return True
        time.sleep(0.1)


def start_download(url, name, sha256=None, quality=None):
    """Queue one download at the quality the user picked."""
    did = str(uuid.uuid4())
    wanted = media.normalise_quality(
        quality if quality is not None else video_quality(), DEFAULT_QUALITY
    )
    with DOWNLOADS_LOCK:
        DOWNLOADS[did] = {
            "id": did,
            "url": url,
            "name": name or url.split("/")[-1],
            "sha256": sha256,
            "quality": wanted,
            "height": 0,
            "qualityNote": "",
            "status": "queued",
            "progress": 0,
            "total": 0,
            "speed": 0,
            "eta": None,
            "path": None,
            "error": None,
            "exact": None,
            "note": "",
            "mediaKind": "",
            "cancel": False,
            "running": False,
        }

    def worker():
        entry = DOWNLOADS[did]
        try:
            if not _acquire_download_slot(entry):
                with DOWNLOADS_LOCK:
                    entry["status"] = "cancelled"
                return
            with DOWNLOADS_LOCK:
                entry["status"] = "downloading"
                entry["startedAt"] = time.time()

            # Find the real media file first, then read its exact size at
            # the quality the user picked. If that quality is not there,
            # probe_size picks the next one and explains the choice.
            source = media.resolve_media(url) or {"url": url, "kind": "file", "page": url}
            info = media.probe_size(source, quality=wanted)
            size = int(info.get("size") or 0)
            if info.get("media_url"):
                source["media_url"] = info["media_url"]
            with DOWNLOADS_LOCK:
                entry["total"] = size
                entry["exact"] = bool(info.get("exact"))
                entry["note"] = info.get("note") or ""
                entry["mediaKind"] = source["kind"]
                entry["height"] = int(info.get("height") or 0)
                entry["qualityNote"] = info.get("qualityNote") or ""

            if source["kind"] == "hls":
                dest = _media_dest(url, name)
                enough, reason = check_free_space(dest.parent, size)
                if not enough:
                    with DOWNLOADS_LOCK:
                        entry["status"] = "failed"
                        entry["error"] = reason
                    return
                last = {"t": time.time(), "bytes": 0}

                def progress(written):
                    now = time.time()
                    with DOWNLOADS_LOCK:
                        entry["progress"] = written
                        if now - last["t"] >= 0.5:
                            speed = int((written - last["bytes"]) / max(now - last["t"], 0.001))
                            entry["speed"] = speed
                            if speed and size:
                                entry["eta"] = int(max(0, size - written) / speed)
                            last["t"] = now
                            last["bytes"] = written

                try:
                    final = media.download_hls(
                        source, dest, progress, lambda: entry.get("cancel"),
                        quality=wanted,
                    )
                except media.Cancelled:
                    with DOWNLOADS_LOCK:
                        entry["status"] = "cancelled"
                        entry["speed"] = 0
                        entry["eta"] = None
                    return
                saved = final.stat().st_size if final.exists() else 0
                with DOWNLOADS_LOCK:
                    entry["path"] = str(final)
                    entry["progress"] = saved or entry["progress"]
                    if saved:
                        entry["total"] = saved
                    entry["speed"] = 0
                    entry["eta"] = None
                    entry["status"] = "done"
                return

            req = urllib.request.Request(source["url"], headers={"User-Agent": "streaming-platform-reader/1.0"})
            with open_url(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length", 0)) or size
                filename = download_filename(url, name) or did
                dest = download_dir() / filename
                enough, reason = check_free_space(dest.parent, total)
                if not enough:
                    with DOWNLOADS_LOCK:
                        entry["status"] = "failed"
                        entry["error"] = reason
                    return
                with DOWNLOADS_LOCK:
                    entry["total"] = total
                h = hashlib.sha256()
                downloaded = 0
                last_t = time.time()
                last_b = 0
                with open(dest, "wb") as f:
                    while True:
                        if entry.get("cancel"):
                            with DOWNLOADS_LOCK:
                                entry["status"] = "cancelled"
                            try:
                                dest.unlink()
                            except Exception:
                                pass
                            return
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        h.update(chunk)
                        downloaded += len(chunk)
                        now = time.time()
                        with DOWNLOADS_LOCK:
                            entry["progress"] = downloaded
                            if now - last_t >= 0.5:
                                speed = int((downloaded - last_b) / max(now - last_t, 0.001))
                                entry["speed"] = speed
                                if speed and total:
                                    entry["eta"] = int(max(0, total - downloaded) / speed)
                                last_t = now
                                last_b = downloaded
                with DOWNLOADS_LOCK:
                    entry["path"] = str(dest)
                    entry["speed"] = 0
                    entry["eta"] = None
                if sha256:
                    actual = h.hexdigest()
                    if actual.lower() != str(sha256).lower().replace("sha256-", ""):
                        with DOWNLOADS_LOCK:
                            entry["status"] = "failed"
                            entry["error"] = f"SHA-256 mismatch: {actual}"
                        return
                with DOWNLOADS_LOCK:
                    entry["status"] = "done"
        except Exception as exc:
            with DOWNLOADS_LOCK:
                entry["status"] = "failed"
                entry["error"] = str(exc)
        finally:
            with DOWNLOADS_LOCK:
                entry["running"] = False

    threading.Thread(target=worker, daemon=True).start()
    return did


def start_bulk_downloads(items, skip_existing=True, quality=None):
    """Queue many downloads at one quality. Return started ids and skips."""
    started = []
    skipped = []
    seen = set()
    with DOWNLOADS_LOCK:
        active_urls = {e.get("url") for e in DOWNLOADS.values()
                       if e.get("status") in ("queued", "downloading")}
    dest = download_dir()
    for it in items:
        url = it.get("url") or it.get("jarUrl") or ""
        name = it.get("name") or (url.split("/")[-1] if url else "download")
        if not url:
            skipped.append({"name": name, "reason": "No download URL"})
            continue
        if url in seen:
            skipped.append({"name": name, "reason": "Already in the queue"})
            continue
        seen.add(url)
        if url in active_urls:
            skipped.append({"name": name, "reason": "Already in the queue"})
            continue
        if skip_existing:
            target = dest / download_filename(url, name)
            try:
                if target.exists() and target.stat().st_size and not it.get("sha256"):
                    skipped.append({"name": name, "reason": "File is already in the download folder"})
                    continue
            except OSError:
                pass
        started.append(start_download(url, name, it.get("sha256"), quality))
    return {"started": started, "skipped": skipped}


def retry_failed_downloads():
    """Start the failed and cancelled downloads again. Return the new ids."""
    with DOWNLOADS_LOCK:
        old = [dict(e) for e in DOWNLOADS.values()
               if e.get("status") in ("failed", "cancelled")]
    ids = []
    for e in old:
        ids.append(start_download(
            e.get("url"), e.get("name"), e.get("sha256"), e.get("quality")
        ))
        with DOWNLOADS_LOCK:
            DOWNLOADS.pop(e.get("id"), None)
    return ids


def cancel_download(did):
    with DOWNLOADS_LOCK:
        if did in DOWNLOADS:
            DOWNLOADS[did]["cancel"] = True


def cancel_all_downloads():
    """Cancel every queued or running download. Return their ids."""
    with DOWNLOADS_LOCK:
        ids = [
            did for did, entry in DOWNLOADS.items()
            if entry.get("status") in ("queued", "downloading")
        ]
        for did in ids:
            DOWNLOADS[did]["cancel"] = True
    return ids


def clear_finished_downloads():
    with DOWNLOADS_LOCK:
        for did in list(DOWNLOADS):
            if DOWNLOADS[did].get("status") in ("done", "failed", "cancelled"):
                del DOWNLOADS[did]


# ---------- HTTP handler ----------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def _send(self, code, body, content_type="text/plain; charset=utf-8", headers=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json; charset=utf-8")

    def _read_body(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            return {}

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        qs = {}
        if "?" in self.path:
            for part in self.path.split("?", 1)[1].split("&"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    qs[k] = urllib.request.unquote(v)

        if path in ("/", "/index.html"):
            html = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
            self._send(200, html, "text/html; charset=utf-8")
        elif path == "/api/catalogs":
            catalogs, errors = load_all_repos()
            self._json(200, {"catalogs": catalogs, "errors": errors})
        elif path == "/api/settings":
            self._json(200, load_settings())
        elif path == "/api/installed":
            self._json(200, load_installed())
        elif path == "/api/favorites":
            self._json(200, load_favorites())
        elif path == "/api/recents":
            self._json(200, load_recents())
        elif path == "/api/downloads":
            with DOWNLOADS_LOCK:
                self._json(200, {"downloads": list(DOWNLOADS.values())})
        elif path == "/api/health":
            with _HEALTH_LOCK:
                self._json(200, {
                    "health": dict(_HEALTH),
                    "labels": HEALTH_LABELS,
                    "quality": video_quality(),
                    "choices": QUALITY_CHOICES,
                })
        elif path == "/api/network":
            self._json(200, {
                "dns": {"mode": dns_mode(), "server": dns_server() or "system", "labels": DNS_LABELS},
                "warp": warp_status(),
            })
        elif path == "/api/export/installed":
            data = load_installed()
            body = json.dumps(data, indent=2)
            self._send(200, body, "application/json; charset=utf-8",
                       headers={"Content-Disposition": "attachment; filename=installed.json"})
        else:
            self._send(404, "Not found")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._read_body()

        if path == "/api/settings":
            save_settings(body)
            self._json(200, {"ok": True})
        elif path == "/api/repos/add":
            url = body.get("url")
            ok, reason = is_valid_repo_url(url)
            if not ok:
                self._json(400, {"error": reason})
                return
            s = load_settings()
            if not any(r.get("url") == url for r in s["repos"]):
                s["repos"].append({"url": url, "kind": "auto"})
                save_settings(s)
            self._json(200, load_settings())
        elif path == "/api/repos/remove":
            s = load_settings()
            url = body.get("url")
            s["repos"] = [r for r in s["repos"] if r.get("url") != url]
            save_settings(s)
            self._json(200, load_settings())
        elif path == "/api/installed":
            d = load_installed()
            item = body.get("item")
            if item and not any(x.get("id") == item.get("id") for x in d["items"]):
                item["installedAt"] = time.time()
                d["items"].append(item)
                save_installed(d)
            self._json(200, d)
        elif path == "/api/installed/remove":
            d = load_installed()
            iid = body.get("id")
            d["items"] = [x for x in d["items"] if x.get("id") != iid]
            save_installed(d)
            self._json(200, d)
        elif path == "/api/favorites":
            d = load_favorites()
            iid = body.get("id")
            if iid and iid not in d["ids"]:
                d["ids"].append(iid)
                save_favorites(d)
            self._json(200, d)
        elif path == "/api/favorites/remove":
            d = load_favorites()
            iid = body.get("id")
            d["ids"] = [x for x in d["ids"] if x != iid]
            save_favorites(d)
            self._json(200, d)
        elif path == "/api/recents":
            d = load_recents()
            iid = body.get("id")
            if iid:
                d["ids"] = [x for x in d["ids"] if x != iid]
                d["ids"].insert(0, iid)
                d["ids"] = d["ids"][:20]
                save_recents(d)
            self._json(200, d)
        elif path == "/api/download":
            did = start_download(
                body.get("url"), body.get("name"), body.get("sha256"),
                body.get("quality"),
            )
            self._json(200, {"id": did})
        elif path == "/api/quality":
            self._json(200, {"ok": True, "quality": set_video_quality(body.get("quality"))})
        elif path == "/api/test-all":
            self._json(200, test_all())
        elif path == "/api/dns/test":
            self._json(200, check_dns(body.get("host") or "cloudflare.com"))
        elif path == "/api/health":
            items = body.get("items") or []
            self._json(200, {"health": check_items(items), "labels": HEALTH_LABELS})
        elif path == "/api/priority":
            lanes = set_source_priority(body.get("lane"))
            self._json(200, {"ok": True, "order": lanes, "primary": lanes[0]})
        elif path == "/api/vpn":
            action = str(body.get("action") or "status").lower()
            if action == "connect":
                self._json(200, warp_connect())
            elif action == "disconnect":
                self._json(200, warp_disconnect())
            else:
                self._json(200, warp_status())
        elif path == "/api/cache/clear":
            for p in CACHE_DIR.glob("*.json"):
                try:
                    p.unlink()
                except Exception:
                    pass
            self._json(200, {"ok": True})
        else:
            self._send(404, "Not found")


def run_web():
    global PORT
    port = int(os.environ.get("PORT", 0)) or find_free_port(PORT)
    PORT = port
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.5)
    url = f"http://{HOST}:{PORT}"
    print(f"Web fallback running at {url}", flush=True)
    try:
        webbrowser.open(url)
    except Exception:
        pass
    print("Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main():
    try:
        import desktop
        desktop.run()
    except Exception as exc:
        print(f"Native desktop UI not available ({exc}); falling back to browser.", flush=True)
        run_web()


if __name__ == "__main__":
    main()
