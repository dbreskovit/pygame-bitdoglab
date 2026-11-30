"""Lê a sequência de notas de um arquivo MIDI (``.mid``) para o buzzer."""

import struct

from .notes import NOTE_NAMES

MAX_MS = 60000


def _varlen(data, i):
    value = 0
    while True:
        byte = data[i]
        i += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, i


def _track_events(data):
    """Bytes de um MTrk -> [(tick, tipo, valor)]: ("on"|"off", nota) ou ("tempo", us/semínima)."""
    events, tick, i, running = [], 0, 0, 0
    while i < len(data):
        delta, i = _varlen(data, i)
        tick += delta
        status = running
        if data[i] & 0x80:
            status = data[i]
            i += 1
        if status < 0xF0:
            running = status
        if status == 0xFF:
            kind = data[i]
            length, i = _varlen(data, i + 1)
            if kind == 0x51:
                events.append((tick, "tempo", int.from_bytes(data[i:i + 3], "big")))
            elif kind == 0x2F:
                break
            i += length
        elif status in (0xF0, 0xF7):
            length, i = _varlen(data, i)
            i += length
        else:
            kind, channel = status & 0xF0, status & 0x0F
            if kind in (0xC0, 0xD0):
                i += 1
                continue
            note, velocity = data[i], data[i + 1]
            i += 2
            if channel == 9:
                continue
            if kind == 0x90 and velocity:
                events.append((tick, "on", note))
            elif kind in (0x80, 0x90):
                events.append((tick, "off", note))
    return events


def load_midi(path, track=None, arpeggio_ms=None):
    """Arquivo MIDI -> ``[(nota, ms), ...]``, tocando a nota mais aguda a cada instante."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] != b"MThd":
        raise ValueError("%s: não é um arquivo MIDI" % (path,))
    _, ntracks, division = struct.unpack(">HHH", data[8:14])
    if division & 0x8000:
        raise ValueError("%s: MIDI com tempo SMPTE não suportado" % (path,))
    i, events = 8 + struct.unpack(">I", data[4:8])[0], []
    for n in range(ntracks):
        length = struct.unpack(">I", data[i + 4:i + 8])[0]
        for ev in _track_events(data[i + 8:i + 8 + length]):
            if ev[1] == "tempo" or track is None or track == n:
                events.append(ev)
        i += 8 + length
    events.sort(key=lambda ev: (ev[0], ev[1] != "tempo", ev[1] == "on"))

    def ms_at(tick):
        nonlocal last_tick, last_ms, us_per_beat
        last_ms += (tick - last_tick) * us_per_beat / 1000.0 / division
        last_tick = tick
        return last_ms

    last_tick, last_ms, us_per_beat = 0, 0.0, 500000
    voices = 2 if arpeggio_ms else 1
    active, segments, start_ms, current = {}, [], 0, ()
    for tick, kind, value in events:
        now = int(round(ms_at(tick)))
        if kind == "tempo":
            us_per_beat = value
            continue
        if kind == "on":
            active[value] = active.get(value, 0) + 1
        elif active.get(value):
            active[value] -= 1
            if not active[value]:
                del active[value]
        top = tuple(sorted(active, reverse=True)[:voices])
        if top != current:
            segments.append((current, now - start_ms))
            start_ms, current = now, top
    notes = []
    for chord, ms in segments:
        if len(chord) < 2:
            _add(notes, chord[0] if chord else None, ms)
            continue
        top, other = chord
        other = top - 12 + (other - top) % 12
        n = max(1, int(round(ms / float(arpeggio_ms))))
        for k in range(n):
            _add(notes, other if k % 3 == 2 else top, ms * (k + 1) // n - ms * k // n)
    out = []
    for midi, ms in notes:
        name = None
        if midi is not None:
            midi = midi % 12 + 12 * min(8, max(3, midi // 12))
            name = "%s%d" % (NOTE_NAMES[midi % 12], midi // 12 - 1)
        while ms > 0:
            out.append((name, min(ms, MAX_MS)))
            ms -= MAX_MS
    while out and out[0][0] is None:
        out.pop(0)
    return out


def _add(notes, note, ms):
    if ms <= 0:
        return
    if notes and notes[-1][0] == note:
        notes[-1] = (note, notes[-1][1] + ms)
    else:
        notes.append((note, ms))
