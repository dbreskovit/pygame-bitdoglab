"""Biblioteca de efeitos sonoros e melodias para o buzzer da BitDogLab."""

import re

_TUNE_RE = re.compile(r"^([a-g](?:#|b)?|r)(\d)?(?::(\d+))?$")


def microbit_tune(tune, bpm=120, ticks=4):
    """Converte uma melodia na notação do micro:bit para ``[(nota, ms), ...]``."""
    tick_ms = 60000.0 / (bpm * ticks)
    octave, duration = 4, 4
    out = []
    for token in tune.split():
        m = _TUNE_RE.match(token)
        if not m:
            raise ValueError("nota inválida na melodia: %r" % (token,))
        name, oct_s, dur_s = m.groups()
        if oct_s:
            octave = int(oct_s)
        if dur_s:
            duration = int(dur_s)
        note = None if name == "r" else "%s%d" % (name.upper(), octave)
        out.append((note, int(round(duration * tick_ms))))
    return out


def sweep(f0, f1, ratio, step_ms):
    """Varredura geométrica de f0 até f1 (multiplica por ``ratio`` a cada passo)."""
    out = []
    f = float(f0)
    if ratio > 1:
        while f < f1:
            out.append((int(f), step_ms))
            f *= ratio
    else:
        while f > f1:
            out.append((int(f), step_ms))
            f *= ratio
    return out


def ramp(f0, f1, step, step_ms):
    """Varredura linear de f0 até f1 em passos de ``step`` Hz."""
    return [(f, step_ms) for f in range(f0, f1, step)]


#: Efeitos curtos, para eventos de jogo. Chave -> lista de (nota, ms).
SFX = {
    "start": [("C4", 90), ("E4", 90), ("G4", 90), ("C5", 180)],
    "level_up": [("C5", 70), ("E5", 70), ("G5", 70), ("C6", 140)],
    "hurt": [("A3", 100), ("F3", 180)],
    "game_over": [("C5", 150), ("G4", 150), ("E4", 150), ("C4", 400)],
    "select": [("E6", 40), ("G6", 60)],
    "menu": [("C6", 30)],
    "error": [("G3", 150), (None, 50), ("G3", 150)],
    "laser": sweep(1800, 300, 0.8, 10),
    # --- bboyho / bikeshedeffect ---
    "coin": [("B5", 100), ("E6", 400)],
    "one_up": [("E6", 130), ("G6", 130), ("E7", 130), ("C7", 130), ("D7", 130), ("G7", 125)],
    "fireball": [("G4", 35), ("G5", 35), ("G6", 35)],
    # --- micro:bit (MIT) ---
    "ba_ding": microbit_tune("b5:1 e6:3"),
    "wawawawaa": microbit_tune("e3:3 r:1 d#:3 r:1 d:4 r:1 c#:8"),
    "jump_up": microbit_tune("c5:1 d e f g"),
    "jump_down": microbit_tune("g5:1 f e d c"),
    "power_up": microbit_tune("g4:1 c5 e g:2 e:1 g:3"),
    "power_down": microbit_tune("g5:1 d# c g4:2 b:1 c5:3"),
    # --- BitDogLab ---
    "beep": [(1000, 200)],
    "star_trek": [(1000, 100), (None, 50), (1500, 100), (None, 50), (2000, 100)],
    "door_swish": ramp(1000, 2000, 50, 5) + ramp(2000, 1000, -50, 5),
    "r2d2": [(4000, 100), (None, 200), (5000, 150), (None, 200), (4500, 120)],
    "triple_zero": [(440, 100), (554, 100), (660, 100)] + ramp(660, 880, 5, 5) + [(880, 300)],
    "explosion": ramp(2000, 50, -50, 5) + [(50, 100), (None, 100)] * 5,
    "l3_37": [(f, 100) for f in (440, 392, 440, 392, 587, 493, 587, 523)],
    # --- ArduinoAlarms ---
    "zap": sweep(3000, 40, 0.93, 10),
    "zap2": [n for f, ms in sweep(3000, 10, 0.85, 5) for n in ((2 * f, 5), (f, 5))],
    "siren": ramp(1000, 2600, 32, 4) + ramp(2600, 1000, -32, 4),
    "fall": sweep(2000, 500, 0.97, 6),
    "rise": sweep(500, 1500, 1.012, 20),
    "twotone": [(1500, 800), (1000, 800)],
}

