import csv
import math
from pathlib import Path
from queue import Queue
import socket
import struct
from threading import Event, Thread
import time

from main import Request, SERVERS, Writer, collect, main, parse_packet


def make_packet(fmt, *values):
    payload = struct.pack(fmt, *values)
    chksum = sum(payload) % 256
    return payload + bytes([chksum])


class MockSensorServer:
    def __init__(self, responses, chunk_size=0, drop_after=None):
        self.responses = responses
        self.chunk_size = chunk_size
        self.drop_after = drop_after
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(8)
        self._sock.settimeout(0.1)
        self._stop = Event()
        self._idx = 0
        self._lock = __import__("threading").Lock()
        self._thread = Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        conn.settimeout(0.5)
        try:
            if conn.recv(6) != b"isu_pt":
                conn.sendall(b"denied")
                return
            conn.sendall(b"granted")
            sent = 0
            while not self._stop.is_set():
                try:
                    cmd = conn.recv(3)
                except socket.timeout:
                    continue
                if cmd != b"get":
                    break
                with self._lock:
                    if self._idx >= len(self.responses):
                        break
                    data = self.responses[self._idx]
                    self._idx += 1
                if self.chunk_size > 0:
                    for i in range(0, len(data), self.chunk_size):
                        conn.sendall(data[i : i + self.chunk_size])
                else:
                    conn.sendall(data)
                sent += 1
                if self.drop_after is not None and sent >= self.drop_after:
                    break
        except OSError:
            pass
        finally:
            conn.close()

    def stop(self):
        self._stop.set()
        self._sock.close()
        self._thread.join(timeout=1.0)


def test_parse_packet():
    p1 = make_packet(">Qfh", 1765358400123456, 21.5, 1013)
    assert parse_packet(p1, 15, ">Qfh") == (1765358400123456, 21.5, 1013)
    assert parse_packet(p1[:-1], 15, ">Qfh") is None
    assert parse_packet(p1[:-1] + bytes([(p1[-1] + 1) % 256]), 15, ">Qfh") is None
    assert parse_packet(make_packet(">Qfh", 1, math.nan, 100), 15, ">Qfh") is None

    p2 = make_packet(">Qiii", 1765358400123456, -10, 20, 9810)
    assert parse_packet(p2, 21, ">Qiii") == (1765358400123456, -10, 20, 9810)


def test_writer_dedup_and_csv(tmp_path: Path):
    q = Queue()
    w = Writer(SERVERS[0], q, tmp_path)
    p1 = make_packet(">Qfh", 100, 20.0, 1000)
    p2 = make_packet(">Qfh", 100, 20.5, 1000)
    bad = p1[:-1] + bytes([(p1[-1] + 1) % 256])

    for pkt in (p1, p1, p2, bad, None):
        q.put(pkt)
    w()

    assert w.summary() == "server1: received=4, valid=3, saved=2"
    with open(tmp_path / "temp_pressure.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["timestamp_us", "temperature", "pressure"]
    assert len(rows) == 3


def test_collect_fragmented_duplicates_and_reconnect(tmp_path: Path):
    p1 = make_packet(">Qfh", 1, 22.5, 1010)
    bad = p1[:-1] + bytes([(p1[-1] + 1) % 256])
    short = p1[:5]
    p2 = make_packet(">Qfh", 2, 23.0, 1011)

    s1 = MockSensorServer([p1, p1, bad, short, p2], chunk_size=2, drop_after=1)
    s2 = MockSensorServer([make_packet(">Qiii", 10, 1, -2, 3)])
    try:
        servers = (
            {**SERVERS[0], "port": s1.port},
            {**SERVERS[1], "port": s2.port},
        )
        summaries = collect(0.4, tmp_path, servers=servers, hosts=("127.0.0.1",), connections=1)
    finally:
        s1.stop()
        s2.stop()

    assert summaries == [
        "server1: received=5, valid=3, saved=2",
        "server2: received=1, valid=1, saved=1",
    ]


def test_request_fallback_host(tmp_path: Path, monkeypatch):
    real_create_connection = socket.create_connection

    def fake_create_connection(addr, *args, **kwargs):
        if addr[0] == "dead-host":
            raise OSError("connection refused")
        return real_create_connection(addr, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", fake_create_connection)

    good = MockSensorServer([make_packet(">Qiii", 5, 7, 8, 9)])
    q = Queue()
    stop = Event()
    w = Writer({**SERVERS[1], "port": good.port}, q, tmp_path)
    wt = Thread(target=w, daemon=True)
    wt.start()

    req = Request(("dead-host", "127.0.0.1"), good.port, 21, ">Qiii", q, stop)
    t = Thread(target=req, daemon=True)
    t.start()
    try:
        time.sleep(0.3)
        stop.set()
        t.join(timeout=2.0)
        q.put(None)
        wt.join(timeout=1.0)
        assert w.saved == 1
    finally:
        good.stop()


def test_cli_validation(capsys):
    assert main(["--duration", "0"]) == 1
    assert "duration" in capsys.readouterr().err
    assert main(["--connections", "5"]) == 1
    assert "connections" in capsys.readouterr().err