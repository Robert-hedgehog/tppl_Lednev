import os
import pytest

import threading
from glow import GlowError, Interpreter
from glow.device import DeviceClient, SerialTransport, build_frame, scale_channel
from glow.lexer import Lexer
from glow.nodes import Node
from glow.token import Token, TokenType
from main import main


@pytest.fixture
def interp():
    return Interpreter()


class FakeTransport:
    def __init__(self, responses: list[str]) -> None:
        self.sent: list[str] = []
        self._responses = list(responses)
        self.closed = False

    def write_line(self, data: str) -> None:
        self.sent.append(data)

    def read_line(self, timeout: float = 1.0) -> str:
        return self._responses.pop(0)

    def close(self) -> None:
        self.closed = True


class TestLexerAndTokens:
    def test_tokenize_valid_program(self):
        code = """
        // comment
        leds 2;
        set 0 color #ff00aa;
        set all brightness 50%;
        wait 500ms;
        wait 1s;
        """
        tokens = Lexer().tokenize(code)
        types = [t.type_ for t in tokens]
        assert types == [
            TokenType.LEDS, TokenType.INTEGER, TokenType.SEMI,
            TokenType.SET, TokenType.INTEGER, TokenType.COLOR, TokenType.COLOR_LITERAL, TokenType.SEMI,
            TokenType.SET, TokenType.ALL, TokenType.BRIGHTNESS, TokenType.INTEGER, TokenType.PERCENT, TokenType.SEMI,
            TokenType.WAIT, TokenType.INTEGER, TokenType.MS, TokenType.SEMI,
            TokenType.WAIT, TokenType.INTEGER, TokenType.S, TokenType.SEMI,
            TokenType.EOF,
        ]
        assert tokens[6].value == "#FF00AA"

    def test_token_repr(self):
        tok = Token(TokenType.LEDS, "leds", 1, 1)
        assert repr(tok) == "Token(LEDS, 'leds', 1:1)"

    @pytest.mark.parametrize(
        "code",
        [
            "leds 1; set 0 color #FF000;",
            "leds 1; set 0 color #FF00001;",
            "leds 1; set 0 color #GGGGGG;",
            "leds 1; set 0 color #;",
        ],
        ids=["too_short", "too_long", "non_hex", "empty_hash"],
    )
    def test_invalid_color_literal(self, interp, code):
        with pytest.raises(GlowError) as exc:
            interp.run(code)
        assert exc.value.category == "lexical"

    def test_unknown_keyword_and_uppercase(self, interp):
        with pytest.raises(GlowError) as exc:
            interp.run("LEDS 1;")
        assert exc.value.category == "lexical"

    def test_unexpected_symbol_and_single_slash(self, interp):
        with pytest.raises(GlowError) as exc:
            interp.run("leds 1; /")
        assert exc.value.category == "lexical"
        assert (exc.value.line, exc.value.col) == (1, 9)


class TestParser:
    def test_syntax_error_with_position(self, interp):
        code = "leds 2;\nset 0 color #FF0000\non 0;"
        with pytest.raises(GlowError) as exc:
            interp.run(code)
        assert exc.value.category == "syntax"
        assert (exc.value.line, exc.value.col) == (3, 1)

    def test_unclosed_repeat_block(self, interp):
        code = "leds 1;\nrepeat 2 {\n  on 0;\n"
        with pytest.raises(GlowError) as exc:
            interp.run(code)
        assert exc.value.category == "syntax"
        assert "unclosed block" in exc.value.message

    @pytest.mark.parametrize(
        "code",
        [
            "leds 1; set color #000000;",
            "leds 1; set 0 all #000000;",
            "leds 1; wait 10 20;",
            "leds 1; 123;",
            "leds 1; wait 10",
        ],
        ids=["bad_target", "bad_set_prop", "bad_time_unit", "bad_stmt", "eof_in_wait"],
    )
    def test_various_syntax_errors(self, interp, code):
        with pytest.raises(GlowError) as exc:
            interp.run(code)
        assert exc.value.category == "syntax"


