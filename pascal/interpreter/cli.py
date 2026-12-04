import json
import sys

from .errors import InterpreterError
from .interpreter import Interpreter


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python main.py <path/to/program.pas>", file=sys.stderr)
        return 1

    filepath = args[0]
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()
    except OSError as exc:
        print(f"error: cannot read file {filepath!r}: {exc}", file=sys.stderr)
        return 1

    try:
        result = Interpreter().run(source)
    except InterpreterError as err:
        print(err.format(filepath), file=sys.stderr)
        return 1

    print(json.dumps(result, sort_keys=True))
    return 0