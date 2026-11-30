"""Testes da classe BitDogLab que não precisam da placa (cache de entradas).

Com pytest:      python -m pytest tests/
Sem pytest:      python tests/test_board.py
"""

import os
import struct
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from bitdoglab import protocol
from bitdoglab.board import BitDogLab
from bitdoglab.video import FRAME_BYTES, rgb_to_vlsb


def _fake_board():
    board = BitDogLab.__new__(BitDogLab)
    board._state_lock = threading.Lock()
    board._init_state()
    board.mic_scale = 6000.0
    board.deadzone, board.invert_x, board.invert_y, board.swap_axes = 0.12, False, False, False
    return board


def _input(board, buttons=0, press=0, release=0, mic=0, jx=32768, jy=32768):
    payload = struct.pack(">BHHHBB", buttons, jx, jy, mic, press, release)
    board._handle_frame(protocol.CMD_INPUT_STATE, payload)


def test_edges_from_firmware_are_not_lost():
    board = _fake_board()
    _input(board, buttons=0, press=protocol.BTN_BIT_A, release=protocol.BTN_BIT_A)
    assert board.was_pressed("A")
    assert board.was_released("A")
    assert not board.was_pressed("A")
    assert board.held_ms("A") == 0.0


def test_transitions_without_edge_bytes_still_work():
    board = _fake_board()
    _input(board, buttons=protocol.BTN_BIT_B)
    assert board.is_pressed("B") and board.was_pressed("B")
    time.sleep(0.02)
    assert board.held_ms("B") >= 10
    _input(board, buttons=0)
    assert board.was_released("B") and not board.is_pressed("B")


def test_mic_level_and_threshold():
    board = _fake_board()
    assert board.get_mic_level() == 0.0 and not board.is_loud()
    _input(board, mic=1500)
    assert board.get_mic_raw() == 1500 and board.get_mic_level() == 0.25
    assert not board.is_loud() and board.is_loud(0.2)
    _input(board, mic=9000)
    assert board.get_mic_level() == 1.0 and board.is_loud()
    _input(board, mic=0)
    assert not board.is_loud(0.01)


def test_set_volume_curve():
    board = _fake_board()
    sent = []
    board._send = lambda cmd, payload=b"": sent.append(payload[0])
    for level in (0.0, 0.05, 0.3, 0.5, 1.0):
        board.set_volume(level)
    assert sent == [0, 1, 7, 32, 255], sent


def _notes_sent(board, notes):
    sent = []
    board._send_raw = sent.append
    board.play_notes(notes)
    payload = b"".join(p for _, p in protocol.FrameParser().feed(b"".join(sent)))
    return list(struct.iter_unpack(">HH", payload))


def test_repeated_notes_get_a_gap_without_changing_total_time():
    board = _fake_board()
    sent = _notes_sent(board, [("C4", 200), ("C4", 200), ("D4", 100)])
    assert sent == [(262, 180), (0, 20), (262, 200), (294, 100)]
    assert sum(ms for _, ms in sent) == 500


def test_sweeps_and_rests_are_not_split():
    board = _fake_board()
    steps = [(1000, 10), (1000, 10), (1050, 10)]
    assert _notes_sent(board, steps) == steps
    into_sweep = [(660, 100), (660, 5), (665, 5)]
    assert _notes_sent(board, into_sweep) == into_sweep
    assert _notes_sent(board, [(None, 100), (None, 100)]) == [(0, 100), (0, 100)]
    assert _notes_sent(board, [("C4", 200), ("D4", 200)]) == [(262, 200), (294, 200)]


def test_get_direction_with_hysteresis():
    board = _fake_board()
    _input(board, jx=0, jy=32768)
    assert board.get_direction() == "right"
    _input(board, jx=32768, jy=0)
    assert board.get_direction() == "up"
    _input(board, jx=0, jy=0)
    assert board.get_direction() == "up-right"
    assert board.get_direction(eight_way=False) in ("up", "right")
    assert board.get_direction() == "up-right"
    _input(board, jx=32768 - 14000, jy=32768)
    assert board.get_direction() == "up-right"
    _input(board, jx=32768, jy=32768)
    assert board.get_direction() is None
    _input(board, jx=32768 - 14000, jy=32768)
    assert board.get_direction() is None


def test_pong_carries_unique_id():
    board = _fake_board()
    board._pong = threading.Event()
    board._handle_frame(protocol.CMD_PONG, bytes((1,)) + bytes.fromhex("e66038b7134a5a2b"))
    assert board.firmware_version == 1
    assert board.unique_id == "e66038b7134a5a2b"


def test_auto_deteccao_ordena_pelo_numero_e_pula_porta_ocupada():
    from types import SimpleNamespace
    from bitdoglab import connection
    portas = [SimpleNamespace(device=d, vid=v) for d, v in
              (("COM19", 0x2E8A), ("COM3", 0), ("COM5", 0x2E8A))]
    abertas = []

    def serial_falso(porta, *a, **k):
        if porta == "COM5":
            raise connection.serial.SerialException("Access is denied")
        abertas.append(porta)
        return SimpleNamespace(reset_input_buffer=lambda: None)

    reais = connection.list_ports.comports, connection.serial.Serial
    connection.list_ports.comports, connection.serial.Serial = lambda: portas, serial_falso
    try:
        assert connection.find_ports() == ["COM5", "COM19"]
        board = _fake_board()
        board._explicit_port = board._serial_id = None
        board._parser, board._connected = protocol.FrameParser(), threading.Event()
        board._send_raw = board._on_connect = lambda *a: None
        board._open_port()
        assert board.port == "COM19" and abertas == ["COM19"]
        board._explicit_port = "COM5"
        try:
            board._open_port()
            assert False, "devia falhar"
        except connection.BitDogLabError as exc:
            assert "COM5" in str(exc)
    finally:
        connection.list_ports.comports, connection.serial.Serial = reais


def test_rgb_to_vlsb_pixels():
    rgb = bytearray(128 * 64 * 3)
    i = (9 * 128 + 3) * 3
    rgb[i:i + 3] = b"\xff\xff\xff"
    out = rgb_to_vlsb(bytes(rgb))
    assert len(out) == FRAME_BYTES
    assert out[(9 // 8) * 128 + 3] == 1 << (9 % 8)
    assert sum(out) == 1 << (9 % 8)
    gray = bytes([128]) * (128 * 64 * 3)
    lit = sum(bin(b).count("1") for b in rgb_to_vlsb(gray))
    assert 0.4 * 8192 < lit < 0.6 * 8192


def _run_all():
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok   %s" % name)
            except Exception as exc:
                failures += 1
                print("FALHOU %s: %r" % (name, exc))
    if failures:
        sys.exit("%d teste(s) falharam" % failures)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    _run_all()