class TestSemantics:
    def test_out_of_range_led_index(self, interp):
        with pytest.raises(GlowError) as exc:
            interp.run("leds 3;\non 5;")
        assert exc.value.category == "semantic"
        assert "Строка 2: индекс светодиода 5 вне диапазона 0..2" in exc.value.messages

    def test_invalid_brightness(self, interp):
        with pytest.raises(GlowError) as exc:
            interp.run("leds 2;\nset 0 brightness 150%;")
        assert exc.value.category == "semantic"
        assert "Строка 2: яркость 150% вне диапазона 0-100%" in exc.value.messages

    def test_multiple_semantic_errors_on_one_line(self, interp):
        code = "leds 3;\nset 5 brightness 150%;"
        with pytest.raises(GlowError) as exc:
            interp.run(code)
        assert exc.value.messages == [
            "Строка 2: индекс светодиода 5 вне диапазона 0..2",
            "Строка 2: яркость 150% вне диапазона 0-100%",
        ]

    def test_non_positive_leds_and_duration_limit(self, interp):
        with pytest.raises(GlowError) as exc:
            interp.run("leds 0;\nwait 9999999s;")
        assert len(exc.value.messages) == 2

    def test_repeat_zero_body_is_still_checked(self, interp):
        code = "leds 2;\nrepeat 0 {\n  off 9;\n}"
        with pytest.raises(GlowError) as exc:
            interp.run(code)
        assert "Строка 3: индекс светодиода 9 вне диапазона 0..1" in exc.value.messages


class TestSimulation:
    def test_trace_example_from_spec(self, interp):
        code = """
        leds 1;
        set 0 color #FF0000;
        on 0;
        wait 500ms;
        off 0;
        """
        trace, total_ms = interp.run(code)
        assert trace == [
            "0ms: LED 0 off, color #000000, brightness 100%",
            "0ms: LED 0 off, color #FF0000, brightness 100%",
            "0ms: LED 0 on, color #FF0000, brightness 100%",
            "500ms: LED 0 off, color #FF0000, brightness 100%",
        ]
        assert total_ms == 500

    def test_color_and_brightness_preserved_after_off_and_on(self, interp):
        code = """
        leds 1;
        set 0 color #123456;
        set 0 brightness 40%;
        on 0;
        off 0;
        on 0;
        """
        trace, _ = interp.run(code)
        assert trace[-1] == "0ms: LED 0 on, color #123456, brightness 40%"

    def test_repeat_zero_and_nested_loops_and_time(self, interp):
        code = """
        leds 1;
        repeat 0 {
            on 0;
            wait 1s;
        }
        repeat 2 {
            repeat 3 {
                wait 100ms;
            }
            wait 1s;
        }
        """
        trace, total_ms = interp.run(code)
        assert len(trace) == 1
        assert total_ms == 2600

    def test_all_target_and_blink_example(self, interp):
        code = """
        leds 8;
        set all color #FF0000;
        set all brightness 50%;
        repeat 3 {
          on all;
          wait 500ms;
          off all;
          wait 500ms;
        }
        """
        trace, total_ms = interp.run(code)
        assert total_ms == 3000
        assert len(trace) == 9 * 8
        assert trace[8] == "0ms: LED 0 off, color #FF0000, brightness 100%"
        assert trace[24] == "0ms: LED 0 on, color #FF0000, brightness 50%"
        assert trace[-1] == "2500ms: LED 7 off, color #FF0000, brightness 50%"

    def test_unknown_node_visitor(self, interp):
        with pytest.raises(ValueError, match="no visitor for Node"):
            interp.visit(Node())


