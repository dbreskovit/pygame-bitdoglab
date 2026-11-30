"""Tabela de notas musicais <-> frequência (Hz)."""

from typing import Union

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

_SEMITONES = {
    "C": 0, "C#": 1, "DB": 1,
    "D": 2, "D#": 3, "EB": 3,
    "E": 4,
    "F": 5, "F#": 6, "GB": 6,
    "G": 7, "G#": 8, "AB": 8,
    "A": 9, "A#": 10, "BB": 10,
    "B": 11,
}

NOTES = {}
for _octave in range(2, 8):
    for _name, _st in _SEMITONES.items():
        _midi = 12 * (_octave + 1) + _st
        _freq = 440.0 * 2.0 ** ((_midi - 69) / 12.0)
        NOTES["%s%d" % (_name, _octave)] = int(round(_freq))

REST = 0


def note_to_freq(note):
    # type: (Union[str, int, float, None]) -> int
    """Converte uma nota em frequência (Hz) aceita pelo protocolo."""
    if note is None or note == "" or note == 0:
        return REST
    if isinstance(note, (int, float)):
        if not 0 < note <= 0xFFFF:
            raise ValueError("frequência fora do intervalo 1-65535 Hz: %r" % (note,))
        return int(round(note))
    key = str(note).strip().upper()
    if key in ("REST", "PAUSA", "-"):
        return REST
    try:
        return NOTES[key]
    except KeyError:
        raise ValueError(
            "nota desconhecida: %r (use ex. 'C4', 'A#3', 'Db5', um valor em Hz "
            "ou None para pausa)" % (note,)
        )