#: Melodias embutidas do micro:bit (MIT). Chave -> lista de (nota, ms).
MELODIES = {
    "dadadadum": microbit_tune("r4:2 g g g eb:8 r:2 f f f d:8"),
    "entertainer": microbit_tune(
        "d4:1 d# e c5:2 e4:1 c5:2 e4:1 c5:3 c:1 d d# e c d e:2 b4:1 d5:2 c:4"
    ),
    "prelude": microbit_tune(
        "c4:1 e g c5 e g4 c5 e c4 e g c5 e g4 c5 e c4 d g d5 f g4 d5 f c4 d g d5 f "
        "g4 d5 f b3 d4 g d5 f g4 d5 f b3 d4 g d5 f g4 d5 f c4 e g c5 e g4 c5 e c4 e "
        "g c5 e g4 c5 e"
    ),
    "ode": microbit_tune(
        "e4 e f g g f e d c c d e e:6 d:2 d:8 e:4 e f g g f e d c c d e d:6 c:2 c:8"
    ),
    "nyan": microbit_tune(
        "f#5:2 g# c#:1 d#:2 b4:1 d5:1 c# b4:2 b c#5 d d:1 c# b4:1 c#5:1 d# f# g# d# "
        "f# c# d b4 c#5 b4 d#5:2 f# g#:1 d# f# c# d# b4 d5 d# d c# b4 c#5 d:2 b4:1 "
        "c#5 d# f# c# d c# b4 c#5:2 b4 c#5 b4 f#:1 g# b:2 f#:1 g# b c#5 d# b4 e5 d# "
        "e f# b4:2 b f#:1 g# b f# e5 d# c# b4 f# d# e f# b:2 f#:1 g# b:2 f#:1 g# b "
        "b c#5 d# b4 f# g# f# b:2 b:1 a# b f# g# b e5 d# e f# b4:2 c#5"
    ),
    "ringtone": microbit_tune("c4:1 d e:2 g d:1 e f:2 a e:1 f g:2 b c5:4"),
    "funk": microbit_tune("c2:2 c d# c:1 f:2 c:1 f:2 f# g c c g c:1 f#:2 c:1 f#:2 f d#"),
    "blues": microbit_tune(
        "c2:2 e g a a# a g e c2:2 e g a a# a g e f a c3 d d# d c a2 c2:2 e g a a# a "
        "g e g b d3 f f2 a c3 d# c2:2 e g e g f e d"
    ),
    "birthday": microbit_tune(
        "c4:3 c:1 d:4 c:4 f e:8 c:3 c:1 d:4 c:4 g f:8 c:3 c:1 c5:4 a4 f e d a#:3 "
        "a#:1 a:4 f g f:8"
    ),
    "wedding": microbit_tune(
        "c4:4 f:3 f:1 f:8 c:4 g:3 e:1 f:8 c:4 f:3 a:1 c5:4 a4:3 f:1 f:4 e:3 f:1 g:8"
    ),
    "funeral": microbit_tune("c3:4 c:3 c:1 c:4 d#:3 d:1 d:3 c:1 c:3 b2:1 c3:4"),
    "punchline": microbit_tune("c4:3 g3:1 f# g g#:3 g r b c4"),
    "python": microbit_tune(
        "d5:1 b4 r b b a# b g5 r d d r b4 c5 r c c r d e:5 c:1 a4 r a a g# a f#5 r "
        "e e r c b4 r b b r c5 d:5 d:1 b4 r b b a# b b5 r g g r d c# r a a r a a:5 "
        "g:1 f#:2 a:1 a g# a e:2 a:1 a g# a d r c# d r c# d:2 r:3"
    ),
    "baddy": microbit_tune("c3:3 r d:2 d# r c r f#:8"),
    "chase": microbit_tune(
        "a4:1 b c5 b4 a:2 r a:1 b c5 b4 a:2 r a:2 e5 d# e f e d# e b4:1 c5 d c b4:2 "
        "r b:1 c5 d c b4:2 r b:2 e5 d# e f e d# e"
    ),
}


def get(name):
    """Retorna a sequência de notas do efeito ou melodia ``name``."""
    key = str(name).lower()
    if key in SFX:
        return SFX[key]
    if key in MELODIES:
        return MELODIES[key]
    raise ValueError(
        "efeito desconhecido: %r. SFX: %s. Melodias: %s"
        % (name, ", ".join(sorted(SFX)), ", ".join(sorted(MELODIES)))
    )
