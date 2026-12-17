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

MAX_DURATION_MS = 3_600_000


class SemanticAnalyzer:
    def __init__(self, max_duration_ms: int = MAX_DURATION_MS) -> None:
        self.max_duration_ms = max_duration_ms

    def check(self, program: Program) -> None:
        errors: list[str] = []
        led_count = program.led_count
        if led_count <= 0:
            errors.append(
                f"Строка {program.line}: количество светодиодов {led_count} должно быть положительным"
            )

        self._check_statements(program.statements, led_count, errors)

        if errors:
            raise GlowError("semantic", errors[0], messages=errors)

    def _check_target(self, target: int | str, line: int, led_count: int, errors: list[str]) -> None:
        if isinstance(target, int) and led_count > 0:
            if target < 0 or target >= led_count:
                errors.append(
                    f"Строка {line}: индекс светодиода {target} вне диапазона 0..{led_count - 1}"
                )

    def _check_statements(
        self, statements: list[Node], led_count: int, errors: list[str]
    ) -> None:
        for stmt in statements:
            if isinstance(stmt, (SetColor, TurnOn, TurnOff)):
                self._check_target(stmt.target, stmt.line, led_count, errors)
            elif isinstance(stmt, SetBrightness):
                self._check_target(stmt.target, stmt.line, led_count, errors)
                if stmt.brightness < 0 or stmt.brightness > 100:
                    errors.append(
                        f"Строка {stmt.line}: яркость {stmt.brightness}% вне диапазона 0-100%"
                    )
            elif isinstance(stmt, Wait):
                ms = stmt.duration * 1000 if stmt.unit == "s" else stmt.duration
                if ms > self.max_duration_ms:
                    errors.append(
                        f"Строка {stmt.line}: длительность {stmt.duration}{stmt.unit} превышает предел {self.max_duration_ms}ms"
                    )
            elif isinstance(stmt, Repeat):
                self._check_statements(stmt.statements, led_count, errors)