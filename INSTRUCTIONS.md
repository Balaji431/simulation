# Multithreaded Web Server Simulation - Instructions Manual

This project simulates a high-performance multithreaded web server using C (Berkeley Sockets, POSIX Threads) with a real-time Python Tkinter monitoring dashboard, developed for the SIMATS Operating System curriculum.

---

## 1. System Requirements & Prerequisites

### Linux Environment
- **C Compiler**: `gcc` with POSIX thread support (`-pthread`)
- **Build System**: GNU `make`
- **Python**: Python 3.8+
- **Tkinter**: GUI library for Python
  ```bash
  # If Tkinter is not installed on Debian/Ubuntu:
  sudo apt-get install python3-tk
  ```

---

## 2. Compilation & Setup

Run `make` from the project root directory:

```bash
# Clean previous builds
make clean

# Compile the server binary
make
```

This compiles `src/server.c` with optimization, debug symbols, and `-pthread`, producing the executable `./server`.

---

## 3. Step-by-Step Running Guide

### Method A: Graphical Interface (Recommended)

1. **Launch the Dashboard**:
   ```bash
   python3 dashboard.py
   ```
2. **Operate Server via Dashboard Controls**:
   - **`[START SERVER]`** (Green button): Spawns the multithreaded C server on port 8080 and monitors live output. Status switches to `SERVER ONLINE`.
   - **`[STOP SERVER]`** (Red button): Gracefully terminates the running server process. Status switches to `SERVER OFFLINE`.
   - **`[CLEAR LOGS]`** (Blue button): Clears the Client Activity, Thread Monitor, and Server Logs view panes.

3. **Generate Simulated Traffic**:
   Open a separate terminal window and run:
   ```bash
   # Send 30 requests using 10 concurrent threads
   python3 client_simulator.py -c 10 -n 30
   ```
   Observe the dashboard's live panes:
   - **Client Activity**: Displays requests (e.g. `Client Request -> Operating system`).
   - **Thread Monitor**: Displays worker threads handling requests (e.g. `Thread <ID> -> Processed Request`).
   - **Server Logs**: System timestamped events and network metrics.

---

### Method B: Command-Line Interface (Standalone Server)

You can also run the C server directly in the terminal:

```bash
# Start server on default port 8080 with 8 worker threads
./server

# Customize port and thread pool size
./server -p 9000 -t 16
```

#### Command-Line Arguments:
- `-p, --port <PORT>`: Port number to bind and listen on (default: `8080`).
- `-t, --threads <NUM>`: Number of worker threads in the pool (default: `8`).
- `-h, --help`: Display command-line options.

To stop the standalone server, press `Ctrl+C` for graceful shutdown.

---

## 4. Client Simulator Usage

The `client_simulator.py` tool generates concurrent network traffic simulating real clients:

```bash
# Basic simulation
python3 client_simulator.py -c 5 -n 20

# High-concurrency benchmark
python3 client_simulator.py -c 30 -n 150 --protocol http

# Target custom port
python3 client_simulator.py -p 9000 -c 10 -n 50
```

### Simulator Flags:
- `-s, --host <HOST>`: Target host (default: `127.0.0.1`).
- `-p, --port <PORT>`: Target port (default: `8080`).
- `-c, --clients <NUM>`: Concurrent client worker threads (default: `5`).
- `-n, --requests <NUM>`: Total requests to dispatch (default: `20`).
- `--protocol <MODE>`: Protocol mode: `text` (default), `http`, or `mixed`.
- `--delay <SEC>`: Delay between requests per client (default: `0.05`).

---

## 5. Automated Verification & Testing

Run the included verification scripts:

```bash
# 1. Full Dashboard & Server End-to-End Integration Test (Headless)
python3 test_dashboard_integration.py

# 2. Concurrency, Race Condition, & Semaphore Queue Stress Test
python3 test_stress_concurrency.py
```

---

## 6. Project Architecture & Concurrency Model

- **Berkeley TCP/IP Sockets**: Non-blocking `poll()` accept loop accepting client connections.
- **Worker Thread Pool**: Pre-spawned worker threads (`pthread_create`) reading tasks from a bounded task queue.
- **Synchronization**:
  - `sem_items` & `sem_slots`: Semaphores preventing queue overflow and underflow without busy waiting.
  - `pthread_mutex_t`: Mutex locks ensuring exclusive access to the request queue and educational cache.
  - `stdatomic.h`: Atomic flags (`atomic_int is_running`) ensuring clean, race-free termination across threads.
