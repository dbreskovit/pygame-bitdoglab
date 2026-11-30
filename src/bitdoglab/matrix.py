"""Imagens e animações prontas para a matriz de LEDs 5x5."""

import colorsys
import random
import threading

Black = (0, 0, 0)

_LED_MATRIX = (
    (24, 23, 22, 21, 20),
    (15, 16, 17, 18, 19),
    (14, 13, 12, 11, 10),
    (5, 6, 7, 8, 9),
    (4, 3, 2, 1, 0),
)


def _from_physical(colors):
    """Lista de 25 cores na ordem física (np[i]) -> ordem de tela (y*5+x)."""
    return [colors[_LED_MATRIX[i // 5][i % 5]] for i in range(25)]


IMAGES = {
    # --- micro:bit (MIT) ---
    "HEART": "01010:11111:11111:01110:00100",
    "HEART_SMALL": "00000:01010:01110:00100:00000",
    "HAPPY": "00000:01010:00000:10001:01110",
    "SMILE": "00000:00000:00000:10001:01110",
    "SAD": "00000:01010:00000:01110:10001",
    "CONFUSED": "00000:01010:00000:01010:10101",
    "ANGRY": "10001:01010:00000:11111:10101",
    "ASLEEP": "00000:11011:00000:01110:00000",
    "SURPRISED": "01010:00000:00100:01010:00100",
    "SILLY": "10001:00000:11111:00101:00111",
    "FABULOUS": "11111:11011:00000:01010:01110",
    "MEH": "01010:00000:00010:00100:01000",
    "YES": "00000:00001:00010:10100:01000",
    "NO": "10001:01010:00100:01010:10001",
    "CLOCK12": "00100:00100:00100:00000:00000",
    "CLOCK1": "00010:00010:00100:00000:00000",
    "CLOCK2": "00000:00011:00100:00000:00000",
    "CLOCK3": "00000:00000:00111:00000:00000",
    "CLOCK4": "00000:00000:00100:00011:00000",
    "CLOCK5": "00000:00000:00100:00010:00010",
    "CLOCK6": "00000:00000:00100:00100:00100",
    "CLOCK7": "00000:00000:00100:01000:01000",
    "CLOCK8": "00000:00000:00100:11000:00000",
    "CLOCK9": "00000:00000:11100:00000:00000",
    "CLOCK10": "00000:11000:00100:00000:00000",
    "CLOCK11": "01000:01000:00100:00000:00000",
    "ARROW_N": "00100:01110:10101:00100:00100",
    "ARROW_NE": "00111:00011:00101:01000:10000",
    "ARROW_E": "00100:00010:11111:00010:00100",
    "ARROW_SE": "10000:01000:00101:00011:00111",
    "ARROW_S": "00100:00100:10101:01110:00100",
    "ARROW_SW": "00001:00010:10100:11000:11100",
    "ARROW_W": "00100:01000:11111:01000:00100",
    "ARROW_NW": "11100:11000:10100:00010:00001",
    "TRIANGLE": "00000:00100:01010:11111:00000",
    "TRIANGLE_LEFT": "10000:11000:10100:10010:11111",
    "CHESSBOARD": "01010:10101:01010:10101:01010",
    "DIAMOND": "00100:01010:10001:01010:00100",
    "DIAMOND_SMALL": "00000:00100:01010:00100:00000",
    "SQUARE": "11111:10001:10001:10001:11111",
    "SQUARE_SMALL": "00000:01110:01010:01110:00000",
    "RABBIT": "10100:10100:11110:11010:11110",
    "COW": "10001:10001:11111:01110:00100",
    "MUSIC_CROTCHET": "00100:00100:00100:11100:11100",
    "MUSIC_QUAVER": "00100:00110:00101:11100:11100",
    "MUSIC_QUAVERS": "01111:01001:01001:11011:11011",
    "PITCHFORK": "10101:10101:11111:00100:00100",
    "XMAS": "00100:01110:00100:01110:11111",
    "PACMAN": "01111:11010:11100:11110:01111",
    "TARGET": "00100:01110:11011:01110:00100",
    "TSHIRT": "11011:11111:01110:01110:01110",
    "ROLLERSKATE": "00011:00011:11111:11111:01010",
    "DUCK": "01100:11100:01111:01110:00000",
    "HOUSE": "00100:01110:11111:01110:01010",
    "TORTOISE": "00000:01110:11111:01010:00000",
    "BUTTERFLY": "11011:11111:00100:11111:11011",
    "STICKFIGURE": "00100:11111:00100:01010:10001",
    "GHOST": "11111:10101:11111:11111:10101",
    "SWORD": "00100:00100:00100:01110:00100",
    "GIRAFFE": "11000:01000:01000:01110:01010",
    "SKULL": "01110:10101:11111:01110:01110",
    "UMBRELLA": "01110:11111:00100:10100:01100",
    "SNAKE": "11000:11011:01010:01110:00000",
    "SCISSORS": "11001:11010:00100:11010:11001",
    # --- dígitos (fonte 3x5 centralizada), deste projeto ---
    "0": "01110:01010:01010:01010:01110",
    "1": "00100:01100:00100:00100:01110",
    "2": "01110:00010:01110:01000:01110",
    "3": "01110:00010:01110:00010:01110",
    "4": "01010:01010:01110:00010:00010",
    "5": "01110:01000:01110:00010:01110",
    "6": "01110:01000:01110:01010:01110",
    "7": "01110:00010:00010:00010:00010",
    "8": "01110:01010:01110:01010:01110",
    "9": "01110:01010:01110:00010:01110",
}

# As máscaras acima são 0/1; na notação do micro:bit 9 é o brilho máximo.
IMAGES = {k: v.replace("1", "9") for k, v in IMAGES.items()}

# --- Quadros coloridos do programa de teste da BitDogLab (ordem física) ---
_R, _B, _W, _C, _K = (255, 0, 0), (0, 0, 255), (255, 255, 255), (0, 255, 255), Black
IMAGES["smile_bdl"] = _from_physical([
    _K, _B, _B, _B, _K,
    _B, _K, _K, _K, _B,
    _K, _K, _K, _K, _K,
    _K, _C, _K, _C, _K,
    _K, _K, _K, _K, _K,
])
_EXPLOSION = [_from_physical(f) for f in (
    [_K] * 12 + [_R] + [_K] * 12,
    [_K, _K, _K, _K, _K, _K, _K, _R, _K, _K, _K, _R, _B, _R, _K, _K, _K, _R, _K, _K, _K, _K, _K, _K, _K],
    [_K, _K, _R, _K, _K, _K, _R, _B, _R, _K, _R, _B, _W, _B, _R, _K, _R, _B, _R, _K, _K, _K, _R, _K, _K],
    [_K, _R, _R, _R, _K, _R, _B, _W, _B, _R, _R, _W, _W, _W, _R, _R, _B, _W, _B, _R, _K, _R, _R, _R, _K],
    [_K, _W, _W, _W, _K, _W, _W, _W, _W, _W, _W, _W, _K, _W, _W, _W, _W, _W, _W, _W, _K, _W, _W, _W, _K],
    [_K, _W, _W, _W, _K, _W, _K, _K, _K, _W, _W, _K, _K, _K, _W, _W, _K, _K, _K, _W, _K, _W, _W, _W, _K],
    [_K, _W, _K, _W, _K, _W, _K, _K, _K, _W, _K, _K, _K, _K, _K, _W, _K, _K, _K, _W, _K, _W, _K, _W, _K],
)]


def _heartbeat():
    """Traçado de ECG ponto a ponto (com rastro esmaecendo) e depois o coração."""
    trace = _from_physical(list(range(25)))
    seq = [trace.index(i) for i in (14, 6, 12, 17, 21, 10)]
    frame = [Black] * 25
    out = []
    for k, cell in enumerate(seq):
        frame[cell] = (255, 0, 0)
        dim = 255 // (len(seq) - k)
        for old in seq[:k]:
            frame[old] = (max(frame[old][0] - dim, 0), 0, 0)
        out.append((list(frame), 300 - 50 * k))
    out[-1] = (out[-1][0], 350)
    out.append((Black25(), 200))
    out.append(("HEART", 400))
    return out


def Black25():
    return [Black] * 25


def _rainbow(n=24, ms=60):
    out = []
    for t in range(n):
        frame = []
        for i in range(25):
            h = ((i // 5 + i % 5) / 8.0 + t / float(n)) % 1.0
            frame.append(tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h, 1, 1)))
        out.append((frame, ms))
    return out


def _heart_pulse(ms=60):
    levels = list(range(1, 10)) + list(range(9, 0, -1))
    return [(IMAGES["HEART"].replace("9", str(l)), ms) for l in levels]


def _rain(n=20, ms=80, seed=1):
    rng = random.Random(seed)
    offsets = [rng.randrange(8) for _ in range(5)]
    out = []
    for t in range(n):
        frame = Black25()
        for x in range(5):
            head = (t + offsets[x]) % 8
            for tail in range(3):
                y = head - tail
                if 0 <= y < 5:
                    v = 255 >> tail
                    frame[y * 5 + x] = (0, v // 3, v)
        out.append((frame, ms))
    return out


def _fire(n=16, ms=80, seed=2):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        frame = []
        for i in range(25):
            heat = (i // 5 + 1) / 5.0 * rng.uniform(0.4, 1.0)
            frame.append((int(255 * heat), int(120 * heat * heat), 0))
        out.append((frame, ms))
    return out


def _sparkle(n=16, ms=80, seed=3):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        frame = Black25()
        for cell in rng.sample(range(25), 4):
            v = rng.choice((90, 160, 255))
            frame[cell] = (v, v, v)
        out.append((frame, ms))
    return out


#: Nome -> lista de (imagem, ms). Máscaras são coloridas em play_animation().
ANIMATIONS = {
    "clock": [("CLOCK%d" % h, 80) for h in (12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11)],
    "arrows": [("ARROW_%s" % d, 120) for d in ("N", "NE", "E", "SE", "S", "SW", "W", "NW")],
    "heart_pulse": _heart_pulse(),
    "countdown": [("3", 1000), ("2", 1000), ("1", 1000)],
    "rainbow": _rainbow(),
    "rain": _rain(),
    "fire": _fire(),
    "sparkle": _sparkle(),
    "explosion": list(zip(_EXPLOSION, (100, 200, 200, 200, 100, 200, 50)))
    + [(Black25(), 200), (_EXPLOSION[6], 300)],
    "heartbeat": _heartbeat(),
    "wink": [
        (IMAGES["smile_bdl"][:8] + [Black] + IMAGES["smile_bdl"][9:], 200),
        ("smile_bdl", 800),
    ],
}


def render(image, color=(255, 0, 0)):
    """Resolve nome/máscara/lista em uma lista de 25 cores RGB (ordem de tela)."""
    if isinstance(image, str):
        image = IMAGES.get(image.upper(), IMAGES.get(image, image))
    if isinstance(image, str):
        digits = image.replace(":", "").replace("\n", "").strip()
        if len(digits) != 25 or not digits.isdigit():
            raise ValueError("imagem desconhecida ou máscara inválida: %r" % (image,))
        return [tuple(c * int(d) // 9 for c in color) for d in digits]
    frame = list(image)
    if len(frame) != 25:
        raise ValueError("imagem deve ter 25 células, recebi %d" % len(frame))
    return frame


def frames(animation, color=(255, 0, 0)):
    """Resolve nome ou lista de (imagem, ms) em ``[(25 cores, ms), ...]``."""
    if isinstance(animation, str):
        try:
            animation = ANIMATIONS[animation.lower()]
        except KeyError:
            raise ValueError(
                "animação desconhecida: %r. Disponíveis: %s"
                % (animation, ", ".join(sorted(ANIMATIONS)))
            )
    return [(render(img, color), int(ms)) for img, ms in animation]


class AnimationPlayer:
    """Envia os quadros à matriz em segundo plano, um ``draw_matrix`` por quadro."""

    def __init__(self, board, frames, loop=False):
        self._board = board
        self._frames = frames
        self._loop = loop
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="bitdoglab-animation", daemon=True
        )

    def start(self):
        self._thread.start()
        return self

    @property
    def is_playing(self):
        return self._thread.is_alive()

    def stop(self, timeout=2.0):
        self._stop.set()
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout)

    def wait(self, timeout=None):
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self):
        while True:
            for frame, ms in self._frames:
                if self._stop.is_set():
                    return
                self._board.draw_matrix(frame)
                if self._stop.wait(ms / 1000.0):
                    return
            if not self._loop:
                self._board.clear()
                return
