"""Vídeo 1-bit no display OLED da BitDogLab"""

import os
import struct
import threading
import time
from typing import Callable, List, Optional

from . import protocol

OLED_WIDTH = 128
OLED_HEIGHT = 64
FRAME_BYTES = OLED_WIDTH * OLED_HEIGHT // 8   # 1024
PAGE_BYTES = OLED_WIDTH                       # 1 página SSD1306 = 128 bytes
MAX_FPS = 20.0   # acima disso o show() de ~25 ms do OLED vira o gargalo

_BDV_MAGIC = b"BDV1"


def hlsb_rows_to_vlsb(data):
    # type: (bytes) -> bytes
    """Converte um bitmap 128x64 de linhas HLSB para o formato do SSD1306."""
    if len(data) != FRAME_BYTES:
        raise ValueError("bitmap deve ter %d bytes; recebi %d" % (FRAME_BYTES, len(data)))
    out = bytearray(FRAME_BYTES)
    for page in range(8):
        base_out = page * PAGE_BYTES
        base_row = page * 8 * 16
        for x in range(OLED_WIDTH):
            byte_col = base_row + (x >> 3)
            bit_mask = 0x80 >> (x & 7)
            b = 0
            for dy in range(8):
                if data[byte_col + dy * 16] & bit_mask:
                    b |= 1 << dy
            out[base_out + x] = b
    return bytes(out)


# Matriz de Bayer 8x8 clássica (índices 0-63) para dithering ordenado.
_BAYER8 = (
    (0, 32, 8, 40, 2, 34, 10, 42),
    (48, 16, 56, 24, 50, 18, 58, 26),
    (12, 44, 4, 36, 14, 46, 6, 38),
    (60, 28, 52, 20, 62, 30, 54, 22),
    (3, 35, 11, 43, 1, 33, 9, 41),
    (51, 19, 59, 27, 49, 17, 57, 25),
    (15, 47, 7, 39, 13, 45, 5, 37),
    (63, 31, 55, 23, 61, 29, 53, 21),
)


def _dither_mode(dither):
    """Normaliza o parâmetro `dither` para "fs", "bayer" ou "none"."""
    if dither is True:
        return "fs"
    if dither is False or dither is None:
        return "none"
    mode = str(dither).strip().lower()
    if mode in ("fs", "floyd", "floyd-steinberg"):
        return "fs"
    if mode in ("bayer", "ordered"):
        return "bayer"
    if mode in ("none", "off", "threshold"):
        return "none"
    raise ValueError('dither desconhecido: %r (use "fs", "bayer" ou "none")' % (dither,))


