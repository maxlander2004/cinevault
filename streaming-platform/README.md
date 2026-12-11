# Streaming Platform Reader

A native desktop app that reads Synthetiq-Modules and CloudStream extension repositories, plus any custom repositories you add.

## Desktop app

The main UI is a native PyQt6 window with five pages:

- **Home** – Netflix-style rows (Continue watching, My library, Favorites, categories), a large search bar, and a **Grid** button that switches to one grid
- **Browse** – search and filter all sources, with a detail panel, link lights, **Play**, **Add to library**, **Check links**, and bulk download or **Play all**
- **Library** – installed items, favorites, recent items, an Updates tab, **Play all**, **Play selected**, and **Download all**
- **Downloads** – exact file size, progress bars, speed and time left, retry, **Cancel all**, play finished files, open folder
- **Settings** – video quality, content priority, link tests, repositories, download folder, DNS, Cloudflare WARP, cache, export

A small red square floats at the bottom right. Tap it to open the **Sources** box.

Click a card on Home to open the item. The card buttons let you play, add the item to your library, favorite it, or download it.

## Media player

**Play** opens the media player. It streams the item link, or plays a finished download from disk. The playlist shows every item you chose as a grid on the right, in the style of MX Player. The player has play/pause, stop, previous, next, a time slider, volume, and fullscreen. Press Space to play or pause. Press Esc to leave fullscreen.

Open **Open → Play stream link...** to play any link or local file. The player uses QtMultimedia, which comes with PyQt6. Video playback also needs the media codecs of your system (GStreamer on Linux).

## Bulk download

In Browse, select one or more items and press **Download selected**. Press **Download all shown** to queue every item that the current search and source filter shows.

The app skips items without a link, items already in the queue, and files already in the download folder. A failed file does not stop the others.

Three downloads run at the same time by default. You can change this in the settings file (`max_concurrent_downloads`, 1 to 8):

```json
{ "max_concurrent_downloads": 4 }
```

Downloads show speed and time left, and **Retry failed** starts failed and cancelled files again. **Cancel all** stops every queued and running download. A finished file has a **Play** button.

## Video quality

Pick the quality in **Settings → Video quality** or in the **Sources** box. The choices start at 320p and go up to 2160p. Playback and every download use the quality you pick. The link light and its size also use it.

The app asks for the exact quality first. If a stream does not have it, the app does not stop. It looks for the next quality that is there:

1. The exact height.
2. The closest height below it.
3. The closest height above it, when nothing is below.

A download shows which quality it got, for example "720p" together with the note "1080p is not here. You get 720p, the next quality below." A direct file has no quality steps, so it stays as it is.

## Exact size and the download engine

A page gives its own size, not the size of the video. That is why a download can say 130 MB and then grow to 1.2 GB. The app never uses the page size for a video.

Before a download starts, the app finds the real media link behind the item:

1. It follows the item link and any frame inside it.
2. It takes a direct file, an HLS playlist (`.m3u8`) or a DASH manifest (`.mpd`) at your quality, or the next quality that is there.
3. For a direct file it reads the size from the server.
4. For HLS it reads every part and adds up the byte sizes of all parts. This sum is the exact size of the finished file.
5. For DASH it gives an estimate from the stream bitrate, and marks it as an estimate.

HLS downloads save every part and join them into one file. If `ffmpeg` is on the PATH, the app also joins them into an MP4. Without `ffmpeg` the file is a `.ts`, which most players open.

A stream that is encrypted, or that gives no part size, shows "stream only". It can play but the app does not promise an exact download.

## Link lights

A coloured dot shows the state of every item, repository and card:

- **Green** – the link gives a video, and the app knows the exact size. Stream and download work.
- **Yellow** – the link works but holds no video link, or the size is unknown. Stream only, or not playable yet.
- **Red** – the link does not answer. The item is dead.
- **Grey** – not checked yet.

Press **Check links** in Browse, **Test all sources** in Settings, **Test all** in the Sources box, or **Check link** in an item window. **Test all** tests every link in both lanes at the same time and lights them all. Results are saved for 6 hours, so the window opens with the last result. A result from another quality is not reused.

A CloudStream plugin (`.jar`) is a program, not a video. The app cannot run it, so the plugin stays yellow until the item gives a direct media link. Repositories that give a stream link turn green.

## Primary and secondary sources

The app has two lanes: the **synthetic server** and the **CloudStream repositories**. One lane is primary and the other is the fallback. The synthetic server is primary by default.

When the same title is in both lanes, the app shows it once. The primary copy shows first and its link is used first. If that link fails, the app tries the fallback copy.

Open the floating **Sources** box to see a big light for the synthetic server and one for the repositories, swap the primary and secondary lane, change the quality, and see the installed plugins and repositories with their lights. **Settings → Content priority** does the same swap.

## Build the Windows EXE

`.github/workflows/streaming-platform-exe.yml` runs the tests and builds the app on a Windows runner with PyInstaller. It runs on every change under `streaming-platform/`, on a manual run, and on a `streaming-v*` tag. The EXE is in the `streaming-platform-windows` artifact as `StreamingPlatformReader-windows.zip`. A tag run also adds the zip to that GitHub Release.

To build on your own Windows machine:

```
pip install pyinstaller PyQt6
cd streaming-platform
python build.py
```

The app is in `dist/StreamingPlatformReader/`.

## DNS

Settings offers a DNS server for the app's own requests:

- System DNS (the default)
- Cloudflare 1.1.1.1
- Google 8.8.8.8
- Quad9 9.9.9.9
- A custom IPv4 server

The app sends a DNS query to that server, then connects to the address it gets back. If the server gives no address, the app uses the system resolver and Settings says so. **Test DNS** shows whether a name resolves and how long it took.

## Cloudflare WARP (VPN)

The app can turn Cloudflare WARP on and off. WARP is a separate Cloudflare program, so install it first from https://1.1.1.1/ (the **Get WARP** button opens that page).

Settings shows the WARP state. **Connect VPN** turns WARP on and registers the client when needed. **Disconnect VPN** turns it off. The app calls the `warp-cli` command line tool, so `warp-cli` must be on the PATH.

## Keyboard shortcuts

- `Ctrl+R` – refresh catalogs
- `Ctrl+F` – search in Browse
- `Ctrl+1` to `Ctrl+5` – Home, Browse, Library, Downloads, Settings
- `Ctrl+Q` – quit

## Move your setup to another machine

**Settings → Export setup** saves repositories, installed items, favorites and recents in one JSON file. **Import setup** merges that file on another machine. The download folder is not changed by an import.

If the window closes on an error, the app writes the details to `crash.log` in the app data folder.

Run it:

```bash
cd streaming-platform
python3 app.py
```

If PyQt6 cannot start, the app falls back to a local web page in your browser.

## Requirements

```bash
pip install PyQt6 PyQt6-WebEngine cryptography
```

Only PyQt6 is needed for the native window. The web fallback uses the standard library.

## Where files go

- App data: `~/.local/share/StreamingPlatformReader` (Linux), `%APPDATA%\StreamingPlatformReader` (Windows), `~/Library/Application Support/StreamingPlatformReader` (macOS)
- Downloads: your `Downloads/StreamingPlatformReader` folder by default. You can change it in Settings.

## Build a standalone executable

```bash
pip install pyinstaller
python3 build.py
```
