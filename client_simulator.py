#!/usr/bin/env python3
"""
client_simulator.py - Multi-threaded Client Simulator for Multithreaded Web Server

Simulates concurrent clients connecting to the server, sending course/topic requests
(e.g., 'Operating system', 'Computer networks', 'Artificial Intelligence', etc.)
and receiving responses over TCP sockets.
"""

import sys
import time
import socket
import random
import argparse
import threading
from typing import List, Dict, Any, Optional

DEFAULT_TOPICS = [
    "Operating system",
    "Computer networks",
    "Artificial Intelligence",
    "Machine learning",
    "Cloud computing",
    "Data warehousing",
    "Database management systems",
    "Software engineering",
    "Cybersecurity",
    "Algorithms and data structures",
]

# Slide 18/19 exact variant topics
SLIDE_TOPICS = [
    "Operating system",
    "Computer networks",
    "Artifical Intelligence",
    "Machine learning",
    "Cloud computing",
    "Data waring",
]


class ClientSimulator:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        num_clients: int = 6,
        num_requests: int = 12,
        delay: float = 0.2,
        mode: str = "text",
        timeout: float = 5.0,
        topics: Optional[List[str]] = None,
        verbose: bool = True,
    ):
        self.host = host
        self.port = port
        self.num_clients = num_clients
        self.num_requests = num_requests
        self.delay = delay
        self.mode = mode
        self.timeout = timeout
        self.topics = topics or DEFAULT_TOPICS
        self.verbose = verbose

        self.lock = threading.Lock()
        self.total_sent = 0
        self.total_success = 0
        self.total_failed = 0
        self.latencies: List[float] = []
        self.stop_event = threading.Event()

    def _log(self, msg: str):
        if self.verbose:
            print(msg, flush=True)

    def _send_single_request(self, client_id: int, topic: str) -> bool:
        """Connects to server, sends request, and waits for response."""
        start_time = time.perf_counter()
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            sock.connect((self.host, self.port))

            # Format payload based on mode
            if self.mode == "http":
                # URL encode spaces as %20
                url_topic = topic.replace(" ", "%20")
                payload = f"GET /{url_topic} HTTP/1.1\r\nHost: {self.host}\r\nUser-Agent: ClientSimulator/{client_id}\r\nConnection: close\r\n\r\n"
            elif self.mode == "mixed":
                if random.choice([True, False]):
                    payload = f"{topic}\n"
                else:
                    url_topic = topic.replace(" ", "%20")
                    payload = f"GET /{url_topic} HTTP/1.1\r\nHost: {self.host}\r\nConnection: close\r\n\r\n"
            else:
                # Text mode (default)
                payload = f"{topic}\n"

            sock.sendall(payload.encode("utf-8"))

            # Receive response
            chunks = []
            while True:
                try:
                    data = sock.recv(4096)
                    if not data:
                        break
                    chunks.append(data)
                    # If response ends with newline or end of HTTP headers/body
                    if b"\n" in data or b"\r\n\r\n" in data:
                        break
                except socket.timeout:
                    break

            raw_response = b"".join(chunks).decode("utf-8", errors="replace").strip()
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0

            first_line = raw_response.splitlines()[0] if raw_response else "[EMPTY RESPONSE]"
            if len(first_line) > 80:
                first_line = first_line[:77] + "..."

            with self.lock:
                self.total_sent += 1
                self.total_success += 1
                self.latencies.append(elapsed_ms)

            self._log(f"[CLIENT {client_id:02d}] Sent: '{topic}' -> Recv: '{first_line}' ({elapsed_ms:.1f}ms)")
            return True

        except Exception as e:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            with self.lock:
                self.total_sent += 1
                self.total_failed += 1

            self._log(f"[CLIENT {client_id:02d}] Sent: '{topic}' -> FAILED: {e} ({elapsed_ms:.1f}ms)")
            return False

        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

    def _worker(self, client_id: int, requests_per_client: int):
        for i in range(requests_per_client):
            if self.stop_event.is_set():
                break

            # Pick topic (cycling or random)
            topic = self.topics[(client_id + i) % len(self.topics)]
            self._send_single_request(client_id, topic)

            if self.delay > 0:
                time.sleep(self.delay + random.uniform(0, 0.05))

    def run(self) -> Dict[str, Any]:
        """Runs the simulation with concurrent threads."""
        self._log(f"\n=======================================================")
        self._log(f"Starting Multi-Threaded Client Simulator")
        self._log(f"Target: {self.host}:{self.port} | Mode: {self.mode}")
        self._log(f"Clients: {self.num_clients} concurrent threads")
        self._log(f"Total Requests: ~{self.num_requests} (~{max(1, self.num_requests // self.num_clients)} req/thread)")
        self._log(f"=======================================================\n")

        start_all = time.perf_counter()
        reqs_per_client = max(1, self.num_requests // self.num_clients)

        threads = []
        for cid in range(1, self.num_clients + 1):
            t = threading.Thread(target=self._worker, args=(cid, reqs_per_client), daemon=True)
            threads.append(t)
            t.start()

        try:
            for t in threads:
                t.join()
        except KeyboardInterrupt:
            self._log("\n[!] Simulation interrupted by user. Stopping worker threads...")
            self.stop_event.set()
            for t in threads:
                t.join(timeout=1.0)

        total_time = time.perf_counter() - start_all
        avg_lat = sum(self.latencies) / len(self.latencies) if self.latencies else 0.0
        min_lat = min(self.latencies) if self.latencies else 0.0
        max_lat = max(self.latencies) if self.latencies else 0.0

        summary = {
            "total_time_sec": total_time,
            "total_sent": self.total_sent,
            "total_success": self.total_success,
            "total_failed": self.total_failed,
            "avg_latency_ms": avg_lat,
            "min_latency_ms": min_lat,
            "max_latency_ms": max_lat,
            "requests_per_sec": self.total_success / total_time if total_time > 0 else 0,
        }

        self._log(f"\n=======================================================")
        self._log(f"                 SIMULATION SUMMARY")
        self._log(f"=======================================================")
        self._log(f"Duration:               {total_time:.2f} s")
        self._log(f"Total Requests Sent:    {self.total_sent}")
        self._log(f"Successful Requests:    {self.total_success}")
        self._log(f"Failed Requests:        {self.total_failed}")
        self._log(f"Throughput:             {summary['requests_per_sec']:.1f} req/s")
        if self.latencies:
            self._log(f"Latency (Min/Avg/Max):  {min_lat:.1f}ms / {avg_lat:.1f}ms / {max_lat:.1f}ms")
        self._log(f"=======================================================\n")

        return summary


def run_simulation(
    host="127.0.0.1",
    port=8080,
    num_clients=6,
    num_requests=12,
    delay=0.2,
    mode="text",
    verbose=True,
) -> Dict[str, Any]:
    sim = ClientSimulator(
        host=host,
        port=port,
        num_clients=num_clients,
        num_requests=num_requests,
        delay=delay,
        mode=mode,
        verbose=verbose,
    )
    return sim.run()


def main():
    parser = argparse.ArgumentParser(
        description="Multi-threaded Client Simulator for Multithreaded Web Server"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Server host IP (default: 127.0.0.1)")
    parser.add_argument("-p", "--port", type=int, default=8080, help="Server port (default: 8080)")
    parser.add_argument("-c", "--clients", type=int, default=6, help="Concurrent client threads (default: 6)")
    parser.add_argument("-r", "--requests", type=int, default=12, help="Total requests to send (default: 12)")
    parser.add_argument("-d", "--delay", type=float, default=0.2, help="Delay between requests in seconds (default: 0.2)")
    parser.add_argument("--mode", choices=["text", "http", "mixed"], default="text", help="Protocol mode (text/http/mixed, default: text)")
    parser.add_argument("--slide-topics", action="store_true", help="Use exact slide 18/19 topic list")
    parser.add_argument("--timeout", type=float, default=5.0, help="Socket timeout (default: 5.0s)")

    args = parser.parse_args()

    topics = SLIDE_TOPICS if args.slide_topics else DEFAULT_TOPICS

    sim = ClientSimulator(
        host=args.host,
        port=args.port,
        num_clients=args.clients,
        num_requests=args.requests,
        delay=args.delay,
        mode=args.mode,
        timeout=args.timeout,
        topics=topics,
        verbose=True,
    )
    res = sim.run()
    if res["total_failed"] > 0 and res["total_success"] == 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
