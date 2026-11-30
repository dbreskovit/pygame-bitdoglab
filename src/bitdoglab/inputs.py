"""Botões, joystick e microfone: cache do INPUT_STATE e leituras que nunca bloqueiam."""

import math
import struct
import time
from typing import Dict, Optional, Tuple

from . import protocol

_BUTTON_BITS = {
    "A": protocol.BTN_BIT_A,
    "B": protocol.BTN_BIT_B,
    "C": protocol.BTN_BIT_C,
    "JOY": protocol.BTN_BIT_JOY,
}

# Direções de get_direction(), em ordem de ângulo (0° = direita, anti-horário).
_DIRS_8 = ("right", "up-right", "up", "up-left", "left", "down-left", "down", "down-right")
_DIRS_4 = ("right", "up", "left", "down")


class InputsMixin:
    """Botões A/B/C/JOY e joystick analógico (só a thread leitora escreve o cache)."""

    def _init_inputs(self):
        self._buttons = 0 
        self._pressed_latch = dict.fromkeys(_BUTTON_BITS, False)
        self._released_latch = dict.fromkeys(_BUTTON_BITS, False)
        self._press_time = dict.fromkeys(_BUTTON_BITS, 0.0)
        self._joy_raw = (32768, 32768)
        self._last_dir = None

    def _on_input_state(self, payload):
        # type: (bytes) -> None
        """Atualiza o cache com um INPUT_STATE."""
        buttons, jx, jy, mic, press, release = struct.unpack(">BHHHBB", payload)
        now = time.monotonic()
        with self._state_lock:
            for name, bit in _BUTTON_BITS.items():
                was_down = self._buttons & bit
                down = buttons & bit
                if press & bit or (down and not was_down):
                    self._pressed_latch[name] = True
                    self._press_time[name] = now
                if release & bit or (was_down and not down):
                    self._released_latch[name] = True
            self._buttons = buttons
            self._joy_raw = (jx, jy)
            self._mic_raw = mic        # lido por mic.py (get_mic_level)

    def get_joystick(self):
        # type: () -> Tuple[float, float]
        """Posição do joystick normalizada: (x, y) em -1.0..1.0."""
        with self._state_lock:
            raw_x, raw_y = self._joy_raw
        if self.swap_axes:
            raw_x, raw_y = raw_y, raw_x
        # Exemplos oficiais V7: ADC menor = direita / cima ("invertido").
        x = (32768 - raw_x) / 32768.0
        y = (32768 - raw_y) / 32768.0
        if self.invert_x:
            x = -x
        if self.invert_y:
            y = -y
        x = max(-1.0, min(1.0, x))
        y = max(-1.0, min(1.0, y))
        if abs(x) < self.deadzone:
            x = 0.0
        if abs(y) < self.deadzone:
            y = 0.0
        return (x, y)

    def get_direction(self, threshold=0.5, eight_way=True):
        # type: (float, bool) -> Optional[str]
        """Direção discreta do joystick: "up", "down-left", ... ou ``None`` no centro."""
        x, y = self.get_joystick()
        mag = math.hypot(x, y)
        if mag < threshold * 0.6:
            self._last_dir = None
        elif mag >= threshold or self._last_dir is None:
            if mag >= threshold:
                names = _DIRS_8 if eight_way else _DIRS_4
                step = 360.0 / len(names)
                angle = math.degrees(math.atan2(y, x)) % 360.0
                self._last_dir = names[int((angle + step / 2) // step) % len(names)]
        return self._last_dir

    def get_joystick_raw(self):
        # type: () -> Tuple[int, int]
        """Valores crus dos ADCs (GPIO27, GPIO26), 0-65535, centro ~32768."""
        with self._state_lock:
            return self._joy_raw

    def get_buttons(self):
        # type: () -> Dict[str, bool]
        """Estado atual de todos os botões: {"A": bool, "B": ..., "C": ..., "JOY": ...}."""
        with self._state_lock:
            buttons = self._buttons
        return {name: bool(buttons & bit) for name, bit in _BUTTON_BITS.items()}

    def is_pressed(self, button):
        # type: (str) -> bool
        """True enquanto o botão estiver pressionado ("A", "B", "C" ou "JOY")."""
        bit = _BUTTON_BITS[_button_name(button)]
        with self._state_lock:
            return bool(self._buttons & bit)

    def was_pressed(self, button):
        # type: (str) -> bool
        """True se o botão foi pressionado desde a última chamada (evento de borda)."""
        name = _button_name(button)
        with self._state_lock:
            fired = self._pressed_latch[name]
            self._pressed_latch[name] = False
        return fired

    def was_released(self, button):
        # type: (str) -> bool
        """True se o botão foi solto desde a última chamada (borda de subida)."""
        name = _button_name(button)
        with self._state_lock:
            fired = self._released_latch[name]
            self._released_latch[name] = False
        return fired

    def held_ms(self, button):
        # type: (str) -> float
        """Há quantos ms o botão está pressionado (0 se solto). Ex.: pulo carregado."""
        name = _button_name(button)
        with self._state_lock:
            if not self._buttons & _BUTTON_BITS[name]:
                return 0.0
            return (time.monotonic() - self._press_time[name]) * 1000.0


def _button_name(button):
    # type: (str) -> str
    name = str(button).strip().upper()
    if name in ("JOYSTICK", "STICK"):
        name = "JOY"
    if name not in _BUTTON_BITS:
        raise ValueError('botão desconhecido: %r (use "A", "B", "C" ou "JOY")' % (button,))
    return name
