#!/usr/bin/env python3
"""F1 Lap Explorer: F1 lap times, long-run trends and tyre drop-off in your browser.

Run it with:  python3 f1_lap_explorer.py
It starts a small web server on this computer, opens the explorer in your
browser and fetches session data from OpenF1 (https://openf1.org).

Options:
  --port 8765        port to listen on (default 8765)
  --no-browser       don't open the browser automatically

Uses only the Python standard library (Python 3.8 or newer).
"""
import argparse
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

API = "https://api.openf1.org/v1/"
COMP = {"SOFT": "S", "MEDIUM": "M", "HARD": "H", "INTERMEDIATE": "I", "WET": "W"}
HERE = Path(__file__).resolve().parent
PAGE = HERE / "index.html"
CACHE = HERE / "cache"  # every download is saved here; see disk_read / disk_write
LOGS = HERE / "logs"  # the page posts its activity log here, for diagnosing problems
LIVE_BLOCK = ("OpenF1 blocks free access while a session is live. "
              "Sessions you've loaded before still work; try again after the session ends.")

_lock = threading.Lock()
_last = [0.0]
_cache = {}  # key -> (expires_at, value)


class UserError(Exception):
    """An error whose message is shown in the page as it is."""


def get(endpoint, **query):
    """GET an OpenF1 endpoint, spaced out and retried to respect its rate limit."""
    url = API + endpoint + "?" + urllib.parse.urlencode(query)
    req = urllib.request.Request(url, headers={"User-Agent": "f1-lap-explorer/1.0", "Accept": "application/json"})
    with _lock:  # one request at a time across all browser calls
        for attempt in range(5):
            wait = 0.8 - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 4:
                    try:
                        pause = float(e.headers.get("Retry-After") or 0)
                    except ValueError:
                        pause = 0
                    time.sleep(min(max(pause, 2 ** attempt * 2), 30))
                    continue
                if e.code == 429:
                    raise UserError("OpenF1 is limiting how often we can ask (HTTP 429). Wait a minute and refresh.")
                if e.code in (401, 403):
                    raise UserError(LIVE_BLOCK)
                raise UserError(f"OpenF1 returned HTTP {e.code}.")
            except urllib.error.URLError as e:
                raise UserError(f"Couldn't reach OpenF1: {e.reason}")
    if isinstance(data, dict):  # OpenF1 answers some errors as an object
        raise UserError(str(data.get("detail") or data.get("error") or data))
    return data


