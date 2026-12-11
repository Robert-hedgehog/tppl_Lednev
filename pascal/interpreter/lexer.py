from .errors import InterpreterError
from .token import Token, TokenType

OPERATORS = "+-*/"
KEYWORDS = {
    "BEGIN": TokenType.BEGIN,
    "END": TokenType.END,
    "MOD": TokenType.MOD,
    "PRINT": TokenType.PRINT,
}


class Lexer:

    def __init__(self):
        self._pos = 0
        self._line = 1
        self._col = 1
        self._text = ""
        self._current_char = None

    def init(self, text: str):
        self._text = text
        self._pos = 0
        self._line = 1
        self._col = 1
        self._current_char = self._text[0] if self._text else None

    def peek(self):
        next_pos = self._pos + 1
        if next_pos >= len(self._text):
            return None
        return self._text[next_pos]

    def forward(self):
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

    def skip(self):
        while self._current_char is not None and self._current_char in " \t\r\n":
            self.forward()

    def number(self):
        start = self._pos
        while self._current_char is not None and "0" <= self._current_char <= "9":
            self.forward()
        if (
            self._current_char == "."
            and self.peek() is not None
            and "0" <= self.peek() <= "9"
        ):
            self.forward()
            while self._current_char is not None and "0" <= self._current_char <= "9":
                self.forward()
        return self._text[start:self._pos]

    def identifier(self):
        start = self._pos
        while self._current_char is not None and (
            self._current_char == "_"
            or (self._current_char.isascii() and self._current_char.isalnum())
        ):
            self.forward()
        return self._text[start:self._pos]

    def next(self):
        self.skip()
        if self._current_char is None:
            return Token(TokenType.EOF, "", self._line, self._col)

        line, col = self._line, self._col
        char = self._current_char

        if "0" <= char <= "9":
            return Token(TokenType.NUMBER, self.number(), line, col)
        if char == "_" or (char.isascii() and char.isalpha()):
            word = self.identifier()
            token_type = KEYWORDS.get(word.upper(), TokenType.ID)
            return Token(token_type, word, line, col)
        if char == ":":
            if self.peek() == "=":
                self.forward()
                self.forward()
                return Token(TokenType.ASSIGN, ":=", line, col)
            raise InterpreterError("lexical", "unexpected character ':'", line, col)
        if char in OPERATORS:
            self.forward()
            return Token(TokenType.OPERATOR, char, line, col)
        if char == ";":
            self.forward()
            return Token(TokenType.SEMI, char, line, col)
        if char == "(":
            self.forward()
            return Token(TokenType.LPAREN, char, line, col)
        if char == ")":
            self.forward()
            return Token(TokenType.RPAREN, char, line, col)
        if char == ".":
            self.forward()
            return Token(TokenType.DOT, char, line, col)

        raise InterpreterError("lexical", f"unexpected character {char!r}", line, col)