"""Testes do protocolo binário (rodam sem a placa).

Com pytest:      python -m pytest tests/
Sem pytest:      python tests/test_protocol.py
"""

import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from bitdoglab import protocol
from bitdoglab.notes import NOTES, note_to_freq


def test_build_frame_layout():
    frame = protocol.build_frame(protocol.CMD_SET_PIXEL, bytes((2, 3, 255, 0, 0)))
    assert frame[0] == protocol.SOF
    assert frame[1] == protocol.CMD_SET_PIXEL
    assert frame[2] == 5
    assert frame[3:8] == bytes((2, 3, 255, 0, 0))
    assert frame[8] == 0x01 ^ 0x05 ^ 0x02 ^ 0x03 ^ 0xFF


def test_roundtrip_all_commands():
    parser = protocol.FrameParser()
    cases = [
        (protocol.CMD_SET_PIXEL, bytes((0, 4, 10, 20, 30))),
        (protocol.CMD_DRAW_FRAME, bytes(range(75))),
        (protocol.CMD_FILL_MATRIX, bytes((1, 2, 3))),
        (protocol.CMD_CLEAR_MATRIX, b""),
        (protocol.CMD_SET_BRIGHTNESS, bytes((128,))),
        (protocol.CMD_SET_RGB, bytes((255, 0, 128))),
        (protocol.CMD_SET_VOLUME, bytes((64,))),
        (protocol.CMD_PLAY_TONE, struct.pack(">HH", 440, 500)),
        (protocol.CMD_PLAY_NOTES, struct.pack(">HHHH", 262, 200, 0, 100)),
        (protocol.CMD_STOP_TONE, b""),
        (protocol.CMD_PING, b""),
        (protocol.CMD_OLED_CLEAR, b""),
        (protocol.CMD_OLED_TEXT, bytes((0, 28)) + b"GAME OVER"),
        (protocol.CMD_OLED_SHOW, b""),
        (protocol.CMD_OLED_BITMAP, struct.pack(">H", 128) + bytes(range(128))),
        (protocol.CMD_INPUT_STATE, struct.pack(">BHHH", 0b1010, 100, 65000, 3200)),
        (protocol.CMD_INPUT_STATE, struct.pack(">BHHHBB", 0b1010, 100, 65000, 3200, 0x01, 0x04)),
        (protocol.CMD_PONG, bytes((6,)) + bytes(range(8))),
        (protocol.CMD_PONG, bytes((1,))),
    ]
    stream = b"".join(protocol.build_frame(c, p) for c, p in cases)
    assert parser.feed(stream) == cases
    assert parser.frames_ok == len(cases)
    assert parser.frames_bad == 0


def test_payload_may_contain_sof_and_ctrl_c():
    parser = protocol.FrameParser()
    payload = bytes((protocol.SOF, 0x03, protocol.SOF, 0x00, 0x03))
    frame = protocol.build_frame(protocol.CMD_SET_PIXEL, payload)
    assert parser.feed(frame) == [(protocol.CMD_SET_PIXEL, payload)]


def test_fragmented_byte_by_byte():
    parser = protocol.FrameParser()
    frame = protocol.build_frame(protocol.CMD_PLAY_TONE, struct.pack(">HH", 880, 100))
    results = []
    for i in range(len(frame)):
        results += parser.feed(frame[i:i + 1])
    assert results == [(protocol.CMD_PLAY_TONE, struct.pack(">HH", 880, 100))]


def test_garbage_before_sof_is_ignored():
    parser = protocol.FrameParser()
    frame = protocol.build_frame(protocol.CMD_PING)
    stream = bytes((0x00, 0xFF, 0x42, 0x13)) + frame
    assert parser.feed(stream) == [(protocol.CMD_PING, b"")]


def test_corrupted_checksum_discarded_then_resync():
    parser = protocol.FrameParser()
    good = protocol.build_frame(protocol.CMD_FILL_MATRIX, bytes((9, 9, 9)))
    bad = bytearray(protocol.build_frame(protocol.CMD_FILL_MATRIX, bytes((1, 2, 3))))
    bad[4] ^= 0xFF
    frames = parser.feed(bytes(bad) + good)
    assert frames == [(protocol.CMD_FILL_MATRIX, bytes((9, 9, 9)))]
    assert parser.frames_bad == 1
    assert parser.frames_ok == 1


def test_truncated_frame_then_recovery():
    parser = protocol.FrameParser()
    truncated = protocol.build_frame(protocol.CMD_DRAW_FRAME, bytes(75))[:20]
    good = protocol.build_frame(protocol.CMD_PING)
    frames = parser.feed(truncated + good * 30)
    assert (protocol.CMD_PING, b"") in frames
    assert parser.frames_bad >= 1


def test_reset_discards_partial_frame():
    parser = protocol.FrameParser()
    frame = protocol.build_frame(protocol.CMD_PING)
    parser.feed(frame[:2])
    parser.reset()
    assert parser.feed(frame) == [(protocol.CMD_PING, b"")]


def test_build_frame_validates():
    try:
        protocol.build_frame(protocol.CMD_DRAW_FRAME, bytes(256))
    except ValueError:
        pass
    else:
        raise AssertionError("payload > 255 deveria lançar ValueError")
    try:
        protocol.build_frame(300)
    except ValueError:
        pass
    else:
        raise AssertionError("cmd > 255 deveria lançar ValueError")


def test_notes_table():
    assert NOTES["A4"] == 440
    assert NOTES["C4"] == 262
    assert note_to_freq("a4") == 440
    assert note_to_freq("C#4") == note_to_freq("Db4")
    assert note_to_freq(1000) == 1000
    assert note_to_freq(None) == 0
    assert note_to_freq(0) == 0
    try:
        note_to_freq("H9")
    except ValueError:
        pass
    else:
        raise AssertionError("nota inválida deveria lançar ValueError")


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