def _pack_gray_frame(gray_2d, mode, invert):
    """Converte uma matriz 64x128 de tons de cinza (numpy) em 1024 bytes VLSB."""
    if mode == "fs":
        try:
            from PIL import Image
        except ImportError:
            mode = "none"
        else:
            img = Image.fromarray(gray_2d, mode="L")
            if invert:
                img = img.point(lambda p: 255 - p)
            mono = img.convert("1")           # Floyd-Steinberg
            return hlsb_rows_to_vlsb(mono.tobytes())

    import numpy as np
    if invert:
        gray_2d = 255 - gray_2d
    if mode == "bayer":
        thresholds = (np.asarray(_BAYER8, dtype=np.float32) + 0.5) * (256.0 / 64.0)
        bits = gray_2d > np.tile(thresholds, (OLED_HEIGHT // 8, OLED_WIDTH // 8))
    else:
        bits = gray_2d >= 128
    pages = bits.reshape(8, 8, OLED_WIDTH).astype(np.uint16)
    weights = (1 << np.arange(8, dtype=np.uint16)).reshape(1, 8, 1)
    return (pages * weights).sum(axis=1).astype(np.uint8).tobytes()


def rgb_to_vlsb(rgb, invert=False):
    """Pixels RGB crus 128x64 (3 bytes/pixel) -> 1024 bytes VLSB, puro Python."""
    if len(rgb) != OLED_WIDTH * OLED_HEIGHT * 3:
        raise ValueError("esperava %d bytes RGB (128x64x3), recebi %d"
                         % (OLED_WIDTH * OLED_HEIGHT * 3, len(rgb)))
    thresholds = [[(v + 0.5) * 4.0 for v in row] for row in _BAYER8]
    out = bytearray(FRAME_BYTES)
    for y in range(OLED_HEIGHT):
        trow = thresholds[y & 7]
        base = y * OLED_WIDTH * 3
        page = (y >> 3) * OLED_WIDTH
        bit = 1 << (y & 7)
        for x in range(OLED_WIDTH):
            i = base + x * 3
            lum = (rgb[i] * 77 + rgb[i + 1] * 151 + rgb[i + 2] * 28) >> 8
            if invert:
                lum = 255 - lum
            if lum > trow[x & 7]:
                out[page + x] |= bit
    return bytes(out)


def iter_chunks(frame, prev=None, block=PAGE_BYTES):
    """Gera (offset, bytes) só das regiões que mudaram em relação a `prev`."""
    for offset in range(0, len(frame), block):
        chunk = frame[offset:offset + block]
        if prev is None or prev[offset:offset + block] != chunk:
            yield offset, chunk


class Video:
    """Sequência de frames 1-bit (1024 bytes cada, MONO_VLSB) + fps."""

    def __init__(self, frames, fps):
        # type: (List[bytes], float) -> None
        for i, frame in enumerate(frames):
            if len(frame) != FRAME_BYTES:
                raise ValueError("frame %d tem %d bytes (esperado %d)"
                                 % (i, len(frame), FRAME_BYTES))
        if not 0 < fps <= MAX_FPS:
            raise ValueError("fps deve estar entre 1 e %g: %r" % (MAX_FPS, fps))
        self.frames = list(frames)
        self.fps = float(fps)

    def __len__(self):
        return len(self.frames)

    @property
    def duration(self):
        """Duração em segundos."""
        return len(self.frames) / self.fps

    def save(self, path):
        """Salva em .bdv (reproduzível depois sem OpenCV/Pillow)."""
        with open(path, "wb") as fh:
            fh.write(_BDV_MAGIC)
            fh.write(struct.pack(">HH", int(round(self.fps * 100)), len(self.frames)))
            for frame in self.frames:
                fh.write(frame)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as fh:
            if fh.read(4) != _BDV_MAGIC:
                raise ValueError("%s não é um arquivo .bdv válido" % path)
            fps_centi, count = struct.unpack(">HH", fh.read(4))
            frames = [fh.read(FRAME_BYTES) for _ in range(count)]
        if any(len(f) != FRAME_BYTES for f in frames):
            raise ValueError("%s está truncado" % path)
        return cls(frames, fps_centi / 100.0)


_PIL_SUFFIXES = (".gif", ".png", ".bmp", ".jpg", ".jpeg", ".webp")


def convert_video(path, fps=12.0, dither=True, invert=False, max_seconds=None):
    # type: (str, float, bool, bool, Optional[float]) -> Video
    """Converte um arquivo de vídeo/animação em um :class:`Video` 128x64 1-bit."""
    suffix = os.path.splitext(str(path))[1].lower()
    if suffix == ".bdv":
        return Video.load(path)
    mode = _dither_mode(dither)
    fps = min(float(fps), MAX_FPS)
    if suffix in _PIL_SUFFIXES:
        frames = _decode_with_pil(path, fps, mode, invert, max_seconds)
    else:
        frames = _decode_with_cv2(path, fps, mode, invert, max_seconds)
    if not frames:
        raise ValueError("nenhum frame extraído de %s" % path)
    return Video(frames, fps)


def _decode_with_cv2(path, fps, mode, invert, max_seconds):
    try:
        import cv2
    except ImportError:
        raise ImportError(
            "converter %s requer OpenCV: pip install opencv-python" % path
        )
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("não foi possível abrir %s" % path)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = []
    src_index = 0
    next_sample_t = 0.0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = src_index / src_fps
        src_index += 1
        if max_seconds is not None and t >= max_seconds:
            break
        if t + 1e-9 < next_sample_t:
            continue
        next_sample_t += 1.0 / fps
        if frame.ndim == 3:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(frame, (OLED_WIDTH, OLED_HEIGHT),
                          interpolation=cv2.INTER_AREA)
        frames.append(_pack_gray_frame(gray, mode, invert))
    cap.release()
    return frames


def _decode_with_pil(path, fps, mode, invert, max_seconds):
    try:
        from PIL import Image, ImageSequence
    except ImportError:
        raise ImportError("converter %s requer Pillow: pip install pillow" % path)
    if mode == "bayer":
        try:
            import numpy as np
        except ImportError:
            raise ImportError('dither="bayer" requer numpy: pip install numpy')
    img = Image.open(path)
    frames = []
    t = 0.0
    next_sample_t = 0.0
    for src in ImageSequence.Iterator(img):
        duration_s = src.info.get("duration", 100) / 1000.0
        if max_seconds is not None and t >= max_seconds:
            break
        while next_sample_t < t + duration_s:
            if max_seconds is not None and next_sample_t >= max_seconds:
                break
            gray = src.convert("L").resize((OLED_WIDTH, OLED_HEIGHT))
            if mode == "bayer":
                frames.append(_pack_gray_frame(np.asarray(gray), mode, invert))
            else:
                if invert:
                    gray = gray.point(lambda p: 255 - p)
                mono = gray.convert("1") if mode == "fs" else gray.point(
                    lambda p: 255 if p >= 128 else 0, mode="1"
                )
                frames.append(hlsb_rows_to_vlsb(mono.tobytes()))
            next_sample_t += 1.0 / fps
        t += duration_s
    return frames


class VideoPlayer:
    """Transmite um :class:`Video` para o OLED da placa em segundo plano."""

    def __init__(self, board, video, loop=False, on_frame=None):
        # type: (object, Video, bool, Optional[Callable[[int, int], None]]) -> None
        self._board = board
        self._video = video
        self._loop = loop
        self._on_frame = on_frame
        self._stop = threading.Event()
        self.frames_sent = 0
        self.frames_dropped = 0
        self.bytes_sent = 0
        self._thread = threading.Thread(
            target=self._run, name="bitdoglab-video", daemon=True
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
        """Bloqueia até o fim da reprodução (para uso fora do laço do jogo)."""
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _send_frame(self, frame, prev):
        parts = [
            protocol.build_frame(
                protocol.CMD_OLED_BITMAP, struct.pack(">H", offset) + chunk
            )
            for offset, chunk in iter_chunks(frame, prev)
        ]
        if not parts:
            return
        parts.append(protocol.build_frame(protocol.CMD_OLED_SHOW))
        data = b"".join(parts)
        if self._board._send_raw(data):
            self.bytes_sent += len(data)

    def _run(self):
        video = self._video
        n = len(video)
        prev = None
        last_index = -1
        t0 = time.perf_counter()
        while not self._stop.is_set():
            elapsed = time.perf_counter() - t0
            index = int(elapsed * video.fps)
            if index >= n:
                if not self._loop:
                    break
                t0 = time.perf_counter()
                last_index = -1
                continue
            if index == last_index:
                time.sleep(0.002)
                continue
            if last_index >= 0 and index > last_index + 1:
                self.frames_dropped += index - last_index - 1
            frame = video.frames[index]
            self._send_frame(frame, prev)
            prev = frame
            self.frames_sent += 1
            last_index = index
            if self._on_frame is not None:
                self._on_frame(index, n)


def main(argv=None):
    """CLI: python -m bitdoglab.video entrada.gif saida.bdv [--fps N] [--dither fs|bayer|none]"""
    import argparse
    ap = argparse.ArgumentParser(description="Converte vídeo/gif em .bdv (128x64, 1 bit) para o OLED.")
    ap.add_argument("entrada")
    ap.add_argument("saida")
    ap.add_argument("--fps", type=float, default=12.0, help="taxa alvo (máx. 20); gif: use 1000/menor duração de quadro")
    ap.add_argument("--dither", default="fs", choices=("fs", "bayer", "none"))
    ap.add_argument("--invert", action="store_true")
    args = ap.parse_args(argv)
    video = convert_video(args.entrada, fps=args.fps, dither=args.dither, invert=args.invert)
    video.save(args.saida)
    print("%s: %d quadros a %.2f fps (%.1f s, %d bytes)" % (
        args.saida, len(video), video.fps, video.duration, os.path.getsize(args.saida)))


if __name__ == "__main__":
    main()
