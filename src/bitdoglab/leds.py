from typing import List, Tuple, Union

from . import matrix as _matrix
from . import protocol

COLORS = {
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "white": (255, 255, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "orange": (255, 128, 0),
    "purple": (128, 0, 255),
    "off": (0, 0, 0),
    "black": (0, 0, 0),
}

ColorLike = Union[str, Tuple[int, int, int]]

def _resolve_color(color):
    # type: (ColorLike) -> Tuple[int, int, int]
    if isinstance(color, str):
        try:
            return COLORS[color.strip().lower()]
        except KeyError:
            raise ValueError(
                "cor desconhecida: %r (use %s ou uma tupla (r, g, b))"
                % (color, ", ".join(sorted(COLORS)))
            )
    r, g, b = color
    for v in (r, g, b):
        if not 0 <= int(v) <= 255:
            raise ValueError("componente RGB fora de 0-255: %r" % (color,))
    return (int(r), int(g), int(b))


class LedsMixin:
    """Matriz 5x5 (pixels, quadros, imagens, animações) e LED RGB."""

    def set_pixel(self, x, y, color):
        # type: (int, int, ColorLike) -> None
        """Acende o pixel (x, y) da matriz. (0, 0) = canto superior esquerdo."""
        if not (0 <= int(x) <= 4 and 0 <= int(y) <= 4):
            raise ValueError("coordenadas fora da matriz 5x5: (%r, %r)" % (x, y))
        r, g, b = _resolve_color(color)
        self._send(protocol.CMD_SET_PIXEL, bytes((int(x), int(y), r, g, b)))

    def draw_matrix(self, frame):
        # type: (Union[List[List[ColorLike]], List[ColorLike]]) -> None
        """Desenha a matriz inteira em um único comando (75 bytes)."""
        if len(frame) == 5 and all(
            isinstance(row, (list, tuple)) and len(row) == 5 for row in frame
        ):
            flat = [color for row in frame for color in row]  # type: ignore[union-attr]
        else:
            flat = list(frame)
        if len(flat) != 25:
            raise ValueError(
                "frame deve ter 25 cores (ou 5 linhas de 5); recebi %d" % len(flat)
            )
        payload = bytearray()
        for color in flat:
            payload += bytes(_resolve_color(color))
        self._send(protocol.CMD_DRAW_FRAME, bytes(payload))

    def show_image(self, image, color="red"):
        # type: (Union[str, List[ColorLike]], ColorLike) -> None
        """Mostra uma imagem pronta na matriz: nome ("HEART", "HAPPY", "ARROW_N", "GHOST",
        dígitos "0".."9"...), máscara "01010:11111:..." ou lista de 25 cores. Ver
        :data:`bitdoglab.matrix.IMAGES`."""
        self.draw_matrix(_matrix.render(image, _resolve_color(color)))

    def play_animation(self, animation, color="red", loop=False):
        # type: (Union[str, list], ColorLike, bool) -> _matrix.AnimationPlayer
        """Reproduz uma animação na matriz em segundo plano (não bloqueia)."""
        self.stop_animation()
        self._animation = _matrix.AnimationPlayer(
            self, _matrix.frames(animation, _resolve_color(color)), loop=loop
        ).start()
        return self._animation

    def stop_animation(self):
        """Interrompe a animação da matriz em andamento (se houver)."""
        player = getattr(self, "_animation", None)
        if player is not None:
            player.stop()
            self._animation = None

    def fill(self, color):
        # type: (ColorLike) -> None
        """Preenche a matriz inteira com uma cor."""
        self._send(protocol.CMD_FILL_MATRIX, bytes(_resolve_color(color)))

    def clear(self):
        """Apaga a matriz inteira."""
        self._send(protocol.CMD_CLEAR_MATRIX)

    def set_brightness(self, level):
        # type: (float) -> None
        """Brilho global da matriz: 0.0 a 1.0 (aplicado pelo firmware)."""
        if not 0.0 <= level <= 1.0:
            raise ValueError("brilho deve estar entre 0.0 e 1.0: %r" % (level,))
        self._send(protocol.CMD_SET_BRIGHTNESS, bytes((int(round(level * 255)),)))

    def set_rgb(self, color):
        # type: (ColorLike) -> None
        """Cor do LED RGB da placa: nome ("red") ou tupla (r, g, b); "off" apaga."""
        self._send(protocol.CMD_SET_RGB, bytes(_resolve_color(color)))
