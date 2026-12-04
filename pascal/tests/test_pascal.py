import json
import pytest

from interpreter import Interpreter, InterpreterError
from interpreter.nodes import Node
from interpreter.token import Token, TokenType
from main import main


@pytest.fixture
def interp():
    return Interpreter()


class TestExamples:

    def test_empty_program(self, interp):
        assert interp.run("BEGIN\nEND.") == {}

    def test_arithmetic(self, interp):
        code = """BEGIN
            x := 2 + 3 * (2 + 3);
            y := 2 / 2 - 2 + 3 * ((1 + 1) + (1 + 1));
        END."""
        result = interp.run(code)
        assert result == {"x": 17, "y": 11.0}
        assert type(result["x"]) is int
        assert type(result["y"]) is float

    def test_nested_block(self, interp):
        code = """BEGIN
            y := 2;
            BEGIN
                a := 3;
                a := a;
                b := 10 + a + 10 * y / 4;
                c := a - b
            END;
            x := 11;
        END."""
        result = interp.run(code)
        assert result == {"x": 11, "y": 2}
        assert type(result["x"]) is int
        assert type(result["y"]) is int

    def test_unary_and_float_division(self, interp):
        code = """BEGIN
            a := -7 / 2;
            b := +3 * -2;
        END."""
        result = interp.run(code)
        assert result == {"a": -3.5, "b": -6}
        assert type(result["a"]) is float
        assert type(result["b"]) is int

    def test_float_literals(self, interp):
        code = """BEGIN
            a := 1.5;
            b := a * 2;
            c := 1 / 4;
            d := a + 1;
            e := 4 / 2
        END."""
        result = interp.run(code)
        assert result == {"a": 1.5, "b": 3.0, "c": 0.25, "d": 2.5, "e": 2.0}
        for val in result.values():
            assert type(val) is float

    def test_assign_outer_scope(self, interp):
        code = """BEGIN
            x := 1;
            BEGIN
                x := x + 1;
                y := 10
            END;
            z := x
        END."""
        assert interp.run(code) == {"x": 2, "z": 2}