def cached(key, seconds, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    value = fn()
    _cache[key] = (now + seconds, value)
    return value


def disk_read(name):
    try:
        return (CACHE / name).read_text(encoding="utf-8")
    except OSError:
        return None


def disk_write(name, text):
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = CACHE / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(CACHE / name)
    except OSError:
        pass  # saving is a convenience; never fail a request over it


def event_name(m, s):
    return (m or {}).get("meeting_name") or s.get("location") or s.get("country_name") or "Event"


def label(s, m=None):
    return f"{s.get('year')} {event_name(m, s)} · {s.get('session_name')}"


def ended_long_ago(end_iso, hours=3):
    try:
        end = datetime.fromisoformat(end_iso)
        return (datetime.now(timezone.utc) - end).total_seconds() > hours * 3600
    except (ValueError, TypeError):
        return False


def sessions_json(year):
    def build():
        sessions = [s for s in get("sessions", year=year) if not s.get("is_cancelled")]
        meetings = {m["meeting_key"]: m for m in get("meetings", year=year)}
        sessions.sort(key=lambda s: s["date_start"], reverse=True)
        return json.dumps([{"key": s["session_key"], "session": s.get("session_name"),
                            "meeting_key": s.get("meeting_key"),
                            "meeting": event_name(meetings.get(s.get("meeting_key")), s),
                            "label": label(s, meetings.get(s.get("meeting_key"))),
                            "start": s["date_start"], "end": s["date_end"]} for s in sessions])
    name = f"sessions-{year}.json"
    try:
        text = cached(("sessions", year), 600, build)
    except UserError as e:
        saved = disk_read(name)
        if saved is None:
            raise
        return saved, f"{e} Showing the saved session list."
    disk_write(name, text)
    return text, ""


def saved_session(key):
    """The saved CSV for a session, and whether it is final (saved well after the session ended)."""
    text = disk_read(f"laps-{key}.csv")
    if not text:
        return None, False
    head = text.split("\n", 1)[0].lstrip("# ").split("|")
    return text, len(head) >= 3 and ended_long_ago(head[2])


def laps_csv(key):
    saved, final = saved_session(key)
    if final:
        return saved, "", "saved"
    try:
        text = fetch_laps(key)
    except UserError as e:
        if saved is None:
            raise
        return saved, f"{e} Showing the saved copy of this session.", "saved"
    if text.count("\n") > 1:
        disk_write(f"laps-{key}.csv", text)
    return text, "", "OpenF1"


def fetch_laps(key):
    found = cached(("session", key), 3600, lambda: get("sessions", session_key=key))
    if not found:
        raise UserError(f"No session found for key {key}.")
    s = found[0]
    k = s["session_key"]

    def build():
        m = get("meetings", meeting_key=s.get("meeting_key"))
        drivers = {d["driver_number"]: (d.get("name_acronym") or str(d["driver_number"]))
                   for d in get("drivers", session_key=k)}
        stints = get("stints", session_key=k)
        laps = get("laps", session_key=k)

        def compound(num, lap):
            for st in stints:
                if st.get("driver_number") == num and (st.get("lap_start") or 0) <= lap <= (st.get("lap_end") or 999):
                    return COMP.get((st.get("compound") or "").upper(), "U")
            return "U"

        out = [f"# {label(s, m[0] if m else None)}|{k}|{s.get('date_end', '')}", "lap,driver,compound,time"]
        for lap in sorted(laps, key=lambda x: (x.get("lap_number") or 0, x.get("driver_number") or 0)):
            t = lap.get("lap_duration")
            if not t or not lap.get("lap_number"):
                continue
            num = lap["driver_number"]
            out.append(f"{lap['lap_number']},{drivers.get(num, num)},{compound(num, lap['lap_number'])},{t:.3f}")
        return "\n".join(out)

    return cached(("laps", k), 50, build)


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="text/plain; charset=utf-8", note="", source=""):
        data = body.encode("utf-8")
        self.send_response(code)
        if source:
            self.send_header("X-Source", source)
        if note:
            self.send_header("X-Note", urllib.parse.quote(note))
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        try:
            if url.path in ("/", "/index.html"):
                self.send(200, PAGE.read_text(encoding="utf-8"), "text/html; charset=utf-8")
            elif url.path == "/api/ping":
                self.send(200, "ok")
            elif url.path == "/api/sessions":
                year = int(q.get("year", [datetime.now().year])[0])
                text, note = sessions_json(year)
                self.send(200, text, "application/json", note)
            elif url.path == "/api/laps":
                key = q.get("session", [""])[0]
                if not key.isdigit():
                    raise UserError("Pick a session first.")
                text, note, source = laps_csv(int(key))
                self.send(200, text, "text/csv; charset=utf-8", note, source)
            else:
                self.send(404, "Not found")
        except UserError as e:
            self.send(502, str(e))
        except Exception as e:  # noqa: BLE001
            self.send(500, f"Something went wrong: {e}")

    def do_POST(self):  # noqa: N802
        if urllib.parse.urlparse(self.path).path != "/api/log":
            return self.send(404, "Not found")
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 200_000)
            text = self.rfile.read(n).decode("utf-8", "replace")
            LOGS.mkdir(parents=True, exist_ok=True)
            f = LOGS / "app.log"
            if f.exists() and f.stat().st_size > 2_000_000:
                f.replace(LOGS / "app.log.1")
            with f.open("a", encoding="utf-8") as fh:
                fh.write(text.rstrip("\n") + "\n")
            self.send(200, "ok")
        except OSError as e:
            self.send(500, f"Couldn't write the log: {e}")

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    if not PAGE.exists():
        raise SystemExit(f"Can't find {PAGE.name} next to {Path(__file__).name}. Keep the two files together.")
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"F1 Lap Explorer running at {url}  (press Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
