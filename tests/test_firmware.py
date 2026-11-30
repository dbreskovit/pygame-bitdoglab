"""Debounce dos botões do firmware, sem placa: roda o trecho real de firmware/main.py.

Com pytest:      python -m pytest tests/
Sem pytest:      python tests/test_firmware.py
"""

import os

_MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "main.py")


class _Clock:
    def __init__(self):
        self.ms = 1000

    def ticks_ms(self):
        return self.ms

    def ticks_add(self, t, delta):
        return t + delta

    def ticks_diff(self, a, b):
        return a - b


class _Pin:
    """Ativo-baixo, como os pull-ups da placa: value() == 0 é pressionado."""

    def __init__(self):
        self.down = False

    def value(self):
        return 0 if self.down else 1


def _firmware(**overrides):
    """Executa só o bloco dos botões do main.py, com relógio e pinos falsos."""
    with open(_MAIN, encoding="utf-8") as fh:
        src = fh.read()
    block = src[src.index("DEBOUNCE_MS = "):src.index("def send_input_state(")]
    ns = {"time": _Clock(), "btn_a": _Pin(), "btn_b": _Pin(), "btn_c": _Pin(), "btn_joy": _Pin()}
    exec(block, ns)
    ns.update(overrides)
    return ns


def _play(ns, levels):
    """Avança 1 ms por nível do botão A (como o laço do firmware); acumula as bordas."""
    press = release = 0
    for down in levels:
        ns["btn_a"].down = bool(down)
        ns["buttons_tick"]()
        press += ns["edge_press"] & 1
        release += ns["edge_release"] & 1
        ns["edge_press"] = ns["edge_release"] = 0
        ns["time"].ms += 1
    return press, release


def test_press_bounce_counts_once():
    ns = _firmware()
    assert _play(ns, [1, 0, 1, 0, 1, 1, 1] + [1] * 20) == (1, 0)
    assert ns["btn_state"] & 1


def test_release_bounce_does_not_fake_a_press():
    ns = _firmware()
    _play(ns, [1] * 30)
    assert _play(ns, [0, 1, 0, 1, 0, 0] + [0] * 20) == (0, 1)
    assert not ns["btn_state"] & 1


def test_short_touch_still_reports_both_edges():
    ns = _firmware()
    assert _play(ns, [1] * 5 + [0] * 20) == (1, 1)
    assert not ns["btn_state"] & 1


def test_buttons_are_debounced_independently():
    ns = _firmware()
    ns["btn_a"].down = True
    ns["buttons_tick"]()
    ns["time"].ms += 1
    ns["btn_b"].down = True
    ns["buttons_tick"]()
    assert ns["edge_press"] == 0x03 and ns["btn_state"] == 0x03


def test_sim_input_goes_through_debounce_and_expires():
    ns = _firmware(sim_buttons=0x01, sim_end=1030)
    press = release = 0
    for _ in range(60):
        ns["buttons_tick"]()
        press += ns["edge_press"] & 1
        release += ns["edge_release"] & 1
        ns["edge_press"] = ns["edge_release"] = 0
        ns["time"].ms += 1
    assert (press, release) == (1, 1)
    assert ns["sim_buttons"] == 0 and not ns["btn_state"] & 1


def test_protocol_constants_mirror_the_host():
    """Os CMD_* do firmware têm de ser os mesmos de src/bitdoglab/protocol.py."""
    import re
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(_MAIN), "..", "src"))
    from bitdoglab import protocol
    with open(_MAIN, encoding="utf-8") as fh:
        fw = dict(re.findall(r"^(CMD_\w+) = (0x[0-9A-Fa-f]+)$", fh.read(), re.M))
    host = {k: v for k, v in vars(protocol).items() if k.startswith("CMD_")}
    assert {k: int(v, 16) for k, v in fw.items()} == host


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok   %s" % name)
