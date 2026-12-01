#!/usr/bin/env python3
"""
test_dashboard_integration.py - Automated End-to-End GUI & Server Integration Test
"""

import os
import sys
import time
import socket
import threading
import tkinter as tk
from dashboard import ServerDashboard
from client_simulator import ClientSimulator, SLIDE_TOPICS

def run_integration_test(port=8090):
    print(f"=== Starting End-to-End Dashboard & Server Integration Test on Port {port} ===")
    root = tk.Tk()
    root.withdraw()  # keep offscreen

    # Ensure no lingering server on test port
    app = ServerDashboard(root, port=port, auto_start=False)

    print("[Step 1] Initial State Verification")
    assert not app.is_online, "Expected initial state to be offline"
    assert app.status_text_label.cget("text") == "SERVER OFFLINE"
    print("  ✓ Server is initially offline")

    print("[Step 2] Trigger Start Server via Dashboard Controller")
    app.start_server()
    
    # Process Tk events to let server start up and pipes connect
    for _ in range(30):
        root.update()
        time.sleep(0.05)
        if app.is_online and app.server_process is not None:
            break

    assert app.is_online, "Dashboard failed to detect online server status"
    assert app.server_process is not None and app.server_process.poll() is None, "Server process is not running"
    assert app.status_text_label.cget("text") == "SERVER ONLINE"
    print(f"  ✓ Server successfully started (PID: {app.server_process.pid})")
    print("  ✓ Status indicator updated to 'SERVER ONLINE'")

    print("[Step 3] Run Client Simulator against Server")
    sim = ClientSimulator(
        host="127.0.0.1",
        port=port,
        num_clients=6,
        num_requests=12,
        delay=0.05,
        mode="text",
        topics=SLIDE_TOPICS,
        verbose=False,
    )
    res = sim.run()
    assert res["total_success"] == 12, f"Expected 12 successful requests, got {res['total_success']}"
    assert res["total_failed"] == 0, f"Expected 0 failed requests, got {res['total_failed']}"
    print(f"  ✓ Client simulator sent {res['total_sent']} requests with 100% success")

    # Process pending queue events in Tkinter loop
    for _ in range(40):
        root.update()
        time.sleep(0.05)

    print("[Step 4] Verify UI Dynamic View Panes")
    client_content = app.client_text.get("1.0", tk.END).strip()
    thread_content = app.thread_text.get("1.0", tk.END).strip()
    logs_content = app.logs_text.get("1.0", tk.END).strip()

    print(f"  - Client Activity lines count: {len(client_content.splitlines())}")
    print(f"  - Thread Monitor lines count:  {len(thread_content.splitlines())}")
    print(f"  - Server Logs lines count:     {len(logs_content.splitlines())}")
    print(f"  - Requests Processed Counter:  {app.requests_processed}")

    assert "Client Request -> Operating system" in client_content, "Missing 'Operating system' in Client Activity"
    assert "Thread " in thread_content and "Processed Request" in thread_content, "Missing thread processing in Thread Monitor"
    assert "[SYSTEM] Server Started Successfully" in logs_content, "Missing startup log in Server Logs"
    assert app.requests_processed >= 12, f"Expected requests_processed >= 12, got {app.requests_processed}"
    print("  ✓ Client Activity pane displays incoming client requests")
    print("  ✓ Thread Monitor pane displays thread processing events")
    print("  ✓ Server Logs pane displays system logs")
    print("  ✓ Statistics counter updated accurately")

    print("[Step 5] Trigger Stop Server via Dashboard Controller")
    app.stop_server()
    for _ in range(30):
        root.update()
        time.sleep(0.05)
        if not app.is_online:
            break

    assert not app.is_online, "Dashboard did not transition to offline state"
    assert app.status_text_label.cget("text") == "SERVER OFFLINE"
    stop_logs = app.logs_text.get("1.0", tk.END)
    assert "[SYSTEM] Server Stopped" in stop_logs, "Missing shutdown message in Server Logs"
    print("  ✓ Server gracefully stopped and verified terminated")
    print("  ✓ Status indicator updated to 'SERVER OFFLINE'")

    print("[Step 6] Test Clear Logs Button")
    app.clear_logs()
    root.update()
    assert app.client_text.get("1.0", tk.END).strip() == ""
    assert app.thread_text.get("1.0", tk.END).strip() == ""
    assert app.logs_text.get("1.0", tk.END).strip() == ""
    print("  ✓ Clear logs emptied all three dynamic view panes")

    print("[Step 7] Clean Dashboard Teardown")
    app.on_close()
    print("  ✓ Dashboard closed cleanly")

    print("\n=== ALL INTEGRATION VERIFICATION CHECKS PASSED SUCCESSFULLY ===")
    return True

if __name__ == "__main__":
    test_port = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
    try:
        run_integration_test(test_port)
        sys.exit(0)
    except Exception as e:
        print(f"\n[!] Integration Test FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
