import argparse
import csv
import math
from pathlib import Path
from queue import Queue
import socket
import struct
import sys
from threading import Event, Thread

HOSTS = ("84.237.21.36", "95.163.237.76")
SECRET_KEY = b"isu_pt"
MAX_CONNECTIONS = 4
CONNECT_TIMEOUT = 2.0
IO_TIMEOUT = 1.5
MAX_BAD_STREAK = 1
MAX_BACKOFF = 0.5

SERVERS = (
    {
        "name": "server1",
        "port": 5123,
        "packet_size": 15,
        "fmt": ">Qfh",
        "csv_file": "temp_pressure.csv",
        "header": ("timestamp_us", "temperature", "pressure"),
    },
    {
        "name": "server2",
        "port": 5124,
        "packet_size": 21,
        "fmt": ">Qiii",
        "csv_file": "accel.csv",
        "header": ("timestamp_us", "x", "y", "z"),
    },
)


def recv_exact(sock, size):
    buf = bytearray()
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def parse_packet(packet, packet_size, fmt):
    if len(packet) != packet_size:
        return None
    chksum = packet[-1]
    if sum(packet[:-1]) % 256 != chksum:
        return None
    data = struct.unpack(fmt, packet[:-1])
    if any(isinstance(v, float) and not math.isfinite(v) for v in data):
        return None
    return data


def is_valid_reading(server_name, data):
    if server_name == "server1":
        _, temp, pressure = data
        return -50.0 <= temp <= 60.0 and 800 <= pressure <= 1200
    if server_name == "server2":
        _, x, y, z = data
        return all(-1000 <= v <= 1000 for v in (x, y, z))
    return True


class Request:

    def __init__(self, hosts, port, packet_size, fmt, q, stop_event, host_offset=0):
        self.hosts = hosts
        self.port = port
        self.packet_size = packet_size
        self.fmt = fmt
        self.q = q
        self.stop_event = stop_event
        self.host_offset = host_offset
        self.sock = None
        self.sent = 0

    def _connect(self, host):
        sock = socket.create_connection((host, self.port), timeout=CONNECT_TIMEOUT)
        try:
            sock.settimeout(IO_TIMEOUT)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.sendall(SECRET_KEY)
            resp = sock.recv(1024)
            if resp.strip() != b"granted":
                raise ConnectionError(f"unexpected auth response: {resp!r}")
            return sock
        except Exception:
            sock.close()
            raise

    def __call__(self):
        host_idx = self.host_offset % len(self.hosts)
        backoff = 0.05

        while not self.stop_event.is_set():
            host = self.hosts[host_idx]
            try:
                self.sock = self._connect(host)
            except (OSError, TimeoutError, ConnectionError):
                host_idx = (host_idx + 1) % len(self.hosts)
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF)
                continue

            backoff = 0.05
            bad_streak = 0
            try:
                while not self.stop_event.is_set():
                    self.sent += 1
                    self.sock.sendall(b"get")
                    packet = recv_exact(self.sock, self.packet_size)
                    if not packet:
                        break
                    self.q.put(packet)

                    if parse_packet(packet, self.packet_size, self.fmt) is not None:
                        bad_streak = 0
                    else:
                        bad_streak += 1
                        if len(packet) < self.packet_size or bad_streak >= MAX_BAD_STREAK:
                            break
            except (OSError, TimeoutError, ConnectionError):
                pass
            finally:
                try:
                    self.sock.close()
                except OSError:
                    pass
                self.sock = None


class Writer:

    def __init__(self, cfg, q, output_dir):
        self.name = cfg["name"]
        self.packet_size = cfg["packet_size"]
        self.fmt = cfg["fmt"]
        self.q = q
        self.filepath = Path(output_dir) / cfg["csv_file"]
        self.header = cfg["header"]
        self.seen = set()
        self.received = 0
        self.valid = 0
        self.saved = 0
        self.anomalies = 0

    def __call__(self):
        with open(self.filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(self.header)
            f.flush()

            while True:
                packet = self.q.get()
                if packet is None:
                    break
                self.received += 1

                data = parse_packet(packet, self.packet_size, self.fmt)
                if data is None:
                    continue

                self.valid += 1
                if not is_valid_reading(self.name, data):
                    self.anomalies += 1
                    continue

                if data not in self.seen:
                    self.seen.add(data)
                    writer.writerow(data)
                    f.flush()
                    self.saved += 1

    def summary(self):
        return (
            f"{self.name}: "
            f"received={self.received}, valid={self.valid}, saved={self.saved}"
        )


def collect(duration, output_dir=".", servers=SERVERS, hosts=HOSTS, connections=MAX_CONNECTIONS):
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    stop_event = Event()
    queues = []
    writers = []
    writer_threads = []
    worker_threads = []
    requests_by_server = []

    for cfg in servers:
        q = Queue()
        w = Writer(cfg, q, output_dir)
        wt = Thread(target=w, daemon=True)
        wt.start()

        queues.append(q)
        writers.append(w)
        writer_threads.append(wt)

        server_requests = []
        for _ in range(connections):
            req = Request(
                hosts=hosts,
                port=cfg["port"],
                packet_size=cfg["packet_size"],
                fmt=cfg["fmt"],
                q=q,
                stop_event=stop_event,
                host_offset=0,
            )
            server_requests.append(req)
            t = Thread(target=req, daemon=True)
            t.start()
            worker_threads.append(t)
        requests_by_server.append(server_requests)

    try:
        stop_event.wait(duration)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        for t in worker_threads:
            t.join(timeout=IO_TIMEOUT + 0.5)
        for q in queues:
            q.put(None)
        for wt in writer_threads:
            wt.join(timeout=2.0)

    lines = []
    for w, reqs in zip(writers, requests_by_server):
        total_sent = sum(r.sent for r in reqs)
        pct = (w.valid / total_sent * 100) if total_sent else 0.0
        lines.append(
            f"{w.summary()} (sent={total_sent}, valid_rate={pct:.1f}%, anomalies={w.anomalies})"
        )
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="Concurrent TCP sensor data collector")
    parser.add_argument(
        "--duration",
        type=float,
        default=60.0,
        help="Collection duration in seconds (default: 60)",
    )
    parser.add_argument(
        "--connections",
        type=int,
        default=MAX_CONNECTIONS,
        help=f"TCP connections per server, 1..{MAX_CONNECTIONS} (default: {MAX_CONNECTIONS})",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Directory for output CSV files (default: current directory)",
    )

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    if args.duration <= 0:
        print("error: --duration must be > 0", file=sys.stderr)
        return 1
    if not (1 <= args.connections <= MAX_CONNECTIONS):
        print(f"error: --connections must be 1..{MAX_CONNECTIONS}", file=sys.stderr)
        return 1
    
    print(
        f"Сбор данных запущен на {args.duration:g} c. Подождите.",
        file=sys.stderr,
        flush=True,
    )

    for line in collect(args.duration, args.output_dir, connections=args.connections):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())