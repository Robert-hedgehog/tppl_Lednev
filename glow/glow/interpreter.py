import time
from typing import Callable

from .device import DEVICE_LED_COUNT, DeviceClient, LEDState
from .errors import GlowError
from .nodes import (
    Node,
    Program,
    Repeat,
    SetBrightness,
    SetColor,
    TurnOff,
    TurnOn,
    Wait,
)
from .parser import Parser
from .semantic import SemanticAnalyzer


class NodeVisitor:
    def visit(self, node: Node):
        method_name = f"visit_{type(node).__name__.lower()}"
        visitor = getattr(self, method_name, None)
        if visitor is None:
            raise ValueError(f"no visitor for {type(node).__name__}")
        return visitor(node)


class Interpreter(NodeVisitor):
    def __init__(self) -> None:
        self.parser = Parser()
        self.semantic = SemanticAnalyzer()
        self.leds: list[LEDState] = []
        self.time_ms = 0
        self.trace: list[str] = []
        self._device: DeviceClient | None = None
        self._sleep: Callable[[float], None] = time.sleep

    def _indices(self, target: int | str) -> list[int]:
        if target == "all":
            return list(range(len(self.leds)))
        return [target]

    def _emit_state(self, indices: list[int]) -> None:
        for idx in indices:
            self.trace.append(self.leds[idx].format_trace(self.time_ms, idx))
        if self._device is not None:
            self._device.send_leds(self.leds)

    def visit_program(self, node: Program) -> tuple[list[str], int]:
        if self._device is not None and node.led_count > DEVICE_LED_COUNT:
            raise GlowError(
                "runtime",
                f"device supports at most {DEVICE_LED_COUNT} LEDs, got {node.led_count}",
            )
        self.leds = [LEDState() for _ in range(node.led_count)]
        self.time_ms = 0
        self.trace = []
        self._emit_state(list(range(node.led_count)))
        for stmt in node.statements:
            self.visit(stmt)
        return self.trace, self.time_ms

    def visit_setcolor(self, node: SetColor) -> None:
        indices = self._indices(node.target)
        for idx in indices:
            self.leds[idx].color = node.color
        self._emit_state(indices)

    def visit_setbrightness(self, node: SetBrightness) -> None:
        indices = self._indices(node.target)
        for idx in indices:
            self.leds[idx].brightness = node.brightness
        self._emit_state(indices)

    def visit_turnon(self, node: TurnOn) -> None:
        indices = self._indices(node.target)
        for idx in indices:
            self.leds[idx].is_on = True
        self._emit_state(indices)

    def visit_turnoff(self, node: TurnOff) -> None:
        indices = self._indices(node.target)
        for idx in indices:
            self.leds[idx].is_on = False
        self._emit_state(indices)

    def visit_wait(self, node: Wait) -> None:
        ms = node.duration * 1000 if node.unit == "s" else node.duration
        self.time_ms += ms
        if self._device is not None and ms > 0:
            self._sleep(ms / 1000.0)

    def visit_repeat(self, node: Repeat) -> None:
        for _ in range(node.count):
            for stmt in node.statements:
                self.visit(stmt)

    def run(
        self,
        code: str,
        device: DeviceClient | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> tuple[list[str], int]:
        tree = self.parser.parse(code)
        self.semantic.check(tree)
        self._device = device
        self._sleep = sleep_fn
        try:
            return self.visit(tree)
        finally:
            self._device = None