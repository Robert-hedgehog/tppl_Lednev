from typing import List
from .errors import InterpreterError
from .lexer import Lexer
from .nodes import Assign, BinOp, Compound, Node, NoOp, Number, UnaryOp, Var, Print
from .token import Token, TokenType

EXPECTED_LABELS = {
    TokenType.BEGIN: "'BEGIN'",
    TokenType.END: "'END'",
    TokenType.ID: "identifier",
    TokenType.ASSIGN: "':='",
    TokenType.SEMI: "';'",
    TokenType.LPAREN: "'('",
    TokenType.RPAREN: "')'",
    TokenType.DOT: "'.'",
    TokenType.PRINT: "'PRINT'",
}


class Parser:

    def __init__(self):
        self._lexer: Lexer = Lexer()
        self._tokens: List[Token] = []
        self._pos = 0
        self._current_token = None

    def tokenize(self, code: str):
        self._lexer.init(code)
        tokens = []
        while True:
            token = self._lexer.next()

            tokens.append(token)
            if token.type_ == TokenType.EOF:
                return tokens

    def _advance(self):
        if self._pos < len(self._tokens) - 1:
            self._pos += 1
            self._current_token = self._tokens[self._pos]

    def check_token(self, type_: TokenType):
        token = self._current_token
        if token.type_ != type_:
            raise InterpreterError(
                "syntax", f"expected {EXPECTED_LABELS[type_]}", token.line, token.col
            )
        self._advance()
        return token

    def program(self) -> Compound:
        result = self.complex_statement()
        self.check_token(TokenType.DOT)
        if self._current_token.type_ != TokenType.EOF:
            tok = self._current_token
            raise InterpreterError(
                "syntax", f"unexpected token {tok.value!r}", tok.line, tok.col
            )
        return result

    def complex_statement(self) -> Compound:
        self.check_token(TokenType.BEGIN)
        statements = self.statement_list()
        if self._current_token.type_ != TokenType.END:
            tok = self._current_token
            if tok.type_ in (TokenType.ID, TokenType.BEGIN, TokenType.PRINT):
                raise InterpreterError("syntax", "expected ';'", tok.line, tok.col)
            raise InterpreterError("syntax", "expected 'END'", tok.line, tok.col)
        self.check_token(TokenType.END)
        return Compound(statements)

    def statement_list(self) -> List[Node]:
        nodes = [self.statement()]
        while self._current_token.type_ == TokenType.SEMI:
            self.check_token(TokenType.SEMI)
            nodes.append(self.statement())
        return nodes

    def statement(self) -> Node:
        if self._current_token.type_ == TokenType.BEGIN:
            return self.complex_statement()
        if self._current_token.type_ == TokenType.ID:
            return self.assignment()
        if self._current_token.type_ == TokenType.PRINT:
            return self.print_stmt()
        return NoOp()
    
    def print_stmt(self) -> Print:
        self.check_token(TokenType.PRINT)
        return Print(self.expr())

    def assignment(self) -> Assign:
        var = self.variable()
        op = self.check_token(TokenType.ASSIGN)
        expr = self.expr()
        return Assign(var, op, expr)

    def variable(self) -> Var:
        token = self.check_token(TokenType.ID)
        return Var(token)

    def factor(self) -> Node:
        token = self._current_token
        if token.type_ == TokenType.NUMBER:
            self.check_token(TokenType.NUMBER)
            return Number(token)
        if token.type_ == TokenType.OPERATOR and token.value in ("+", "-"):
            self.check_token(TokenType.OPERATOR)
            return UnaryOp(token, self.factor())
        if token.type_ == TokenType.LPAREN:
            self.check_token(TokenType.LPAREN)
            result = self.expr()
            self.check_token(TokenType.RPAREN)
            return result
        if token.type_ == TokenType.ID:
            return self.variable()
        raise InterpreterError(
            "syntax",
            f"unexpected token {token.value!r}" if token.value else "unexpected end of file",
            token.line,
            token.col,
        )

    def term(self) -> Node:
        result = self.factor()
        while (
            (self._current_token.type_ == TokenType.OPERATOR
            and self._current_token.value in ("*", "/")) or self._current_token.type_ == TokenType.MOD
        ):
            token = self._current_token
            self.check_token(token.type_)
            result = BinOp(result, token, self.factor())
        return result

    def expr(self) -> Node:
        result = self.term()
        while (
            self._current_token.type_ == TokenType.OPERATOR
            and self._current_token.value in ("+", "-")
        ):
            token = self._current_token
            self.check_token(TokenType.OPERATOR)
            result = BinOp(result, token, self.term())
        return result

    def parse(self, code: str) -> Compound:
        self._tokens = self.tokenize(code)
        self._pos = 0
        self._current_token = self._tokens[0]
        return self.program()