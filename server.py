#!/usr/bin/env python3
"""Local server for the piano-coach web app.

Serves web/ at http://127.0.0.1:8765 (this computer only), saves drill takes
to sessions/, and imports songs into songs/.
Start: python3 server.py   Then open http://127.0.0.1:8765 in Chrome.
Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import analyze  # pyright: ignore[reportMissingImports]  # noqa: E402  (path set on the line above)
import songs  # pyright: ignore[reportMissingImports]  # noqa: E402

HOST, PORT = "127.0.0.1", 8765
WEB_DIR = ROOT / "web"
SESSIONS_DIR = analyze.SESSIONS_DIR
MAX_BODY = 2 * 1024 * 1024
WEB_MODES = ("explore", "notes", "technique", "chords", "songs")
SONG_URL = re.compile(r"^/api/songs/([a-z0-9][a-z0-9-]{0,63})(/score)?$")
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
ALLOWED_ORIGINS = {f"http://{host}" for host in ALLOWED_HOSTS}


def check_take(take) -> str | None:
    """Return what is wrong with a take, or None when it is valid."""
    if not isinstance(take, dict):
        return "the take must be a JSON object"
    if take.get("mode") not in WEB_MODES:
        return f"mode must be one of: {', '.join(WEB_MODES)}"
    events = take.get("events", [])
    if not isinstance(events, list) or not all(_valid_event(e) for e in events):
        return "events must be a list of {t, type: on|off|cc, note} objects"
    results = take.get("results", {})
    if not isinstance(results, dict):
        return "results must be an object"
    if take["mode"] == "songs":
        steps = results.get("steps", [])
        if not isinstance(steps, list) or not all(isinstance(s, dict) and isinstance(s.get("notes"), list) for s in steps):
            return "results.steps must be a list of objects with notes"
        return None
    cards = results.get("cards", [])
    if not isinstance(cards, list) or not all(isinstance(c, dict) and "target" in c for c in cards):
        return "results.cards must be a list of objects with a target"
    return None


def _valid_event(event) -> bool:
    if not isinstance(event, dict) or not isinstance(event.get("t"), (int, float)):
        return False
    if event.get("type") == "cc":
        return isinstance(event.get("cc"), int)
    return event.get("type") in ("on", "off") and isinstance(event.get("note"), int)


def save_take(take: dict) -> Path:
    """Write the take to sessions/ under a name made here, never from the request."""
    SESSIONS_DIR.mkdir(exist_ok=True)
    now = datetime.now()
    label = re.sub(r"[^a-z0-9_-]+", "-", str(take.get("label") or "take").lower()).strip("-")[:40] or "take"
    take.setdefault("version", 1)
    take.setdefault("started_at", now.astimezone().isoformat(timespec="seconds"))
    stem = f'{now:%Y%m%d-%H%M%S}-{take["mode"]}-{label}'
    for n in range(1, 100):
        path = SESSIONS_DIR / (f"{stem}.json" if n == 1 else f"{stem}-{n}.json")
        try:
            with path.open("x") as file:
                json.dump(take, file, separators=(",", ":"))
            return path
        except FileExistsError:
            continue
    raise OSError("too many takes in one second")


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        if self.path.startswith("/api/"):          # skip the noise of static files
            super().log_message(format, *args)

    def do_GET(self):
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            return super().do_GET()
        if not self._trusted():
            return self._json({"error": "requests must come from the piano-coach page"}, HTTPStatus.FORBIDDEN)
        if url.path == "/api/sessions":
            return self._recent(parse_qs(url.query))
        if url.path == "/api/songs":
            return self._json({"songs": songs.list_songs()})
        match = SONG_URL.match(url.path)
        if match:
            return self._song(match.group(1), score=bool(match.group(2)))
        return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/session", "/api/songs"):
            return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        if not self._trusted():
            return self._json({"error": "requests must come from the piano-coach page"}, HTTPStatus.FORBIDDEN)
        if path == "/api/songs":
            return self._import_song()
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "send JSON (Content-Type: application/json)"},
                              HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        length = self._length()
        if length > MAX_BODY:
            return self._json({"error": f"a take can be at most {MAX_BODY} bytes"}, HTTPStatus(413))
        if length <= 0:
            return self._json({"error": "the request has no body"}, HTTPStatus.BAD_REQUEST)
        try:
            take = json.loads(self.rfile.read(length))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._json({"error": "the body is not valid JSON"}, HTTPStatus.BAD_REQUEST)
        problem = check_take(take)
        if problem:
            return self._json({"error": problem}, HTTPStatus.BAD_REQUEST)
        take["source"] = "web"
        path = save_take(take)
        try:
            summary = analyze.summarize(take)
            summary["text"] = analyze.render(summary)
        except (ValueError, KeyError, TypeError) as err:
            summary = {"error": f"saved, but the analysis failed: {err}"}
        summary["file"] = path.name
        return self._json(summary, HTTPStatus.CREATED)

    def _import_song(self):
        """Body: the raw file. Header X-Filename: its name (URL-encoded), for the title and the type."""
        if not (self.headers.get("Content-Type") or "").startswith("application/octet-stream"):
            return self._json({"error": "send the file itself (Content-Type: application/octet-stream)"},
                              HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        length = self._length()
        if length > songs.MAX_FILE_BYTES:
            return self._json({"error": f"a song file can be at most {songs.MAX_FILE_BYTES // (1024 * 1024)} MB"},
                              HTTPStatus(413))
        if length <= 0:
            return self._json({"error": "the request has no file"}, HTTPStatus.BAD_REQUEST)
        filename = unquote(self.headers.get("X-Filename") or "song")[:200]
        data = self.rfile.read(length)
        try:
            info = songs.import_and_save(data, filename)
        except songs.SongError as err:
            return self._json({"error": str(err)}, HTTPStatus.BAD_REQUEST)
        return self._json(info, HTTPStatus.CREATED)

    def _song(self, song_id: str, score: bool):
        try:
            if score:
                body = songs.score_path(song_id).read_bytes()
                return self._send(body, "application/vnd.recordare.musicxml+xml; charset=utf-8")
            return self._json(songs.load(song_id))
        except (songs.SongError, FileNotFoundError):
            return self._json({"error": f"there is no song {song_id}"}, HTTPStatus.NOT_FOUND)

    def _length(self) -> int:
        try:
            return int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return 0

    def _trusted(self) -> bool:
        """Block DNS rebinding (Host header) and requests that other websites start (Origin header)."""
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in ALLOWED_HOSTS and (origin is None or origin in ALLOWED_ORIGINS)

    def _recent(self, query: dict):
        mode, label = (query.get("mode") or [None])[0], (query.get("label") or [None])[0]
        try:
            limit = max(1, min(100, int((query.get("limit") or ["20"])[0])))
        except ValueError:
            return self._json({"error": "limit must be a whole number"}, HTTPStatus.BAD_REQUEST)
        takes = []
        for path in sorted(SESSIONS_DIR.glob("*.json"), reverse=True):
            try:
                take = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if (mode and take.get("mode") != mode) or (label and take.get("label") != label):
                continue
            take["file"] = path.name
            takes.append(take)
            if len(takes) >= limit:
                break
        return self._json({"takes": takes})

    def _json(self, data, status=HTTPStatus.OK):
        self._send(json.dumps(data).encode(), "application/json", status)

    def _send(self, body: bytes, content_type: str, status=HTTPStatus.OK):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    handler = partial(Handler, directory=str(WEB_DIR))
    try:
        server = ThreadingHTTPServer((HOST, PORT), handler)
    except OSError as err:
        print(f"server: cannot use port {PORT} ({err.strerror}). Is the server already running?", file=sys.stderr)
        return 1
    print(f"Open http://{HOST}:{PORT} in Chrome. Ctrl-C stops the server.", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
