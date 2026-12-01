#!/usr/bin/env python3
"""
dashboard.py - Multithreaded Web Server Monitoring Dashboard

Tkinter GUI dashboard faithfully matching slides 11, 18, and 19:
- Header: 'MULTITHREADED WEB SERVER MONITORING DASHBOARD'
- Status indicators: 'SERVER ONLINE' (green) / 'SERVER OFFLINE' (red)
- Statistics: 'Active Clients : Live', 'Threads Running : Active', 'Requests Processed : <count>'
- Controls: [START SERVER], [STOP SERVER], [CLEAR LOGS]
- Three dynamic view panes:
  * 'Client Activity' pane showing incoming requests (e.g. 'Client Request -> Operating system')
  * 'Thread Monitor' pane showing worker thread processing (e.g. 'Thread <ID> -> Processed Request')
  * 'Server Logs' pane showing timestamped system logs (e.g. '[SYSTEM] Server Started Successfully')
- Live synchronization with C server process stdout and server_events.log.
"""

import os
import sys
import time
import json
import signal
import queue
import socket
import select
import threading
import subprocess
import argparse
try:
    import tkinter as tk
    from tkinter import ttk, messagebox
except ModuleNotFoundError:
    # Auto-fallback to local .venv or miniconda python which includes Tkinter
    candidate_pythons = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "python"),
        "/home/sabo/miniconda3/bin/python3",
    ]
    for py in candidate_pythons:
        if os.path.isfile(py) and py != sys.executable:
            os.execv(py, [py] + sys.argv)
    raise
from typing import Optional, List


# Color Scheme matching Slide 18/19
BG_COLOR = "#111828"           # Dark navy background
PANEL_BG = "#080e1a"           # Text widget background for Client/Thread panes
LOG_BG = "#040810"             # Text widget background for Server Logs pane
BORDER_COLOR = "#334155"       # Frame border highlight
FG_WHITE = "#ffffff"           # White text
FG_HEADER = "#24c45a"          # Green header text
FG_ONLINE = "#22c55e"          # Online status green
FG_OFFLINE = "#ef4444"         # Offline status red
FG_STATS = "#38bdf8"           # Cyan / sky blue statistics text
FG_CLIENT = "#2ecc71"          # Green text for Client Activity
FG_THREAD = "#f59e0b"          # Amber / gold text for Thread Monitor
FG_LOG = "#22c55e"             # Green text for Server Logs

# Button Colors
BTN_START_BG = "#26b34e"       # Green
BTN_START_ACTIVE = "#16a34a"
BTN_STOP_BG = "#dc2626"        # Red
BTN_STOP_ACTIVE = "#b91c1c"
BTN_CLEAR_BG = "#2563eb"       # Blue
BTN_CLEAR_ACTIVE = "#1d4ed8"


