"""Classe BitDogLab: camada de abstração (wrapper) sobre a porta serial."""

import atexit
import warnings
from typing import Optional

from . import protocol
from .buzzer import BuzzerMixin
from .connection import (
    BitDogLabError,
    BoardNotFoundError,
    SerialConnection,
    find_port,
    find_ports,
    list_boards,
)
from .inputs import InputsMixin
from .leds import COLORS, LedsMixin
from .mic import MicMixin
from .oled import OledMixin

#: Versão de firmware
REQUIRED_FW = 1


class BitDogLab(SerialConnection, InputsMixin, MicMixin, LedsMixin, BuzzerMixin, OledMixin):
    """Conexão com uma BitDogLab rodando o firmware listener (firmware/main.py)."""

    def __init__(
        self,
        port=None,            # type: Optional[str]
        serial_id=None,       # type: Optional[str]
        auto_reconnect=True,  # type: bool
        deadzone=0.12,        # type: float
        invert_x=False,       # type: bool
        invert_y=False,       # type: bool
        swap_axes=False,      # type: bool
        mic_scale=6000,       # type: float
    ):
        self._init_connection(port, serial_id, auto_reconnect)
        self.deadzone = float(deadzone)
        self.invert_x = invert_x
        self.invert_y = invert_y
        self.swap_axes = swap_axes
        self.mic_scale = float(mic_scale)

        self._init_state()
        self._connect()
        atexit.register(self.close)
        self._handshake()

    def _init_state(self):
        """Cache das entradas e latches (só a thread leitora escreve)."""
        self._init_inputs()
        self._init_mic()
        self._init_oled()

    def _handshake(self):
        """PING inicial: pega versão/unique_id e avisa se o firmware for outro."""
        if self.ping(timeout=1.0) is None:
            warnings.warn(
                "A placa em %s não respondeu ao PING. O firmware listener está "
                "gravado? (bitdoglab-flash / docs/FLASHING.md)" % self.port,
                RuntimeWarning, stacklevel=3,
            )
        elif self.firmware_version != REQUIRED_FW:
            # diferente, e não só menor: placas antigas reportam número maior
            warnings.warn(
                "Firmware v%d na placa; esta versão da biblioteca espera v%d. "
                "Parte dos recursos pode não funcionar: regrave com bitdoglab-flash."
                % (self.firmware_version, REQUIRED_FW),
                RuntimeWarning, stacklevel=3,
            )

    def _on_connect(self):
        # a placa pode ter reiniciado com o OLED apagado: reenvia o quadro inteiro
        self._oled_prev = None

    def _handle_frame(self, cmd, payload):
        """Roteia cada frame recebido (thread leitora) para o periférico dono."""
        if cmd == protocol.CMD_INPUT_STATE and len(payload) == 9:
            self._on_input_state(payload)
        elif cmd == protocol.CMD_PONG:
            self._on_pong(payload)
        elif cmd == protocol.CMD_STATS and len(payload) == 16:
            self._on_stats(payload)

    def close(self):
        """Apaga a matriz, silencia o buzzer e libera a porta serial."""
        if self._closing.is_set():
            return
        try:
            self.stop_video()
            self.stop_animation()
            self.clear()
            self.set_rgb("off")
            self.stop_tone()
            self.oled_clear()
            if self._ser is not None:
                self._ser.flush()
        except Exception:
            pass
        self._disconnect()
        try:
            atexit.unregister(self.close)
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
