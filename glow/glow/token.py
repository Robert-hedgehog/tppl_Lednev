from enum import Enum, auto


class TokenType(Enum):
    LEDS = auto()
    SET = auto()
    ALL = auto()
    COLOR = auto()
    BRIGHTNESS = auto()
    ON = auto()
    OFF = auto()
    WAIT = auto()
    REPEAT = auto()
    MS = auto()
    S = auto()
    INTEGER = auto()
    COLOR_LITERAL = auto()
    SEMI = auto()
    PERCENT = auto()
    LBRACE = auto()
    RBRACE = auto()
    EOF = auto()


class Token:
    def __init__(self, type_: TokenType, value: str, line: int = 1, col: int = 1):
        self.type_ = type_
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self) -> str:
        return f"Token({self.type_.name}, {self.value!r}, {self.line}:{self.col})"