class ServerDashboard:
    def __init__(self, root: tk.Tk, port: int = 8080, auto_start: bool = False, server_bin: Optional[str] = None):
        self.root = root
        self.port = port
        self.auto_start = auto_start
        self.server_bin = server_bin or self._find_server_binary()

        # State Variables
        self.is_online = False
        self.server_process: Optional[subprocess.Popen] = None
        self.requests_processed = 0
        self.active_clients = 0
        self.active_threads = 0

        # Concurrency & Event Queues
        self.msg_queue: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()
        self.stdout_thread: Optional[threading.Thread] = None
        self.logfile_thread: Optional[threading.Thread] = None
        self.log_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server_events.log")
        self.last_log_pos = 0

        # Configure Main Window
        self.root.title("Multithreaded Web Server Monitoring Dashboard")
        self.root.geometry("1100x720")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG_COLOR)

        # Build UI Components
        self._setup_styles()
        self._create_widgets()

        # Handle window close gracefully
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # Start periodic queue polling
        self.root.after(50, self._process_queue)

        # Start log file follower thread (for external or attached server events)
        self._start_logfile_listener()

        # Initial offline state
        self._update_status(False)

        # Check if server is already running externally on this port
        if self._is_server_port_open(self.port):
            self._update_status(True)
            self._append_log(f"[SYSTEM] Detected running server on port {self.port}")

        if self.auto_start and not self.is_online:
            self.root.after(200, self.start_server)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Dark.TFrame", background=BG_COLOR)
        style.configure("Dark.TLabelframe", background=BG_COLOR, foreground=FG_WHITE, bordercolor=BORDER_COLOR)
        style.configure("Dark.TLabelframe.Label", background=BG_COLOR, foreground=FG_WHITE, font=("Helvetica", 10, "bold"))

    def _create_widgets(self):
        # Main container with padding
        main_frame = tk.Frame(self.root, bg=BG_COLOR, padx=12, pady=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # -------------------------------------------------------------
        # 1. Header Title
        # -------------------------------------------------------------
        title_label = tk.Label(
            main_frame,
            text="MULTITHREADED WEB SERVER MONITORING DASHBOARD",
            font=("Segoe UI", 16, "bold"),
            fg=FG_HEADER,
            bg=BG_COLOR,
            pady=8
        )
        title_label.pack(fill=tk.X, side=tk.TOP)

        # -------------------------------------------------------------
        # 2. Upper Control & Status Section (Status, Stats, Controls)
        # -------------------------------------------------------------
        top_frame = tk.Frame(main_frame, bg=BG_COLOR)
        top_frame.pack(fill=tk.X, pady=(4, 10))

        # 2.1 Server Status Box
        self.status_lf = tk.LabelFrame(
            top_frame,
            text="Server Status",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BG_COLOR,
            bd=1,
            relief="groove",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            padx=15,
            pady=15
        )
        self.status_lf.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        status_inner = tk.Frame(self.status_lf, bg=BG_COLOR)
        status_inner.pack(expand=True)

        # Canvas for indicator dot
        self.status_canvas = tk.Canvas(status_inner, width=24, height=24, bg=BG_COLOR, highlightthickness=0)
        self.status_canvas.pack(side=tk.LEFT, padx=(0, 8))
        self.status_dot = self.status_canvas.create_oval(4, 4, 20, 20, fill=FG_OFFLINE, outline="")

        # Status text
        self.status_text_label = tk.Label(
            status_inner,
            text="SERVER OFFLINE",
            font=("Helvetica", 13, "bold"),
            fg=FG_OFFLINE,
            bg=BG_COLOR
        )
        self.status_text_label.pack(side=tk.LEFT)

        # 2.2 Statistics Box
        self.stats_lf = tk.LabelFrame(
            top_frame,
            text="Statistics",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BG_COLOR,
            bd=1,
            relief="groove",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            padx=15,
            pady=8
        )
        self.stats_lf.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8)

        stats_inner = tk.Frame(self.stats_lf, bg=BG_COLOR)
        stats_inner.pack(fill=tk.BOTH, expand=True)

        self.stats_clients_label = tk.Label(
            stats_inner,
            text="Active Clients : Live",
            font=("Consolas", 11, "bold"),
            fg=FG_STATS,
            bg=BG_COLOR,
            anchor="w"
        )
        self.stats_clients_label.pack(fill=tk.X, pady=2)

        self.stats_threads_label = tk.Label(
            stats_inner,
            text="Threads Running : Active",
            font=("Consolas", 11, "bold"),
            fg=FG_STATS,
            bg=BG_COLOR,
            anchor="w"
        )
        self.stats_threads_label.pack(fill=tk.X, pady=2)

        self.stats_req_label = tk.Label(
            stats_inner,
            text="Requests Processed : 0",
            font=("Consolas", 11, "bold"),
            fg=FG_STATS,
            bg=BG_COLOR,
            anchor="w"
        )
        self.stats_req_label.pack(fill=tk.X, pady=2)

        # 2.3 Controls Box
        self.controls_lf = tk.LabelFrame(
            top_frame,
            text="Controls",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BG_COLOR,
            bd=1,
            relief="groove",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            padx=15,
            pady=8
        )
        self.controls_lf.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))

        controls_inner = tk.Frame(self.controls_lf, bg=BG_COLOR)
        controls_inner.pack(fill=tk.BOTH, expand=True)

        self.btn_start = tk.Button(
            controls_inner,
            text="START SERVER",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BTN_START_BG,
            activeforeground=FG_WHITE,
            activebackground=BTN_START_ACTIVE,
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self.start_server,
            height=1
        )
        self.btn_start.pack(fill=tk.X, pady=3)

        self.btn_stop = tk.Button(
            controls_inner,
            text="STOP SERVER",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BTN_STOP_BG,
            activeforeground=FG_WHITE,
            activebackground=BTN_STOP_ACTIVE,
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self.stop_server,
            height=1
        )
        self.btn_stop.pack(fill=tk.X, pady=3)

        self.btn_clear = tk.Button(
            controls_inner,
            text="CLEAR LOGS",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BTN_CLEAR_BG,
            activeforeground=FG_WHITE,
            activebackground=BTN_CLEAR_ACTIVE,
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self.clear_logs,
            height=1
        )
        self.btn_clear.pack(fill=tk.X, pady=3)

        # -------------------------------------------------------------
        # 3. Middle Dynamic Panes: Client Activity & Thread Monitor
        # -------------------------------------------------------------
        middle_frame = tk.Frame(main_frame, bg=BG_COLOR)
        middle_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        # 3.1 Client Activity Pane (Left)
        client_lf = tk.LabelFrame(
            middle_frame,
            text="Client Activity",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BG_COLOR,
            bd=1,
            relief="groove",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR
        )
        client_lf.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 4))

        client_text_frame = tk.Frame(client_lf, bg=PANEL_BG)
        client_text_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.client_scroll = tk.Scrollbar(client_text_frame)
        self.client_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.client_text = tk.Text(
            client_text_frame,
            bg=PANEL_BG,
            fg=FG_CLIENT,
            insertbackground=FG_CLIENT,
            font=("Consolas", 10),
            yscrollcommand=self.client_scroll.set,
            bd=0,
            highlightthickness=0,
            wrap=tk.WORD,
            height=14
        )
        self.client_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.client_scroll.config(command=self.client_text.yview)

        # 3.2 Thread Monitor Pane (Right)
        thread_lf = tk.LabelFrame(
            middle_frame,
            text="Thread Monitor",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BG_COLOR,
            bd=1,
            relief="groove",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR
        )
        thread_lf.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(4, 0))

        thread_text_frame = tk.Frame(thread_lf, bg=PANEL_BG)
        thread_text_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.thread_scroll = tk.Scrollbar(thread_text_frame)
        self.thread_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.thread_text = tk.Text(
            thread_text_frame,
            bg=PANEL_BG,
            fg=FG_THREAD,
            insertbackground=FG_THREAD,
            font=("Consolas", 10),
            yscrollcommand=self.thread_scroll.set,
            bd=0,
            highlightthickness=0,
            wrap=tk.WORD,
            height=14
        )
        self.thread_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.thread_scroll.config(command=self.thread_text.yview)

        # -------------------------------------------------------------
        # 4. Bottom Server Logs Pane
        # -------------------------------------------------------------
        logs_lf = tk.LabelFrame(
            main_frame,
            text="Server Logs",
            font=("Helvetica", 10, "bold"),
            fg=FG_WHITE,
            bg=BG_COLOR,
            bd=1,
            relief="groove",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR
        )
        logs_lf.pack(fill=tk.BOTH, expand=True)

        logs_text_frame = tk.Frame(logs_lf, bg=LOG_BG)
        logs_text_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.logs_scroll = tk.Scrollbar(logs_text_frame)
        self.logs_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.logs_text = tk.Text(
            logs_text_frame,
            bg=LOG_BG,
            fg=FG_LOG,
            insertbackground=FG_LOG,
            font=("Consolas", 10),
            yscrollcommand=self.logs_scroll.set,
            bd=0,
            highlightthickness=0,
            wrap=tk.WORD,
            height=7
        )
        self.logs_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.logs_scroll.config(command=self.logs_text.yview)

    # -----------------------------------------------------------------
    # Helper & Status Methods
    # -----------------------------------------------------------------
    def _find_server_binary(self) -> str:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(base_dir, "server"),
            os.path.join(base_dir, "src", "server"),
            os.path.join(base_dir, "..", "server"),
        ]
        for path in candidates:
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
        return os.path.join(base_dir, "server")

    def _is_server_port_open(self, port: int) -> bool:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.2)
        try:
            s.connect(("127.0.0.1", port))
            s.close()
            return True
        except (socket.error, ConnectionRefusedError, OSError):
            return False

    def _update_status(self, online: bool):
        self.is_online = online
        if online:
            self.status_canvas.itemconfig(self.status_dot, fill=FG_ONLINE)
            self.status_text_label.config(text="SERVER ONLINE", fg=FG_ONLINE)
            self.btn_start.config(state=tk.DISABLED, bg="#4b5563")
            self.btn_stop.config(state=tk.NORMAL, bg=BTN_STOP_BG)
        else:
            self.status_canvas.itemconfig(self.status_dot, fill=FG_OFFLINE)
            self.status_text_label.config(text="SERVER OFFLINE", fg=FG_OFFLINE)
            self.btn_start.config(state=tk.NORMAL, bg=BTN_START_BG)
            self.btn_stop.config(state=tk.DISABLED, bg="#4b5563")

    def _append_client(self, text: str):
        self.client_text.insert(tk.END, text.strip() + "\n")
        self.client_text.see(tk.END)

    def _append_thread(self, text: str):
        self.thread_text.insert(tk.END, text.strip() + "\n")
        self.thread_text.see(tk.END)

    def _append_log(self, text: str):
        self.logs_text.insert(tk.END, text.strip() + "\n")
        self.logs_text.see(tk.END)

    # -----------------------------------------------------------------
    # Telemetry Line Parsing
    # -----------------------------------------------------------------
    def process_line(self, line: str):
        line = line.strip()
        if not line:
            return

        # Handle JSON formatted events if any
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
                ev = data.get("event")
                if ev == "request_processed":
                    tid = data.get("thread_id")
                    if tid:
                        self._append_thread(f"Thread {tid} -> Processed Request")
                    tot = data.get("total_requests")
                    if tot is not None and tot > self.requests_processed:
                        self.requests_processed = tot
                        self.stats_req_label.config(text=f"Requests Processed : {self.requests_processed}")
                return
            except json.JSONDecodeError:
                pass

        # Handle presentation format: Client Request -> <topic>
        if line.startswith("Client Request ->"):
            self._append_client(line)
            # Increment request counter if not updated by stats
            self.requests_processed += 1
            self.stats_req_label.config(text=f"Requests Processed : {self.requests_processed}")
            return

        # Handle presentation format: Thread <id> -> Processed Request
        if line.startswith("Thread ") and "->" in line:
            self._append_thread(line)
            return

        # Handle [STATS] telemetry: [STATS] clients=%d threads=%d requests=%lu
        if line.startswith("[STATS]"):
            parts = line[len("[STATS]"):].strip().split()
            for part in parts:
                if "=" in part:
                    k, v = part.split("=", 1)
                    if k == "requests" and v.isdigit():
                        req_num = int(v)
                        if req_num > self.requests_processed:
                            self.requests_processed = req_num
                            self.stats_req_label.config(text=f"Requests Processed : {self.requests_processed}")
                    elif k == "clients" and v.isdigit():
                        self.active_clients = int(v)
                    elif k == "threads" and v.isdigit():
                        self.active_threads = int(v)
            return

        # Handle [REQUEST] tag -> route to Server Logs
        if line.startswith("[REQUEST]"):
            self._append_log(line)
            return

        # Handle [THREAD] tag -> route to Server Logs
        if line.startswith("[THREAD]"):
            self._append_log(line)
            return

        # Handle [SYSTEM] tag -> route to Server Logs & update status
        if line.startswith("[SYSTEM]"):
            self._append_log(line)
            if "Started Successfully" in line:
                self._update_status(True)
            elif "Server Stopped" in line:
                self._update_status(False)
            return

        # Handle [CLIENT_CONNECTED]
        if line.startswith("[CLIENT_CONNECTED]"):
            self._append_log(line)
            return

        # Default fallback for other logs
        self._append_log(line)

    def _process_queue(self):
        """Processes messages queued from background stdout/log threads."""
        try:
            while not self.msg_queue.empty():
                line = self.msg_queue.get_nowait()
                self.process_line(line)
        except Exception as e:
            print(f"[!] Error processing queue message: {e}", file=sys.stderr)
        finally:
            if not self.stop_event.is_set():
                self.root.after(50, self._process_queue)

    # -----------------------------------------------------------------
    # Background Log Listeners
    # -----------------------------------------------------------------
    def _start_logfile_listener(self):
        """Watches server_events.log for appended lines if server runs externally."""
        def follower():
            while not self.stop_event.is_set():
                try:
                    if os.path.exists(self.log_file_path):
                        # Only follow file if we did not spawn the server or server is external
                        if self.server_process is None and self.is_online:
                            with open(self.log_file_path, "r", encoding="utf-8", errors="replace") as f:
                                f.seek(self.last_log_pos)
                                lines = f.readlines()
                                self.last_log_pos = f.tell()
                                for line in lines:
                                    self.msg_queue.put(line)
                except Exception:
                    pass
                time.sleep(0.1)

        self.logfile_thread = threading.Thread(target=follower, daemon=True)
        self.logfile_thread.start()

    def _stdout_reader(self, proc: subprocess.Popen):
        """Continuously reads server process stdout pipe."""
        try:
            for line in iter(proc.stdout.readline, ""):
                if self.stop_event.is_set() or not line:
                    break
                self.msg_queue.put(line)
        except Exception:
            pass
        finally:
            try:
                proc.stdout.close()
            except Exception:
                pass
            self.msg_queue.put("[SYSTEM] Server Stopped")

    # -----------------------------------------------------------------
    # Button Actions
    # -----------------------------------------------------------------
    def start_server(self):
        if self.is_online and self.server_process and self.server_process.poll() is None:
            messagebox.showinfo("Server Running", "Server is already running.")
            return

        # Ensure server binary exists, compile if needed
        if not os.path.isfile(self.server_bin) or not os.access(self.server_bin, os.X_OK):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self._append_log("[SYSTEM] Compiling server with 'make'...")
            res = subprocess.run(["make", "-C", base_dir], capture_output=True, text=True)
            if res.returncode != 0:
                self._append_log(f"[SYSTEM] ERROR: Failed to compile server:\n{res.stderr}")
                messagebox.showerror("Build Error", f"Failed to compile server:\n{res.stderr}")
                return
            self.server_bin = self._find_server_binary()

        try:
            cmd = [self.server_bin, "-p", str(self.port)]
            self._append_log("[SYSTEM] Starting Server...")
            self.server_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
                cwd=os.path.dirname(os.path.abspath(__file__))
            )
            self._update_status(True)

            # Start stdout reader thread
            self.stdout_thread = threading.Thread(target=self._stdout_reader, args=(self.server_process,), daemon=True)
            self.stdout_thread.start()

        except Exception as e:
            self._append_log(f"[SYSTEM] ERROR starting server: {e}")
            messagebox.showerror("Execution Error", f"Failed to start server:\n{e}")

    def stop_server(self):
        if self.server_process and self.server_process.poll() is None:
            self._append_log("[SYSTEM] Stopping Server...")
            try:
                self.server_process.send_signal(signal.SIGINT)
                try:
                    self.server_process.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    self.server_process.terminate()
                    self.server_process.wait(timeout=1.0)
            except Exception as e:
                try:
                    self.server_process.kill()
                except Exception:
                    pass
            self.server_process = None

        self._update_status(False)

    def clear_logs(self):
        """Clears all three dynamic panes matching Slide 19."""
        self.client_text.delete("1.0", tk.END)
        self.thread_text.delete("1.0", tk.END)
        self.logs_text.delete("1.0", tk.END)

    def on_close(self):
        """Clean shutdown when user closes the GUI window."""
        self.stop_event.set()
        if self.server_process and self.server_process.poll() is None:
            try:
                self.server_process.send_signal(signal.SIGINT)
                self.server_process.wait(timeout=1.5)
            except Exception:
                try:
                    self.server_process.kill()
                except Exception:
                    pass
        self.root.destroy()


