#!/usr/bin/env python3
"""
test_stress_concurrency.py - High Concurrency & Mutex / Semaphore Safety Stress Test
"""

import sys
import time
import subprocess
from client_simulator import ClientSimulator, SLIDE_TOPICS

def run_stress_test(port=8095, threads=16, clients=30, requests=150):
    print(f"=== Stress Concurrency & Thread-Safety Test ===")
    print(f"Server Port: {port} | Server Worker Threads: {threads}")
    print(f"Concurrent Clients: {clients} | Total Requests: {requests}")

    # Launch C server
    cmd = ["./server", "-p", str(port), "-t", str(threads)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(0.4)

    try:
        assert proc.poll() is None, "Server failed to start!"
        
        sim = ClientSimulator(
            host="127.0.0.1",
            port=port,
            num_clients=clients,
            num_requests=requests,
            delay=0.01,
            mode="mixed",
            topics=SLIDE_TOPICS,
            verbose=False,
        )
        res = sim.run()

        print(f"Total Sent:       {res['total_sent']}")
        print(f"Total Success:    {res['total_success']}")
        print(f"Total Failed:     {res['total_failed']}")
        print(f"Throughput:       {res['requests_per_sec']:.1f} req/s")
        print(f"Average Latency:  {res['avg_latency_ms']:.2f} ms")

        assert res["total_failed"] == 0, f"Failures detected under load: {res['total_failed']}"
        assert res["total_success"] == res["total_sent"], "Dropped requests detected!"
        print("✓ Concurrency & Semaphore queue synchronization verified under heavy load")
    finally:
        # Graceful shutdown via SIGINT
        proc.send_signal(2)
        try:
            stdout, stderr = proc.communicate(timeout=2.0)
            assert "Server Stopped" in stdout, "Server did not cleanly stop on SIGINT"
            print("✓ Graceful shutdown verified (all worker threads joined cleanly)")
        except subprocess.TimeoutExpired:
            proc.kill()
            raise AssertionError("Server timed out on SIGINT shutdown!")

    print("\n=== CONCURRENCY STRESS TEST PASSED ===")
    return True

if __name__ == "__main__":
    run_stress_test()
