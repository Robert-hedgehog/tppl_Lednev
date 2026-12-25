from dataclasses import dataclass
import os
import select
import termios
import time
import tty
from typing import Protocol

from .errors import GlowError

DEVICE_LED_COUNT = 8


def scale_channel(channel: int, brightness: int) -> int:
    return (channel * brightness + 99) // 100


@dataclass
class LEDState:
    is_on: bool = False
    color: str = "#000000"
    brightness: int = 100

    def effective_hex(self) -> str:
        if not self.is_on:
            return "000000"
        r = scale_channel(int(self.color[1:3], 16), self.brightness)
        g = scale_channel(int(self.color[3:5], 16), self.brightness)
        b = scale_channel(int(self.color[5:7], 16), self.brightness)
        return f"{r:02X}{g:02X}{b:02X}"

    def format_trace(self, timestamp_ms: int, index: int) -> str:
        state_str = "on" if self.is_on else "off"
        return f"{timestamp_ms}ms: LED {index} {state_str}, color {self.color}, brightness {self.brightness}%"


def build_frame(leds: list[LEDState]) -> str:
    slots: list[str] = []
    for i in range(DEVICE_LED_COUNT):
        if i < len(leds):
            slots.append(leds[i].effective_hex())
        else:
            slots.append("000000")
    return "F" + "".join(slots)


class Transport(Protocol):
    def write_line(self, data: str) -> None: ...
    def read_line(self, timeout: float = 2.5) -> str: ...
    def close(self) -> None: ...


class SerialTransport:
    def __init__(self, port: str, baudrate: int = 115200) -> None:
        self.port = port
        try:
            self._fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
        except OSError as exc:
            raise GlowError("runtime", f"cannot open device {port!r}: {exc}") from exc

        try:
            tty.setraw(self._fd)
            attrs = termios.tcgetattr(self._fd)
            baud_const = getattr(termios, f"B{baudrate}", None)
            if baud_const is not None:
                attrs[4] = baud_const
                attrs[5] = baud_const
            termios.tcsetattr(self._fd, termios.TCSANOW, attrs)
        except termios.error:
            pass

    def wait_ready(self, timeout: float = 2.5) -> str:
        time.sleep(0.2)
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return ""
            ready, _, _ = select.select([self._fd], [], [], remaining)
            if not ready:
                return ""
            chunk = os.read(self._fd, 1)
            if not chunk or chunk == b"\n":
                return buf.decode("utf-8", errors="ignore").strip()
            if chunk != b"\r":
                buf.extend(chunk)

    def write_line(self, data: str) -> None:
        os.write(self._fd, (data + "\n").encode("utf-8"))

    def read_line(self, timeout: float = 2.5) -> str:
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise GlowError("runtime", f"device timeout on {self.port!r}")
            ready, _, _ = select.select([self._fd], [], [], remaining)
            if not ready:
                raise GlowError("runtime", f"device timeout on {self.port!r}")
            chunk = os.read(self._fd, 1)
            if not chunk:
                raise GlowError("runtime", f"device closed connection on {self.port!r}")
            if chunk == b"\r":
                continue
            if chunk == b"\n":
                return buf.decode("utf-8", errors="ignore").strip()
            buf.extend(chunk)

    def close(self) -> None:
        os.close(self._fd)


class DeviceClient:
    def __init__(self, transport: Transport) -> None:
        self._transport = transport

    def send_leds(self, leds: list[LEDState]) -> None:
        frame = build_frame(leds)
        self._transport.write_line(frame)
        for _ in range(2):
            resp = self._transport.read_line(timeout=2.5)
            if resp == "READY":
                continue
            if resp == "OK":
                return
            if resp == "ERR":
                raise GlowError("runtime", f"device rejected frame {frame!r}")
            raise GlowError("runtime", f"unexpected device response {resp!r}")
        raise GlowError("runtime", "device did not acknowledge frame after READY")

    def close(self) -> None:
        self._transport.close()