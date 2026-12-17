from .errors import GlowError
from .token import Token, TokenType

KEYWORDS = {
    "leds": TokenType.LEDS,
    "set": TokenType.SET,
    "all": TokenType.ALL,
    "color": TokenType.COLOR,
    "brightness": TokenType.BRIGHTNESS,
    "on": TokenType.ON,
    "off": TokenType.OFF,
    "wait": TokenType.WAIT,
    "repeat": TokenType.REPEAT,
    "ms": TokenType.MS,
    "s": TokenType.S,
}

HEX_DIGITS = set("0123456789abcdefABCDEF")


class Lexer:
    def __init__(self) -> None:
        self._text = ""
        self._pos = 0
        self._line = 1
        self._col = 1
        self._current_char: str | None = None

    def init(self, text: str) -> None:
        self._text = text
        self._pos = 0
        self._line = 1
        self._col = 1
        self._current_char = self._text[0] if self._text else None

    def peek(self) -> str | None:
        next_pos = self._pos + 1
        if next_pos >= len(self._text):
            return None
        return self._text[next_pos]

    def forward(self) -> None:
        if self._current_char == "\n":
            self._line += 1
            self._col = 1
        else:
            self._col += 1
        self._pos += 1
        if self._pos >= len(self._text):
            self._current_char = None
        else:
            self._current_char = self._text[self._pos]

    def skip_whitespace_and_comments(self) -> None:
        while self._current_char is not None:
            if self._current_char in " \t\r\n":
                self.forward()
            elif self._current_char == "/" and self.peek() == "/":
                while self._current_char is not None and self._current_char != "\n":
                    self.forward()
            else:
                break

    def integer(self) -> str:
        start = self._pos
        while self._current_char is not None and "0" <= self._current_char <= "9":
            self.forward()
        return self._text[start:self._pos]

    def word(self) -> str:
        start = self._pos
        while self._current_char is not None and (
            self._current_char == "_"
            or (self._current_char.isascii() and self._current_char.isalnum())
        ):
            self.forward()
        return self._text[start:self._pos]

    def color_literal(self, line: int, col: int) -> str:
        start = self._pos
        self.forward()  # skip '#'
        hex_start = self._pos
        while self._current_char is not None and (
            self._current_char == "_"
            or (self._current_char.isascii() and self._current_char.isalnum())
        ):
            self.forward()
        digits = self._text[hex_start:self._pos]
        if len(digits) != 6 or any(ch not in HEX_DIGITS for ch in digits):
            bad = self._text[start:self._pos]
            raise GlowError("lexical", f"invalid color literal {bad!r}", line, col)
        return self._text[start:self._pos].upper()

    def next(self) -> Token:
        self.skip_whitespace_and_comments()
        if self._current_char is None:
            return Token(TokenType.EOF, "", self._line, self._col)

        line, col = self._line, self._col
        ch = self._current_char

        if "0" <= ch <= "9":
            return Token(TokenType.INTEGER, self.integer(), line, col)

        if ch == "#":
            return Token(TokenType.COLOR_LITERAL, self.color_literal(line, col), line, col)

        if ch == "_" or (ch.isascii() and ch.isalpha()):
            lexeme = self.word()
            token_type = KEYWORDS.get(lexeme)
            if token_type is None:
                raise GlowError("lexical", f"unknown keyword {lexeme!r}", line, col)
            return Token(token_type, lexeme, line, col)

        if ch == ";":
            self.forward()
            return Token(TokenType.SEMI, ";", line, col)
        if ch == "%":
            self.forward()
            return Token(TokenType.PERCENT, "%", line, col)
        if ch == "{":
            self.forward()
            return Token(TokenType.LBRACE, "{", line, col)
        if ch == "}":
            self.forward()
            return Token(TokenType.RBRACE, "}", line, col)

        raise GlowError("lexical", f"unexpected character {ch!r}", line, col)

    def tokenize(self, code: str) -> list[Token]:
        self.init(code)
        tokens: list[Token] = []
        while True:
            tok = self.next()
            tokens.append(tok)
            if tok.type_ == TokenType.EOF:
                return tokens