class TestDeviceProtocol:
    def test_brightness_ceil_and_frame_format(self):
        assert scale_channel(255, 50) == 128
        assert scale_channel(1, 1) == 1
        assert scale_channel(255, 0) == 0

    def test_build_frame_pads_to_8_leds(self, interp):
        code = "leds 1; set 0 color #FF0000; set 0 brightness 50%; on 0;"
        transport = FakeTransport(["READY", "OK", "OK", "OK", "OK"])
        client = DeviceClient(transport)
        sleeps: list[float] = []
        interp.run("leds 1; set 0 color #FF0000; set 0 brightness 50%; on 0; wait 200ms;", device=client, sleep_fn=sleeps.append)
        assert sleeps == [0.2]
        assert len(transport.sent) == 4
        assert transport.sent[0] == "F" + "000000" * 8
        assert transport.sent[-1] == "F" + "800000" + "000000" * 7
        assert len(transport.sent[-1]) == 49

    def test_device_err_and_unexpected_response(self):
        client_err = DeviceClient(FakeTransport(["ERR"]))
        with pytest.raises(GlowError, match="device rejected frame"):
            client_err.send_leds([])

        client_bad = DeviceClient(FakeTransport(["WHAT"]))
        with pytest.raises(GlowError, match="unexpected device response"):
            client_bad.send_leds([])

        client_stuck = DeviceClient(FakeTransport(["READY", "READY"]))
        with pytest.raises(GlowError, match="did not acknowledge"):
            client_stuck.send_leds([])

    def test_device_more_than_8_leds_error(self, interp):
        client = DeviceClient(FakeTransport([]))
        with pytest.raises(GlowError, match="at most 8 LEDs"):
            interp.run("leds 9;", device=client)

    def test_serial_transport_over_pty(self):
        master_fd, slave_fd = os.openpty()
        slave_path = os.ttyname(slave_fd)
        transport = SerialTransport(slave_path)
        try:
            os.write(master_fd, b"READY\r\n")
            assert transport.read_line(timeout=1.0) == "READY"
            frame = build_frame([])
            transport.write_line(frame)
            received = os.read(master_fd, 64).decode("utf-8").strip()
            assert received == frame
            os.write(master_fd, b"OK\n")
            assert transport.read_line(timeout=1.0) == "OK"
            with pytest.raises(GlowError, match="device timeout"):
                transport.read_line(timeout=0.02)
        finally:
            transport.close()
            os.close(slave_fd)
            os.close(master_fd)


class TestCLI:
    def test_cli_simulation_success(self, tmp_path, capsys):
        p = tmp_path / "prog.glow"
        p.write_text("leds 1;\nset 0 color #FF0000;\non 0;\nwait 500ms;\noff 0;", encoding="utf-8")
        assert main([str(p)]) == 0
        out = capsys.readouterr().out
        assert "500ms: LED 0 off, color #FF0000, brightness 100%" in out
        assert "Время завершения программы 500 ms." in out

    def test_cli_device_mode_over_pty(self, tmp_path, capsys):
        master_fd, slave_fd = os.openpty()
        slave_path = os.ttyname(slave_fd)
        p = tmp_path / "prog.glow"
        p.write_text("leds 1; wait 0ms;", encoding="utf-8")

        def fake_simulator():
            os.write(master_fd, b"READY\n")
            os.read(master_fd, 64)
            os.write(master_fd, b"OK\n")

        t = threading.Thread(target=fake_simulator, daemon=True)
        t.start()
        try:
            assert main([str(p), "--device", slave_path]) == 0
            assert "Выполнено на устройстве за 0 ms." in capsys.readouterr().out
        finally:
            t.join(timeout=1.0)
            os.close(slave_fd)
            os.close(master_fd)

    def test_cli_errors(self, tmp_path, capsys):
        assert main([]) == 2
        assert main([str(tmp_path / "missing.glow")]) == 1
        assert "cannot read file" in capsys.readouterr().err

        bad = tmp_path / "bad.glow"
        bad.write_text("leds 3;\nset 5 brightness 150%;", encoding="utf-8")
        assert main([str(bad)]) == 1
        err = capsys.readouterr().err
        assert "Строка 2: индекс светодиода 5 вне диапазона 0..2" in err
        assert "Строка 2: яркость 150% вне диапазона 0-100%" in err