class TestTokenAndLexer:

    def test_token_str(self):
        tok = Token(TokenType.NUMBER, "42", 1, 3)
        assert str(tok) == "Token(NUMBER, '42', 1:3)"

    def test_token_repr(self):
        tok = Token(TokenType.NUMBER, "42", 1, 3)
        assert repr(tok) == "Token(NUMBER, '42', 1:3)"

    def test_case_insensitive_keywords(self, interp):
        code = "begin Begin End; x := 1 End."
        assert interp.run(code) == {"x": 1}

    def test_case_sensitive_identifiers(self, interp):
        code = "BEGIN x := 1; X := 2; _var1 := x + X END."
        assert interp.run(code) == {"X": 2, "_var1": 3, "x": 1}

    def test_lexical_error_lone_colon(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN\n    x : 1\nEND.")
        assert exc.value.category == "lexical"
        assert (exc.value.line, exc.value.col) == (2, 7)

    def test_lexical_error_colon_at_eof(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN x :")
        assert exc.value.category == "lexical"
        assert (exc.value.line, exc.value.col) == (1, 9)

    def test_lexical_error_unknown_char(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN\n    x := 1 @ 2\nEND.")
        assert exc.value.category == "lexical"
        assert (exc.value.line, exc.value.col) == (2, 12)

    @pytest.mark.parametrize(
        "code, expected_col",
        [
            ("BEGIN x := .5 END.", 12),
            ("BEGIN x := 5. END.", 13),
        ],
        ids=["leading_dot", "trailing_dot"],
    )
    def test_dot_not_merged_without_digits_on_both_sides(self, interp, code, expected_col):
        with pytest.raises(InterpreterError) as exc:
            interp.run(code)
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (1, expected_col)


class TestSyntax:

    @pytest.mark.parametrize(
        "code, expected",
        [
            ("BEGIN ; ; END.", {}),
            ("BEGIN ; x := 1 ; ; END.", {"x": 1}),
        ],
        ids=["only_semicolons", "semicolons_around_assignment"],
    )
    def test_empty_statements(self, interp, code, expected):
        assert interp.run(code) == expected

    def test_missing_semicolon_before_assignment(self, interp):
        code = "BEGIN\n    x := 1\n    y := 2\nEND."
        with pytest.raises(InterpreterError) as exc:
            interp.run(code)
        assert exc.value.category == "syntax"
        assert exc.value.message == "expected ';'"
        assert (exc.value.line, exc.value.col) == (3, 5)

    def test_missing_semicolon_before_nested_begin(self, interp):
        code = "BEGIN\n    x := 1\n    BEGIN END\nEND."
        with pytest.raises(InterpreterError) as exc:
            interp.run(code)
        assert exc.value.category == "syntax"
        assert exc.value.message == "expected ';'"
        assert (exc.value.line, exc.value.col) == (3, 5)

    def test_missing_assign_operator(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN x 1 END.")
        assert exc.value.category == "syntax"
        assert exc.value.message == "expected ':='"
        assert (exc.value.line, exc.value.col) == (1, 9)

    def test_missing_dot(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN END")
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (1, 10)

    def test_trailing_tokens_after_dot(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN END. extra")
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (1, 12)

    def test_missing_begin(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("x := 1.")
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (1, 1)

    def test_missing_end(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN x := 1")
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (1, 13)

    def test_unexpected_eof_in_factor(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN x :=")
        assert exc.value.category == "syntax"
        assert exc.value.message == "unexpected end of file"
        assert (exc.value.line, exc.value.col) == (1, 11)

    def test_unclosed_paren(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN x := (1 + 2 END.")
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (1, 19)

    def test_scientific_notation_not_supported(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("BEGIN x := 1e3 END.")
        assert exc.value.category == "syntax"

    def test_empty_input(self, interp):
        with pytest.raises(InterpreterError) as exc:
            interp.run("")
        assert exc.value.category == "syntax"
        assert exc.value.message == "expected 'BEGIN'"
        assert (exc.value.line, exc.value.col) == (1, 1)


class TestArithmeticAndRuntime:

    @pytest.mark.parametrize(
        "expr_code, expected, expected_type",
        [
            ("--5", 5, int),
            ("+-2.5", -2.5, float),
            ("1.5 - 0.5", 1.0, float),
        ],
        ids=["double_unary_minus", "unary_plus_minus_float", "float_subtraction"],
    )
    def test_expressions_and_types(self, interp, expr_code, expected, expected_type):
        result = interp.run(f"BEGIN a := {expr_code} END.")
        assert result["a"] == expected
        assert type(result["a"]) is expected_type

    def test_undefined_variable(self, interp):
        code = "BEGIN\n    x := y + 1\nEND."
        with pytest.raises(InterpreterError) as exc:
            interp.run(code)
        assert exc.value.category == "runtime"
        assert exc.value.message == "undefined variable 'y'"
        assert (exc.value.line, exc.value.col) == (2, 10)

    @pytest.mark.parametrize(
        "divisor",
        ["0", "0.0"],
        ids=["int_zero", "float_zero"],
    )
    def test_division_by_zero(self, interp, divisor):
        code = f"BEGIN\n    x := 1 / {divisor}\nEND."
        with pytest.raises(InterpreterError) as exc:
            interp.run(code)
        assert exc.value.category == "runtime"
        assert exc.value.message == "division by zero"
        assert (exc.value.line, exc.value.col) == (2, 12)

    def test_inner_scope_var_not_visible_outside(self, interp):
        code = "BEGIN BEGIN y := 1 END; x := y END."
        with pytest.raises(InterpreterError) as exc:
            interp.run(code)
        assert exc.value.category == "runtime"
        assert exc.value.message == "undefined variable 'y'"

    def test_reusable_after_error(self, interp):
        with pytest.raises(InterpreterError):
            interp.run("BEGIN x := y END.")
        assert interp.run("BEGIN x := 42 END.") == {"x": 42}

    def test_unknown_node_visitor(self, interp):
        with pytest.raises(ValueError, match="no visitor for Node"):
            interp.visit(Node())


class TestCLI:

    def test_cli_success(self, tmp_path, capsys):
        p = tmp_path / "prog.pas"
        p.write_text("BEGIN\n    b := 2 / 2;\n    a := 1\nEND.", encoding="utf-8")
        code = main([str(p)])
        captured = capsys.readouterr()
        assert code == 0
        assert captured.err == ""
        assert captured.out == '{"a": 1, "b": 1.0}\n'
        assert json.loads(captured.out) == {"a": 1, "b": 1.0}

    def test_cli_runtime_error_format(self, tmp_path, capsys):
        p = tmp_path / "input.txt"
        p.write_text("BEGIN\n    x := y + 1\nEND.", encoding="utf-8")
        code = main([str(p)])
        captured = capsys.readouterr()
        assert code == 1
        assert captured.out == ""
        assert captured.err.strip() == f"{p}:2:10: runtime: undefined variable 'y'"

    def test_cli_missing_args(self, capsys):
        code = main([])
        captured = capsys.readouterr()
        assert code == 1
        assert "usage:" in captured.err

    def test_cli_missing_file(self, tmp_path, capsys):
        missing = tmp_path / "nope.pas"
        code = main([str(missing)])
        captured = capsys.readouterr()
        assert code == 1
        assert "cannot read file" in captured.err