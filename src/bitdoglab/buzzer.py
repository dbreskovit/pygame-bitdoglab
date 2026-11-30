"""Buzzer: tons, sequências de notas e efeitos sonoros (a placa toca sozinha)."""

import struct
from typing import Iterable, Tuple, Union

from . import protocol
from . import sfx as _sfx
from .notes import REST, note_to_freq


NOTE_GAP_MS = 20

VOLUME_CURVE = 3


def _check_duration(duration_ms):
    # type: (Union[int, float]) -> int
    duration_ms = int(duration_ms)
    if not 0 < duration_ms <= 0xFFFF:
        raise ValueError("duração deve estar entre 1 e 65535 ms: %r" % (duration_ms,))
    return duration_ms


def _notes_payload(notes):
    # type: (Iterable[Tuple[Union[str, int, float, None], int]]) -> bytes
    """Empacota ``(nota, ms)``, separando notas iguais sem mudar a duração total."""
    resolved = [(note_to_freq(note), _check_duration(ms)) for note, ms in notes]
    payload = bytearray()
    for i, (freq, ms) in enumerate(resolved):
        next_freq, next_ms = resolved[i + 1] if i + 1 < len(resolved) else (REST, 0)
        if freq != REST and freq == next_freq and min(ms, next_ms) > 2 * NOTE_GAP_MS:
            payload += struct.pack(">HHHH", freq, ms - NOTE_GAP_MS, REST, NOTE_GAP_MS)
        else:
            payload += struct.pack(">HH", freq, ms)
    return bytes(payload)


class BuzzerMixin:
    """Comandos de som; nenhum bloqueia o laço do jogo."""

    def set_volume(self, level):
        # type: (float) -> None
        """Volume do buzzer: 0.0 (mudo) a 1.0 (máximo). Vale para as próximas notas."""
        if not 0.0 <= level <= 1.0:
            raise ValueError("volume deve estar entre 0.0 e 1.0: %r" % (level,))
        duty = int(round(255 * level ** VOLUME_CURVE))
        self._send(protocol.CMD_SET_VOLUME, bytes((max(duty, 1) if level else 0,)))

    def play_tone(self, freq, duration_ms):
        # type: (Union[str, int, float], int) -> None
        """Toca um único tom. Não bloqueia: a placa toca sozinha."""
        hz = note_to_freq(freq)
        self._send(protocol.CMD_PLAY_TONE, struct.pack(">HH", hz, _check_duration(duration_ms)))

    def play_notes(self, notes):
        # type: (Iterable[Tuple[Union[str, int, float, None], int]]) -> None
        """Toca uma sequência de notas. Não bloqueia: a placa toca sozinha."""
        self._send_notes(notes, protocol.CMD_PLAY_NOTES)

    def queue_notes(self, notes):
        # type: (Iterable[Tuple[Union[str, int, float, None], int]]) -> None
        """Como :meth:`play_notes`, mas **anexa** à fila sem cortar o que toca."""
        self._send_notes(notes, protocol.CMD_QUEUE_NOTES)

    def _send_notes(self, notes, first_cmd):
        payload = _notes_payload(notes)
        if not payload:
            return
        # até 63 notas por frame; o resto vai em QUEUE_NOTES, tudo num único write()
        chunk = (protocol.MAX_PAYLOAD // 4) * 4
        parts = [protocol.build_frame(first_cmd, payload[:chunk])]
        for i in range(chunk, len(payload), chunk):
            parts.append(protocol.build_frame(protocol.CMD_QUEUE_NOTES, payload[i:i + chunk]))
        self._send_raw(b"".join(parts))

    def play_sfx(self, name):
        # type: (str) -> None
        """Toca um efeito sonoro ou melodia pronta pelo nome (não bloqueia)."""
        self.play_notes(_sfx.get(name))

    def stop_tone(self):
        """Silencia o buzzer e descarta notas pendentes."""
        self._send(protocol.CMD_STOP_TONE)
