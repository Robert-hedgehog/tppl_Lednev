from .errors import InterpreterError
from .nodes import Assign, BinOp, Compound, Node, NoOp, Number, UnaryOp, Var, Print
from .parser import Parser


class NodeVisitor:

    def visit(self, node: Node):
        method_name = f"visit_{type(node).__name__.lower()}"
        visitor = getattr(self, method_name, None)
        if visitor is None:
            raise ValueError(f"no visitor for {type(node).__name__}")
        return visitor(node)


class Interpreter(NodeVisitor):

    def __init__(self):
        self.parser = Parser()
        self.scopes = []

    def visit_compound(self, node: Compound):
        scope = {}
        self.scopes.append(scope)
        try:
            for stmt in node.statements:
                self.visit(stmt)
        finally:
            self.scopes.pop()
        return scope

    def visit_noop(self, node: NoOp):
        return None

    def visit_assign(self, node: Assign):
        value = self.visit(node.expr)
        name = node.var.name
        for scope in reversed(self.scopes):
            if name in scope:
                scope[name] = value
                return
        self.scopes[-1][name] = value

    def visit_var(self, node: Var):
        name = node.name
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise InterpreterError(
            "runtime", f"undefined variable {name!r}", node.token.line, node.token.col
        )

    def visit_number(self, node: Number):
        if "." in node.token.value:
            return float(node.token.value)
        return int(node.token.value)

    def visit_binop(self, node: BinOp):
        left = self.visit(node.left)
        right = self.visit(node.right)
        match node.op.value.lower():
            case "+":
                return left + right
            case "-":
                return left - right
            case "*":
                return left * right
            case "/":
                if right == 0:
                    raise InterpreterError(
                        "runtime", "division by zero", node.op.line, node.op.col
                    )
                return left / right
            case "mod":
                if right == 0:
                    raise InterpreterError(
                        "runtime", "division by zero", node.op.line, node.op.col
                    )
                return left % right

    def visit_unaryop(self, node: UnaryOp):
        value = self.visit(node.operand)
        if node.op.value == "-":
            return -value
        return +value

    def run(self, code: str):
        self.scopes = []
        return self.visit(self.parser.parse(code))
    
    def visit_print(self, node:Print):
        value = self.visit(node.expr)
        print(value)