def run_headless_test() -> bool:
    """Headless self-test to verify GUI creation, widget binding, and line processing."""
    print("[*] Running headless self-test for dashboard...")
    root = tk.Tk()
    root.withdraw()
    dashboard = ServerDashboard(root, port=8099, auto_start=False)

    # Test line processing for Client Activity
    test_client_line = "Client Request -> Operating system"
    dashboard.process_line(test_client_line)
    client_content = dashboard.client_text.get("1.0", tk.END).strip()
    assert "Operating system" in client_content, "Client Activity failed"

    # Test line processing for Thread Monitor
    test_thread_line = "Thread 136022128064192 -> Processed Request"
    dashboard.process_line(test_thread_line)
    thread_content = dashboard.thread_text.get("1.0", tk.END).strip()
    assert "136022128064192" in thread_content, "Thread Monitor failed"

    # Test line processing for Server Logs
    test_log_line = "[SYSTEM] Server Started Successfully"
    dashboard.process_line(test_log_line)
    log_content = dashboard.logs_text.get("1.0", tk.END).strip()
    assert "Server Started Successfully" in log_content, "Server Logs failed"

    # Test requests processed counter
    assert dashboard.requests_processed >= 1, "Requests counter failed"

    # Test clear logs
    dashboard.clear_logs()
    assert dashboard.client_text.get("1.0", tk.END).strip() == ""
    assert dashboard.thread_text.get("1.0", tk.END).strip() == ""
    assert dashboard.logs_text.get("1.0", tk.END).strip() == ""

    # Test status change
    dashboard._update_status(True)
    assert dashboard.is_online is True
    dashboard._update_status(False)
    assert dashboard.is_online is False

    root.destroy()
    print("[+] Headless self-test PASSED successfully!")
    return True


def main():
    parser = argparse.ArgumentParser(description="Multithreaded Web Server Monitoring Dashboard")
    parser.add_argument("-p", "--port", type=int, default=8080, help="Server port (default: 8080)")
    parser.add_argument("--auto-start", action="store_true", help="Auto start server on launch")
    parser.add_argument("--test", action="store_true", help="Run self-test and exit")
    args = parser.parse_args()

    if args.test:
        success = run_headless_test()
        sys.exit(0 if success else 1)

    root = tk.Tk()
    app = ServerDashboard(root, port=args.port, auto_start=args.auto_start)
    root.mainloop()


if __name__ == "__main__":
    main()
