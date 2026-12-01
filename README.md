# Multithreaded Web Server Simulation

A high-performance simulation of a multithreaded web server with real-time graphical monitoring, implemented as presented in the SIMATS Operating Systems course project.

## Project Architecture

1. **Multithreaded C Server (`src/server.c`, `src/server.h`, `Makefile`)**:
   - **Berkeley Sockets (TCP/IP)**: Listens on port 8080 (configurable with `-p <port>`).
   - **POSIX Threads (Pthreads)**: Thread pool architecture managing concurrent client requests.
   - **Concurrency Control**: Bounded task queue synchronized with semaphores (`sem_t`) and mutexes (`pthread_mutex_t`), with atomic flags (`stdatomic.h`) to guarantee race-free execution and clean shutdown.
   - **Telemetry**: Emits real-time logs and status metrics to `stdout` and `server_events.log`.

2. **Monitoring Dashboard (`dashboard.py`)**:
   - Python Tkinter GUI matching Slides 11, 18, and 19.
   - Displays live server status (Online / Offline), active clients, thread counts, and requests processed.
   - Live panes: **Client Activity**, **Thread Monitor**, and **Server Logs**.
   - Interactive controls: **[START SERVER]**, **[STOP SERVER]**, and **[CLEAR LOGS]**.

3. **Client Simulator (`client_simulator.py`)**:
   - Generates concurrent client requests across multiple threads.
   - Supports presentation topics: `Operating system`, `Computer networks`, `Artifical Intelligence`, `Machine learning`, `Cloud computing`, `Data waring`.
   - Supports plain text and HTTP GET requests with throughput and latency benchmarking.

---

## Quick Start

### 1. Build the C Server
```bash
make clean && make
```

### 2. Launch the Monitoring Dashboard
```bash
python3 dashboard.py
```
From the GUI, click **START SERVER** to launch the server with live telemetry.

### 3. Run the Client Simulator
In another terminal, send concurrent client traffic:
```bash
python3 client_simulator.py -c 10 -n 30
```
- `-c`: Number of concurrent client threads
- `-n`: Total number of requests to dispatch
- `--protocol http`: Send HTTP GET requests (defaults to text mode)

---

## Running Verification Tests
```bash
# Run headless dashboard integration test
python3 test_dashboard_integration.py

# Run concurrency stress test
python3 test_stress_concurrency.py
```
