from .errors import GlowError
from .lexer import Lexer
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
from .token import Token, TokenType

EXPECTED_LABELS = {
    TokenType.LEDS: "'leds'",
    TokenType.SET: "'set'",
    TokenType.COLOR: "'color'",
    TokenType.BRIGHTNESS: "'brightness'",
    TokenType.INTEGER: "integer",
    TokenType.COLOR_LITERAL: "color literal (#RRGGBB)",
    TokenType.SEMI: "';'",
    TokenType.PERCENT: "'%'",
    TokenType.LBRACE: "'{'",
    TokenType.RBRACE: "'}'",
}


class Parser:
    def __init__(self) -> None:
        self._lexer = Lexer()
        self._tokens: list[Token] = []
        self._pos = 0
        self._current_token = Token(TokenType.EOF, "", 1, 1)

    def _advance(self) -> None:
        if self._pos < len(self._tokens) - 1:
            self._pos += 1
            self._current_token = self._tokens[self._pos]

    def check_token(self, type_: TokenType) -> Token:
        token = self._current_token
        if token.type_ != type_:
            raise GlowError(
                "syntax", f"expected {EXPECTED_LABELS[type_]}", token.line, token.col
            )
        self._advance()
        return token

    def target(self) -> int | str:
        tok = self._current_token
        if tok.type_ == TokenType.ALL:
            self._advance()
            return "all"
        if tok.type_ == TokenType.INTEGER:
            self._advance()
            return int(tok.value)
        raise GlowError("syntax", "expected 'all' or LED index", tok.line, tok.col)

    def time_unit(self) -> str:
        tok = self._current_token
        if tok.type_ in (TokenType.MS, TokenType.S):
            self._advance()
            return tok.value
        raise GlowError("syntax", "expected time unit 'ms' or 's'", tok.line, tok.col)

    def set_stmt(self) -> Node:
        set_tok = self.check_token(TokenType.SET)
        tgt = self.target()
        tok = self._current_token
        if tok.type_ == TokenType.COLOR:
            self._advance()
            color_tok = self.check_token(TokenType.COLOR_LITERAL)
            self.check_token(TokenType.SEMI)
            return SetColor(tgt, color_tok.value, set_tok.line, set_tok.col)
        if tok.type_ == TokenType.BRIGHTNESS:
            self._advance()
            val_tok = self.check_token(TokenType.INTEGER)
            self.check_token(TokenType.PERCENT)
            self.check_token(TokenType.SEMI)
            return SetBrightness(tgt, int(val_tok.value), set_tok.line, set_tok.col)
        raise GlowError("syntax", "expected 'color' or 'brightness'", tok.line, tok.col)

    def turn_on(self) -> TurnOn:
        tok = self.check_token(TokenType.ON)
        tgt = self.target()
        self.check_token(TokenType.SEMI)
        return TurnOn(tgt, tok.line, tok.col)

    def turn_off(self) -> TurnOff:
        tok = self.check_token(TokenType.OFF)
        tgt = self.target()
        self.check_token(TokenType.SEMI)
        return TurnOff(tgt, tok.line, tok.col)

    def wait_stmt(self) -> Wait:
        tok = self.check_token(TokenType.WAIT)
        dur_tok = self.check_token(TokenType.INTEGER)
        unit = self.time_unit()
        self.check_token(TokenType.SEMI)
        return Wait(int(dur_tok.value), unit, tok.line, tok.col)

    def repeat_stmt(self) -> Repeat:
        tok = self.check_token(TokenType.REPEAT)
        count_tok = self.check_token(TokenType.INTEGER)
        self.check_token(TokenType.LBRACE)
        body: list[Node] = []
        while self._current_token.type_ not in (TokenType.RBRACE, TokenType.EOF):
            body.append(self.statement())
        if self._current_token.type_ == TokenType.EOF:
            eof = self._current_token
            raise GlowError("syntax", "unclosed block, expected '}'", eof.line, eof.col)
        self.check_token(TokenType.RBRACE)
        return Repeat(int(count_tok.value), body, tok.line, tok.col)

    def statement(self) -> Node:
        tok = self._current_token
        match tok.type_:
            case TokenType.SET:
                return self.set_stmt()
            case TokenType.ON:
                return self.turn_on()
            case TokenType.OFF:
                return self.turn_off()
            case TokenType.WAIT:
                return self.wait_stmt()
            case TokenType.REPEAT:
                return self.repeat_stmt()
            case _:
                raise GlowError(
                    "syntax",
                    f"unexpected token {tok.value!r}" if tok.value else "unexpected end of file",
                    tok.line,
                    tok.col,
                )

    def program(self) -> Program:
        leds_tok = self.check_token(TokenType.LEDS)
        count_tok = self.check_token(TokenType.INTEGER)
        self.check_token(TokenType.SEMI)
        statements: list[Node] = []
        while self._current_token.type_ != TokenType.EOF:
            statements.append(self.statement())
        return Program(int(count_tok.value), statements, leds_tok.line, leds_tok.col)

    def parse(self, code: str) -> Program:
        self._tokens = self._lexer.tokenize(code)
        self._pos = 0
        self._current_token = self._tokens[0]
        return self.program()