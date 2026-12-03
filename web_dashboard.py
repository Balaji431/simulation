#!/usr/bin/env python3
"""
web_dashboard.py - Browser-based Monitoring Dashboard for the Multithreaded C Server.

Mirrors the Tkinter monitoring dashboard (Client Activity, Thread Monitor,
Server Logs, live counters, Start/Stop/Clear controls) over HTTP so it works
inside Docker / headless Linux environments and can be viewed in any browser.
"""

import argparse
import collections
import http.server
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Deque, Dict, Optional

from client_simulator import ClientSimulator, SLIDE_TOPICS

MAX_PANE_LINES = 250


class ServerController:
    def __init__(self, port: int = 9000, threads: int = 8):
        self.port = port
        self.threads = threads
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.lock = threading.Lock()
        self.proc: Optional[subprocess.Popen] = None
        self.is_online = False
        self.requests_processed = 0
        self.active_clients = 0
        self.active_threads = 0
        self.client_lines: Deque[str] = collections.deque(maxlen=MAX_PANE_LINES)
        self.thread_lines: Deque[str] = collections.deque(maxlen=MAX_PANE_LINES)
        self.log_lines: Deque[str] = collections.deque(maxlen=MAX_PANE_LINES)
        self.sim_running = False
        self.last_sim_result: Optional[Dict] = None

    def _find_binary(self) -> str:
        for rel in ("server", os.path.join("src", "server")):
            p = os.path.join(self.base_dir, rel)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
        return os.path.join(self.base_dir, "server")

    def _port_open(self) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=0.25):
                return True
        except OSError:
            return False

    def _process_line(self, raw_line: str) -> None:
        line = raw_line.strip()
        if not line:
            return
        with self.lock:
            if line.startswith("{") and line.endswith("}"):
                try:
                    data = json.loads(line)
                    if data.get("event") == "request_processed":
                        tid = data.get("thread_id")
                        if tid:
                            self.thread_lines.append(f"Thread {tid} -> Processed Request")
                        tot = data.get("total_requests")
                        if isinstance(tot, int) and tot > self.requests_processed:
                            self.requests_processed = tot
                    return
                except json.JSONDecodeError:
                    pass

            if line.startswith("Client Request ->"):
                self.client_lines.append(line)
                self.requests_processed += 1
                return

            if line.startswith("Thread ") and "->" in line:
                self.thread_lines.append(line)
                return

            if line.startswith("[STATS]"):
                for part in line[len("[STATS]") :].strip().split():
                    if "=" in part:
                        k, v = part.split("=", 1)
                        if v.isdigit():
                            if k == "requests" and int(v) > self.requests_processed:
                                self.requests_processed = int(v)
                            elif k == "clients":
                                self.active_clients = int(v)
                            elif k == "threads":
                                self.active_threads = int(v)
                return

            if line.startswith("[SYSTEM]"):
                self.log_lines.append(line)
                if "Started Successfully" in line:
                    self.is_online = True
                elif "Server Stopped" in line:
                    self.is_online = False
                return

            self.log_lines.append(line)

    def _stdout_reader(self, proc: subprocess.Popen) -> None:
        try:
            assert proc.stdout is not None
            for line in iter(proc.stdout.readline, ""):
                if not line:
                    break
                self._process_line(line)
        except Exception:
            pass
        finally:
            try:
                if proc.stdout:
                    proc.stdout.close()
            except Exception:
                pass
            with self.lock:
                if self.proc is proc:
                    self.proc = None
                    self.is_online = False
                    self.log_lines.append("[SYSTEM] Server Stopped")

    def start(self) -> Dict:
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                return {"ok": True, "message": "Server already running"}

        binary = self._find_binary()
        if not os.path.isfile(binary):
            res = subprocess.run(["make"], cwd=self.base_dir, capture_output=True, text=True)
            if res.returncode != 0:
                return {"ok": False, "message": f"Build failed: {res.stderr}"}

        self._process_line(f"[SYSTEM] Starting Server on port {self.port}...")
        proc = subprocess.Popen(
            [binary, "-p", str(self.port), "-t", str(self.threads)],
            cwd=self.base_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        with self.lock:
            self.proc = proc
            self.is_online = True
        threading.Thread(target=self._stdout_reader, args=(proc,), daemon=True).start()
        return {"ok": True, "message": f"Server starting on port {self.port}"}

    def stop(self) -> Dict:
        with self.lock:
            proc = self.proc
        if proc is not None and proc.poll() is None:
            self._process_line("[SYSTEM] Stopping Server...")
            try:
                proc.send_signal(signal.SIGINT)
                proc.wait(timeout=2.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        with self.lock:
            self.proc = None
            self.is_online = False
        return {"ok": True, "message": "Server stopped"}

    def clear(self) -> Dict:
        with self.lock:
            self.client_lines.clear()
            self.thread_lines.clear()
            self.log_lines.clear()
        return {"ok": True}

    def run_traffic(self, clients: int = 10, requests: int = 30) -> Dict:
        with self.lock:
            if self.sim_running:
                return {"ok": False, "message": "Traffic test already running"}
            if not (self.proc is not None and self.proc.poll() is None) and not self._port_open():
                return {"ok": False, "message": "Start the server first"}
            self.sim_running = True

        def _worker() -> None:
            try:
                sim = ClientSimulator(
                    host="127.0.0.1",
                    port=self.port,
                    num_clients=max(1, min(clients, 50)),
                    num_requests=max(1, min(requests, 200)),
                    delay=0.05,
                    mode="http",
                    topics=SLIDE_TOPICS,
                    verbose=False,
                )
                res = sim.run()
                with self.lock:
                    self.last_sim_result = res
            finally:
                with self.lock:
                    self.sim_running = False

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "message": f"Dispatched {requests} requests across {clients} threads"}

    def snapshot(self) -> Dict:
        with self.lock:
            online = (self.proc is not None and self.proc.poll() is None) or self._port_open()
            self.is_online = online
            return {
                "online": online,
                "port": self.port,
                "threads": self.threads,
                "active_clients": self.active_clients if online else 0,
                "active_threads": self.threads if online else 0,
                "requests_processed": self.requests_processed,
                "client_activity": list(self.client_lines),
                "thread_monitor": list(self.thread_lines),
                "server_logs": list(self.log_lines),
                "sim_running": self.sim_running,
                "last_sim_result": self.last_sim_result,
                "topics": SLIDE_TOPICS,
            }


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Multithreaded Web Server Monitoring Dashboard</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: #111828;
      color: #ffffff;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      padding: 16px;
      min-height: 100vh;
    }
    .wrap { max-width: 1280px; margin: 0 auto; display: flex; flex-direction: column; gap: 12px; }
    h1 {
      text-align: center;
      color: #24c45a;
      font-size: 22px;
      letter-spacing: 0.6px;
      padding: 6px 0;
    }
    .grid-top {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }
    .card {
      background: #111828;
      border: 1px solid #334155;
      border-radius: 6px;
      padding: 12px 14px;
    }
    .card-title {
      font-size: 13px;
      font-weight: 700;
      color: #e2e8f0;
      margin-bottom: 10px;
      border-bottom: 1px solid #1e293b;
      padding-bottom: 6px;
    }
    .status-row { display: flex; align-items: center; gap: 10px; padding: 10px 0; justify-content: center; }
    .dot { width: 16px; height: 16px; border-radius: 50%; background: #ef4444; }
    .dot.on { background: #22c55e; box-shadow: 0 0 10px #22c55e88; }
    .status-text { font-size: 16px; font-weight: 700; color: #ef4444; }
    .status-text.on { color: #22c55e; }
    .stats-list { font-family: Consolas, monospace; font-size: 13.5px; color: #38bdf8; display: flex; flex-direction: column; gap: 6px; }
    .btn-row { display: flex; flex-wrap: wrap; gap: 8px; }
    button {
      border: none;
      border-radius: 4px;
      padding: 8px 12px;
      font-weight: 700;
      font-size: 12px;
      cursor: pointer;
      color: #fff;
    }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn-start { background: #26b34e; }
    .btn-stop { background: #dc2626; }
    .btn-clear { background: #2563eb; }
    .btn-sim { background: #7c3aed; }
    .btn-query { background: #0284c7; }
    .mid-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    pre {
      background: #080e1a;
      border: 1px solid #1e293b;
      border-radius: 4px;
      padding: 10px;
      height: 250px;
      overflow-y: auto;
      font-family: Consolas, monospace;
      font-size: 12.5px;
      line-height: 1.45;
      white-space: pre-wrap;
      word-break: break-word;
    }
    #client-pane { color: #2ecc71; }
    #thread-pane { color: #f59e0b; }
    #log-pane { background: #040810; color: #22c55e; height: 170px; }
    .topic-bar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    select {
      background: #080e1a;
      color: #fff;
      border: 1px solid #334155;
      border-radius: 4px;
      padding: 7px 10px;
      font-size: 13px;
    }
    #topic-resp {
      height: 150px;
      color: #cbd5e1;
      margin-top: 8px;
    }
    .sim-summary { margin-top: 8px; font-size: 12px; color: #94a3b8; font-family: Consolas, monospace; }
    @media (max-width: 900px) {
      .grid-top, .mid-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>MULTITHREADED WEB SERVER MONITORING DASHBOARD</h1>

    <div class="grid-top">
      <div class="card">
        <div class="card-title">Server Status (Port <span id="srv-port">9000</span>)</div>
        <div class="status-row">
          <span id="status-dot" class="dot"></span>
          <span id="status-label" class="status-text">SERVER OFFLINE</span>
        </div>
      </div>

      <div class="card">
        <div class="card-title">Statistics</div>
        <div class="stats-list">
          <div id="stat-clients">Active Clients : 0</div>
          <div id="stat-threads">Thread Pool Size : 8</div>
          <div id="stat-reqs">Requests Processed : 0</div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">Controls</div>
        <div class="btn-row">
          <button id="btn-start" class="btn-start" onclick="act('start')">START SERVER</button>
          <button id="btn-stop" class="btn-stop" onclick="act('stop')">STOP SERVER</button>
          <button class="btn-clear" onclick="act('clear')">CLEAR LOGS</button>
          <button id="btn-sim" class="btn-sim" onclick="act('simulate')">SEND 30 TEST REQUESTS</button>
        </div>
        <div id="sim-summary" class="sim-summary">Ready</div>
      </div>
    </div>

    <div class="mid-grid">
      <div class="card">
        <div class="card-title">Client Activity</div>
        <pre id="client-pane"></pre>
      </div>
      <div class="card">
        <div class="card-title">Thread Monitor</div>
        <pre id="thread-pane"></pre>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Server Logs</div>
      <pre id="log-pane"></pre>
    </div>

    <div class="card">
      <div class="card-title">Live Request Tester (HTTP GET to C Server)</div>
      <div class="topic-bar">
        <select id="topic-select"></select>
        <button class="btn-query" onclick="sendSingleQuery()">SEND REQUEST</button>
      </div>
      <pre id="topic-resp">Select a topic and click SEND REQUEST to test port 9000 live.</pre>
    </div>
  </div>

  <script>
    let topicsLoaded = false;

    function updatePane(id, lines) {
      const el = document.getElementById(id);
      const next = (lines || []).join('\n');
      if (el.textContent !== next) {
        const atBottom = el.scrollHeight - el.scrollTop <= el.clientHeight + 24;
        el.textContent = next;
        if (atBottom) el.scrollTop = el.scrollHeight;
      }
    }

    async function refresh() {
      try {
        const res = await fetch('/api/state');
        const s = await res.json();
        document.getElementById('srv-port').textContent = s.port;
        const dot = document.getElementById('status-dot');
        const lbl = document.getElementById('status-label');
        dot.className = s.online ? 'dot on' : 'dot';
        lbl.className = s.online ? 'status-text on' : 'status-text';
        lbl.textContent = s.online ? 'SERVER ONLINE' : 'SERVER OFFLINE';
        document.getElementById('btn-start').disabled = s.online;
        document.getElementById('btn-stop').disabled = !s.online;
        document.getElementById('btn-sim').disabled = !s.online || s.sim_running;

        document.getElementById('stat-clients').textContent = `Active Clients : ${s.active_clients}`;
        document.getElementById('stat-threads').textContent = `Thread Pool Size : ${s.threads}`;
        document.getElementById('stat-reqs').textContent = `Requests Processed : ${s.requests_processed}`;

        updatePane('client-pane', s.client_activity);
        updatePane('thread-pane', s.thread_monitor);
        updatePane('log-pane', s.server_logs);

        if (s.sim_running) {
          document.getElementById('sim-summary').textContent = 'Running 10 concurrent threads...';
        } else if (s.last_sim_result) {
          const r = s.last_sim_result;
          document.getElementById('sim-summary').textContent =
            `Last test: ${r.total_success}/${r.total_sent} OK | ${r.requests_per_sec.toFixed(1)} req/s | ${r.avg_latency_ms.toFixed(1)} ms avg`;
        }

        if (!topicsLoaded && Array.isArray(s.topics)) {
          const sel = document.getElementById('topic-select');
          s.topics.forEach(t => {
            const opt = document.createElement('option');
            opt.value = t;
            opt.textContent = t;
            sel.appendChild(opt);
          });
          topicsLoaded = true;
        }
      } catch (e) {}
    }

    async function act(action) {
      await fetch(`/api/${action}`, { method: 'POST' });
      setTimeout(refresh, 150);
    }

    async function sendSingleQuery() {
      const topic = document.getElementById('topic-select').value;
      const res = await fetch(`/api/query?topic=${encodeURIComponent(topic)}`);
      const data = await res.json();
      document.getElementById('topic-resp').textContent = data.response || data.error || '';
      setTimeout(refresh, 150);
    }

    refresh();
    setInterval(refresh, 450);
  </script>
</body>
</html>
"""


def make_handler(ctrl: ServerController):
    class DashboardHandler(http.server.BaseHTTPRequestHandler):
        def _send_json(self, payload: Dict, code: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_HEAD(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                return
            if parsed.path == "/api/state":
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/state":
                self._send_json(ctrl.snapshot())
                return

            if parsed.path == "/api/query":
                qs = urllib.parse.parse_qs(parsed.query)
                topic = (qs.get("topic") or ["Operating system"])[0]
                try:
                    req_path = "/" + urllib.parse.quote(topic)
                    with socket.create_connection(("127.0.0.1", ctrl.port), timeout=5.0) as s:
                        s.sendall(
                            f"GET {req_path} HTTP/1.1\r\nHost: 127.0.0.1:{ctrl.port}\r\nConnection: close\r\n\r\n".encode(
                                "utf-8"
                            )
                        )
                        chunks = []
                        while True:
                            buf = s.recv(4096)
                            if not buf:
                                break
                            chunks.append(buf)
                    raw = b"".join(chunks).decode("utf-8", errors="replace")
                    body = raw.split("\r\n\r\n", 1)[1] if "\r\n\r\n" in raw else raw
                    self._send_json({"ok": True, "response": body})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, code=502)
                return

            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path == "/api/start":
                self._send_json(ctrl.start())
            elif self.path == "/api/stop":
                self._send_json(ctrl.stop())
            elif self.path == "/api/clear":
                self._send_json(ctrl.clear())
            elif self.path == "/api/simulate":
                self._send_json(ctrl.run_traffic(clients=10, requests=30))
            else:
                self._send_json({"ok": False, "error": "Not found"}, code=404)

        def log_message(self, format: str, *args) -> None:
            return

    return DashboardHandler


def main() -> None:
    default_web_port = int(os.environ.get("PORT", "9001"))
    parser = argparse.ArgumentParser(description="Browser Monitoring Dashboard for Multithreaded C Server")
    parser.add_argument("-p", "--port", type=int, default=9000, help="C server TCP/HTTP port (default: 9000)")
    parser.add_argument("-w", "--web-port", type=int, default=default_web_port, help="Dashboard HTTP port (default: $PORT or 9001)")
    parser.add_argument("-t", "--threads", type=int, default=8, help="C server worker thread count (default: 8)")
    parser.add_argument("--auto-start", action="store_true", help="Automatically start C server on launch")
    args = parser.parse_args()

    ctrl = ServerController(port=args.port, threads=args.threads)
    httpd = http.server.ThreadingHTTPServer(("0.0.0.0", args.web_port), make_handler(ctrl))

    def shutdown_handler(signum, frame):
        ctrl.stop()
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)

    if args.auto_start:
        ctrl.start()

    print(f"Web monitoring dashboard listening on http://0.0.0.0:{args.web_port} (C server port {args.port})", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
