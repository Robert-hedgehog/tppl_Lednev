import argparse
import sys
import time

from .device import DeviceClient, SerialTransport
from .errors import GlowError
from .interpreter import Interpreter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Glow DSL interpreter")
    parser.add_argument("path", help="Path to .glow program file")
    parser.add_argument(
        "--device",
        default=None,
        help="Serial port for real/simulated device (e.g. /dev/pts/13 or /dev/ttyACM0)",
    )
    parser.add_argument(
        "--baud",
        type=int,
        default=115200,
        help="Serial baud rate (default: 115200)",
    )
    parser.add_argument(
        "--boot-delay",
        type=float,
        default=0.0,
        help="Extra seconds to wait after opening port (default: 0.0)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    try:
        with open(args.path, "r", encoding="utf-8") as f:
            source = f.read()
    except OSError as exc:
        print(f"error: cannot read file {args.path!r}: {exc}", file=sys.stderr)
        return 1

    device_client: DeviceClient | None = None
    try:
        if args.device is not None:
            transport = SerialTransport(args.device, baudrate=args.baud)
            device_client = DeviceClient(transport)
            transport.wait_ready(timeout=2.5)
            if args.boot_delay > 0:
                time.sleep(args.boot_delay)
        trace, total_ms = Interpreter().run(source, device=device_client)
    except GlowError as err:
        print(err.format(args.path), file=sys.stderr)
        return 1
    finally:
        if device_client is not None:
            device_client.close()

    if args.device is None:
        for line in trace:
            print(line)
        print(f"Время завершения программы {total_ms} ms.")
    else:
        print(f"Выполнено на устройстве за {total_ms} ms.")
    return 0