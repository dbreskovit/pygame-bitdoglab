"""Display OLED SSD1306 128x64: texto, bitmaps, espelho da tela e vídeo."""

import struct
import time
import unicodedata

from . import protocol
from .video import (
    FRAME_BYTES, OLED_HEIGHT, OLED_WIDTH, Video, VideoPlayer, convert_video,
    iter_chunks, rgb_to_vlsb,
)

# Grade de texto da fonte 8x8 do firmware.
OLED_COLS = OLED_WIDTH // 8   # 16 caracteres por linha
OLED_ROWS = OLED_HEIGHT // 8  # 8 linhas de texto


def _to_ascii(text):
    # type: (str) -> str
    """Translitera para ASCII (a fonte do display não tem acentos): "ação" -> "acao"."""
    normalized = unicodedata.normalize("NFKD", str(text))
    return normalized.encode("ascii", "ignore").decode("ascii")


def _bitmap_frames(chunks):
    """Um frame OLED_BITMAP por página ``(offset, bytes)``."""
    return [
        protocol.build_frame(protocol.CMD_OLED_BITMAP, struct.pack(">H", off) + chunk)
        for off, chunk in chunks
    ]


class OledMixin:
    """Comandos do OLED; ``_oled_prev`` guarda o último quadro para envio delta."""

    def _init_oled(self):
        self._oled_prev = None
        self._oled_mirror_t = 0.0

    def oled_clear(self):
        """Apaga o display OLED."""
        self._oled_prev = None
        self._send(protocol.CMD_OLED_CLEAR)
        self._send(protocol.CMD_OLED_SHOW)

    def oled_text(self, text, x=0, y=0, show=True):
        # type: (str, int, int, bool) -> None
        """Escreve `text` na posição de pixel (x, y) do OLED (fonte 8x8)."""
        if not (0 <= int(x) < OLED_WIDTH and 0 <= int(y) < OLED_HEIGHT):
            raise ValueError(
                "posição fora do display %dx%d: (%r, %r)" % (OLED_WIDTH, OLED_HEIGHT, x, y)
            )
        data = _to_ascii(text).encode("ascii")[: protocol.MAX_PAYLOAD - 2]
        self._oled_prev = None
        self._send(protocol.CMD_OLED_TEXT, bytes((int(x), int(y))) + data)
        if show:
            self._send(protocol.CMD_OLED_SHOW)

    def oled_show(self):
        """Envia o buffer acumulado ao display (par de oled_text(show=False))."""
        self._send(protocol.CMD_OLED_SHOW)

    def oled_message(self, *lines, **kwargs):
        # type: (*str, **bool) -> None
        """Limpa o display e escreve até 6 linhas de texto, numa única atualização."""
        center = kwargs.pop("center", True)
        if kwargs:
            raise TypeError("argumento inesperado: %s" % ", ".join(kwargs))
        self._oled_prev = None
        self._send(protocol.CMD_OLED_CLEAR)
        for i, line in enumerate(lines[:6]):
            text = _to_ascii(line)[:OLED_COLS]
            x = (OLED_WIDTH - 8 * len(text)) // 2 if center else 0
            y = 2 + i * 10
            if text:
                self._send(protocol.CMD_OLED_TEXT, bytes((x, y)) + text.encode("ascii"))
        self._send(protocol.CMD_OLED_SHOW)

    def oled_bitmap(self, data, offset=0, show=True):
        # type: (bytes, int, bool) -> None
        """Escreve bytes crus no framebuffer do OLED (formato MONO_VLSB)."""
        self._oled_prev = None
        if not (0 <= offset and offset + len(data) <= FRAME_BYTES):
            raise ValueError(
                "offset %d + %d bytes não cabem no framebuffer de %d bytes"
                % (offset, len(data), FRAME_BYTES)
            )
        parts = _bitmap_frames(
            (offset + chunk_offset, chunk) for chunk_offset, chunk in iter_chunks(bytes(data))
        )
        if show:
            parts.append(protocol.build_frame(protocol.CMD_OLED_SHOW))
        if parts:
            self._send_raw(b"".join(parts))

    def mirror_surface(self, surface, max_fps=15.0, invert=False):
        # type: (object, float, bool) -> bool
        """Espelha uma ``pygame.Surface`` (a tela do jogo) no OLED, em 1 bit."""
        import pygame
        now = time.monotonic()
        if now - self._oled_mirror_t < 1.0 / max_fps:
            return False
        self._oled_mirror_t = now
        small = pygame.transform.smoothscale(surface, (OLED_WIDTH, OLED_HEIGHT))
        frame = rgb_to_vlsb(pygame.image.tostring(small, "RGB"), invert)
        parts = _bitmap_frames(iter_chunks(frame, self._oled_prev))
        self._oled_prev = frame
        if not parts:
            return False
        parts.append(protocol.build_frame(protocol.CMD_OLED_SHOW))
        return self._send_raw(b"".join(parts))

    def play_video(self, source, fps=None, loop=False, on_frame=None):
        """Reproduz um vídeo no OLED em segundo plano (não bloqueia o jogo)."""
        self.stop_video()
        if not isinstance(source, Video):
            source = convert_video(source, fps=fps or 12.0)
        self._video_player = VideoPlayer(
            self, source, loop=loop, on_frame=on_frame
        ).start()
        return self._video_player

    def stop_video(self):
        """Interrompe a reprodução de vídeo em andamento (se houver)."""
        player = getattr(self, "_video_player", None)
        if player is not None:
            player.stop()
            self._video_player = None

    @property
    def is_playing_video(self):
        # type: () -> bool
        player = getattr(self, "_video_player", None)
        return player is not None and player.is_playing
