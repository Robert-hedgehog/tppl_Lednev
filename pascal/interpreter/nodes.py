from .token import Token


class Node:
    pass


class Compound(Node):
    def __init__(self, statements: list[Node]):
        self.statements = statements


class Assign(Node):
    def __init__(self, var: "Var", op: Token, expr: Node):
        self.var = var
        self.op = op
        self.expr = expr


class Var(Node):
    def __init__(self, token: Token):
        self.token = token
        self.name = token.value


class NoOp(Node):
    pass


class Number(Node):
    def __init__(self, token: Token):
        self.token = token


class BinOp(Node):
    def __init__(self, left: Node, op: Token, right: Node):
        self.left = left
        self.op = op
        self.right = right


class UnaryOp(Node):
    def __init__(self, op: Token, operand: Node):
        self.op = op
        self.operand = operand


class Print(Node):
    def __init__(self, expr: Node):
        self.expr = expr