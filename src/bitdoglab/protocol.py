"""Protocolo binário de comunicação BitDogLab <-> PC."""

from typing import List, Tuple

SOF = 0xAA  # Start Of Frame

# --- Comandos host -> placa ---
CMD_SET_PIXEL = 0x01       # payload: x, y, r, g, b            (5 bytes)
CMD_DRAW_FRAME = 0x02      # payload: 25 * (r, g, b)           (75 bytes)
CMD_FILL_MATRIX = 0x03     # payload: r, g, b                  (3 bytes)
CMD_CLEAR_MATRIX = 0x04    # payload: -                        (0 bytes)
CMD_SET_BRIGHTNESS = 0x05  # payload: brilho 0-255             (1 byte)
CMD_SET_RGB = 0x06         # payload: r, g, b do LED RGB       (3 bytes)
CMD_PLAY_TONE = 0x10       # payload: freq u16, duracao_ms u16 (4 bytes)
CMD_PLAY_NOTES = 0x11      # payload: N * (freq u16, dur u16)  (4N bytes)
CMD_STOP_TONE = 0x12       # payload: -                        (0 bytes)
CMD_SET_VOLUME = 0x13      # payload: volume 0-255             (1 byte)
CMD_QUEUE_NOTES = 0x14     # payload: N * (freq u16, dur u16)
CMD_PING = 0x20            # payload: -                        (0 bytes)
CMD_EXIT_LISTENER = 0x21   # payload: -  (encerra o listener e libera o REPL)
CMD_GET_STATS = 0x22       # payload: -  (pede os contadores do enlace: CMD_STATS)
CMD_SIM_INPUT = 0x23       # payload: botoes u8, joyX u16, joyY u16, dur_ms u16
CMD_OLED_CLEAR = 0x30      # payload: -  (limpa o buffer do display)
CMD_OLED_TEXT = 0x31       # payload: x u8, y u8, texto ASCII  (2+N bytes)
CMD_OLED_SHOW = 0x32       # payload: -  (envia o buffer ao display)
CMD_OLED_BITMAP = 0x33     # payload: offset u16 + bytes do framebuffer SSD1306, até 253 por frame

# --- Comandos placa -> host ---
CMD_INPUT_STATE = 0x80     # payload: botoes u8, joyX u16, joyY u16, mic u16, bordas_press u8, bordas_solt u8
CMD_PONG = 0xA0            # payload: versao do firmware u8, unique_id 8 bytes
CMD_STATS = 0xA1           # payload: rx_ok u32, rx_bad u32, erros u32, tx u32

MAX_PAYLOAD = 255

# Bits do byte de botões em CMD_INPUT_STATE (1 = pressionado)
BTN_BIT_A = 0x01
BTN_BIT_B = 0x02
BTN_BIT_C = 0x04
BTN_BIT_JOY = 0x08


def checksum(cmd, payload):
    """XOR de CMD, LEN e payload."""
    chk = cmd ^ (len(payload) & 0xFF)
    for b in payload:
        chk ^= b
    return chk


def build_frame(cmd, payload=b""):
    """Monta um frame completo pronto para escrita na serial."""
    if not 0 <= cmd <= 0xFF:
        raise ValueError("cmd deve caber em 1 byte: %r" % (cmd,))
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload excede %d bytes: %d" % (MAX_PAYLOAD, len(payload)))
    frame = bytearray((SOF, cmd, len(payload)))
    frame += payload
    frame.append(checksum(cmd, payload))
    return bytes(frame)


class FrameParser:
    """Decodificador incremental de frames."""

    _WAIT_SOF, _CMD, _LEN, _PAYLOAD, _CHK = range(5)

    def __init__(self):
        self._state = self._WAIT_SOF
        self._cmd = 0
        self._len = 0
        self._payload = bytearray()
        self.frames_ok = 0
        self.frames_bad = 0

    def feed(self, data):
        # type: (bytes) -> List[Tuple[int, bytes]]
        """Processa `data` e retorna a lista de frames (cmd, payload) completos."""
        frames = []
        for byte in data:
            if self._state == self._WAIT_SOF:
                if byte == SOF:
                    self._state = self._CMD
            elif self._state == self._CMD:
                self._cmd = byte
                self._state = self._LEN
            elif self._state == self._LEN:
                self._len = byte
                self._payload = bytearray()
                self._state = self._PAYLOAD if byte else self._CHK
            elif self._state == self._PAYLOAD:
                self._payload.append(byte)
                if len(self._payload) == self._len:
                    self._state = self._CHK
            else:  # _CHK
                if byte == checksum(self._cmd, self._payload):
                    frames.append((self._cmd, bytes(self._payload)))
                    self.frames_ok += 1
                else:
                    self.frames_bad += 1
                self._state = self._WAIT_SOF
        return frames

    def reset(self):
        """Descarta qualquer frame parcial (usar após reconexão)."""
        self._state = self._WAIT_SOF
        self._payload = bytearray()
