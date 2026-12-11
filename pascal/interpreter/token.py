from enum import Enum, auto


class TokenType(Enum):
    BEGIN = auto()
    END = auto()
    ID = auto()
    NUMBER = auto()
    OPERATOR = auto()
    ASSIGN = auto()
    SEMI = auto()
    LPAREN = auto()
    RPAREN = auto()
    DOT = auto()
    EOF = auto()
    MOD = auto()
    PRINT = auto()


class Token:

    def __init__(self, type_: TokenType, value: str, line: int = 1, col: int = 1):
        self.type_ = type_
        self.value = value
        self.line = line
        self.col = col

    def __str__(self):
        return f"Token({self.type_.name}, {self.value!r}, {self.line}:{self.col})"

    def __repr__(self):
        return self.__str__()