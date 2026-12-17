class Node:
    pass


class Program(Node):
    def __init__(self, led_count: int, statements: list[Node], line: int, col: int):
        self.led_count = led_count
        self.statements = statements
        self.line = line
        self.col = col


class SetColor(Node):
    def __init__(self, target: int | str, color: str, line: int, col: int):
        self.target = target
        self.color = color
        self.line = line
        self.col = col


class SetBrightness(Node):
    def __init__(self, target: int | str, brightness: int, line: int, col: int):
        self.target = target
        self.brightness = brightness
        self.line = line
        self.col = col


class TurnOn(Node):
    def __init__(self, target: int | str, line: int, col: int):
        self.target = target
        self.line = line
        self.col = col


class TurnOff(Node):
    def __init__(self, target: int | str, line: int, col: int):
        self.target = target
        self.line = line
        self.col = col


class Wait(Node):
    def __init__(self, duration: int, unit: str, line: int, col: int):
        self.duration = duration
        self.unit = unit
        self.line = line
        self.col = col


class Repeat(Node):
    def __init__(self, count: int, statements: list[Node], line: int, col: int):
        self.count = count
        self.statements = statements
        self.line = line
        self.col = col