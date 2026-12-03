#!/usr/bin/env python3
"""
814 NAS Flying Tigers: local viewer server.

Serves the Merlin folder on http://localhost:8814 with HTTP Range support, so
the browser can seek inside the large scene videos, then opens the page.

  python3 tools/serve.py            # serve and open the browser
  python3 tools/serve.py --port 9000 --no-open

Stop it with Ctrl+C (or close the Terminal window).
"""
import argparse, http.server, os, re, signal, socketserver, subprocess, sys, threading, time, webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Handler(http.server.SimpleHTTPRequestHandler):
    # Python's default for .m4a (audio/mp4a-latm) is not played by browsers
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".m4a": "audio/mp4", ".mp4": "video/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".aac": "audio/aac"}

    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, fmt, *args):
        pass  # keep the Terminal quiet

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or os.path.isdir(path) or not os.path.exists(path):
            return super().send_head()
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if not m:
            return super().send_head()
        size = os.path.getsize(path)
        start = int(m.group(1)) if m.group(1) else None
        end = int(m.group(2)) if m.group(2) else None
        if start is None:            # suffix range: last N bytes
            start = max(0, size - (end or 0))
            end = size - 1
        if end is None or end >= size:
            end = size - 1
        if start >= size or start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return None
        f = open(path, "rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        self._remaining = end - start + 1
        return f

    def copyfile(self, source, outputfile):
        rem = getattr(self, "_remaining", None)
        if rem is None:
            return super().copyfile(source, outputfile)
        try:
            while rem > 0:
                buf = source.read(min(1 << 20, rem))
                if not buf:
                    break
                outputfile.write(buf)
                rem -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser cancelled a request while seeking
        finally:
            self._remaining = None


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def stop_old_viewer(port):
    """An older copy of this viewer left running keeps serving old code, and a
    new launch would only reopen the browser on it. Stop it, but only if the
    process holding the port is this viewer's serve.py."""
    try:
        pids = subprocess.run(["lsof", "-ti", f"tcp:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout.split()
    except OSError:
        return False
    stopped = False
    for pid in pids:
        try:
            cmd = subprocess.run(["ps", "-o", "command=", "-p", pid], capture_output=True, text=True).stdout
        except OSError:
            continue
        if "serve.py" in cmd and int(pid) != os.getpid():
            os.kill(int(pid), signal.SIGTERM)
            stopped = True
    if stopped:
        time.sleep(0.8)
    return stopped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8814)
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    try:
        srv = Server(("127.0.0.1", a.port), Handler)
    except OSError:
        srv = None
        if stop_old_viewer(a.port):
            print("Replaced an older copy of the viewer that was still running.")
            try:
                srv = Server(("127.0.0.1", a.port), Handler)
            except OSError:
                srv = None
    if srv is None:
        url = f"http://localhost:{a.port}/"
        print(f"Port {a.port} is already in use: the viewer is probably already running at {url}")
        if not a.no_open:
            webbrowser.open(url)
        return
    url = f"http://localhost:{a.port}/"
    print(f"814 Flying Tigers viewer running at {url}")
    print("Leave this window open while you use it. Press Ctrl+C to stop.")
    if not a.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
