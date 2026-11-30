"""Transporte serial: descoberta de placas, thread leitora, envio e reconexão."""

import re
import struct
import threading
import time
from typing import List, Optional, Tuple

import serial
from serial.tools import list_ports

from . import protocol

#: VID USB da Raspberry Pi (RP2040 rodando MicroPython enumera como 2E8A:0005).
RPI_VID = 0x2E8A

BAUDRATE = 115200  # nominal; a CDC USB do RP2040 ignora o valor na prática

#: Preâmbulo que completa um frame truncado no firmware (falha no checksum e é
#: descartado); com o firmware ocioso, os bytes nulos são ignorados.
RESYNC = bytes(258)

SILENCE_S = 0.5


def _count_frames(data):
    # type: (bytes) -> int
    """Quantos frames há em `data` (frames concatenados, a partir do início)."""
    n = i = 0
    while i + 3 < len(data) and data[i] == protocol.SOF:
        i += data[i + 2] + 4
        n += 1
    return n


class BitDogLabError(Exception):
    """Erro genérico da biblioteca."""


class BoardNotFoundError(BitDogLabError):
    """Nenhuma BitDogLab encontrada nas portas seriais."""


def find_ports():
    # type: () -> List[str]
    """Todas as portas seriais com VID da Raspberry Pi (0x2E8A), em ordem."""
    return sorted((info.device for info in list_ports.comports() if info.vid == RPI_VID),
                  key=_ordem_da_porta)


def _ordem_da_porta(nome):
    # type: (str) -> List[object]
    return [(0, int(s)) if s.isdigit() else (1, s) for s in re.split(r"(\d+)", nome)]


def find_port():
    # type: () -> Optional[str]
    """Procura a primeira porta serial com VID da Raspberry Pi (0x2E8A)."""
    ports = find_ports()
    return ports[0] if ports else None


def _probe(port, timeout=1.0):
    # type: (str, float) -> Optional[Tuple[int, Optional[str]]]
    """Abre `port`, manda PING e devolve (versao_fw, unique_id) ou None."""
    try:
        ser = serial.Serial(port, BAUDRATE, timeout=0.05, write_timeout=0.5)
    except (serial.SerialException, OSError):
        return None
    try:
        ser.reset_input_buffer()
        ser.write(RESYNC + protocol.build_frame(protocol.CMD_PING))
        parser = protocol.FrameParser()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for cmd, payload in parser.feed(ser.read(64)):
                if cmd == protocol.CMD_PONG and payload:
                    return payload[0], (payload[1:9].hex() or None)
    except (serial.SerialException, OSError):
        pass
    finally:
        ser.close()
    return None


def list_boards(timeout=1.0):
    # type: (float) -> List[Tuple[str, Optional[str], int]]
    """Lista as BitDogLabs conectadas que respondem ao PING."""
    boards = []
    for port in find_ports():
        found = _probe(port, timeout)
        if found:
            boards.append((port, found[1], found[0]))
    return boards


class SerialConnection:
    """Mixin com o ciclo de vida da porta serial da BitDogLab."""

    def _init_connection(self, port, serial_id, auto_reconnect):
        # type: (Optional[str], Optional[str], bool) -> None
        self._explicit_port = port
        self._serial_id = serial_id.lower() if serial_id else None
        self.port = None  # type: Optional[str]
        self.auto_reconnect = auto_reconnect
        self.firmware_version = None  # type: Optional[int]
        self.unique_id = None         # type: Optional[str]  # 16 hex, do PONG
        self.frames_sent = 0
        self.frames_received = 0
        self.writes_dropped = 0   # escritas descartadas por saturação (write_timeout)
        self.reconnects = 0       # reaberturas da porta após uma queda
        self._board_stats = None
        self._stats_evt = threading.Event()
        self._ser = None  # type: Optional[serial.Serial]
        self._parser = protocol.FrameParser()
        self._state_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._connected = threading.Event()
        self._closing = threading.Event()
        self._pong = threading.Event()

    def _connect(self):
        """Abre a porta (lança exceção se falhar) e inicia a thread leitora."""
        self._open_port()
        self._reader = threading.Thread(
            target=self._reader_loop, name="bitdoglab-reader", daemon=True
        )
        self._reader.start()

    @property
    def is_connected(self):
        # type: () -> bool
        """True se a porta serial está aberta e operante."""
        return self._connected.is_set()

    def _open_port(self):
        """Abre (ou reabre) a porta serial. Lança exceção na primeira conexão."""
        if self._explicit_port:
            ports = [self._explicit_port]
        elif self._serial_id:
            boards = list_boards()
            port = next(
                (p for p, uid, _fw in boards if uid and uid.startswith(self._serial_id)),
                None,
            )
            if port is None:
                raise BoardNotFoundError(
                    "Nenhuma BitDogLab com unique_id %r. Placas encontradas: %s"
                    % (self._serial_id, [(p, uid) for p, uid, _fw in boards] or "nenhuma")
                )
            ports = [port]
        else:
            ports = find_ports()
        if not ports:
            raise BoardNotFoundError(
                "Nenhuma BitDogLab encontrada. Verifique o cabo USB, se o "
                "firmware listener foi gravado (docs/FLASHING.md) e se nenhum "
                "outro programa (ex.: Thonny) está usando a porta serial."
            )
        erros = []
        for port in ports:
            try:
                self._ser = serial.Serial(
                    port, BAUDRATE, timeout=0.05, write_timeout=0.5
                )
                break
            except serial.SerialException as exc:
                erros.append("%s: %s" % (port, exc))
        else:
            raise BitDogLabError(
                "Não foi possível abrir %s (a porta pode estar em uso por "
                "outro programa, como o Thonny)" % "; ".join(erros)
            )
        self.port = port
        self._ser.reset_input_buffer()
        self._parser.reset()
        self._connected.set()
        self._send_raw(RESYNC)
        self._on_connect()

    def _drop_connection(self):
        self._connected.clear()
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def _disconnect(self):
        """Para a thread leitora e fecha a porta (sem reconexão)."""
        self._closing.set()
        self._connected.clear()
        if self._reader.is_alive() and threading.current_thread() is not self._reader:
            self._reader.join(timeout=1.0)
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def _reader_loop(self):
        """Thread daemon: drena a serial, decodifica frames e atualiza o cache."""
        last_rx = time.monotonic()
        while not self._closing.is_set():
            if not self._connected.is_set():
                if not self.auto_reconnect:
                    return
                time.sleep(0.5)
                try:
                    self._open_port()
                except BitDogLabError:
                    continue
                self.reconnects += 1
                last_rx = time.monotonic()
                continue
            try:
                data = self._ser.read(1)
                if data:
                    pending = getattr(self._ser, "in_waiting", 0)
                    if pending:
                        data += self._ser.read(pending)
            except (serial.SerialException, OSError, TypeError):
                self._drop_connection()
                continue
            if not data:
                if time.monotonic() - last_rx > SILENCE_S:
                    self._send_raw(RESYNC)
                    last_rx = time.monotonic()
                continue
            last_rx = time.monotonic()
            for cmd, payload in self._parser.feed(data):
                self.frames_received += 1
                self._handle_frame(cmd, payload)

    def _on_pong(self, payload):
        # type: (bytes) -> None
        if payload:
            self.firmware_version = payload[0]
        if len(payload) >= 9:
            self.unique_id = payload[1:9].hex()
        self._pong.set()

    def _send(self, cmd, payload=b""):
        # type: (int, bytes) -> bool
        """Escreve um frame. Retorna False (sem lançar) se desconectado."""
        return self._send_raw(protocol.build_frame(cmd, payload))

    def _send_raw(self, data):
        # type: (bytes) -> bool
        """Escreve bytes já emoldurados (um ou mais frames) numa única chamada."""
        with self._write_lock:
            ser = self._ser
            if ser is None or not self._connected.is_set():
                return False
            try:
                ser.write(data)
            except serial.SerialTimeoutException:
                self.writes_dropped += 1
                return False
            except (serial.SerialException, OSError):
                self._drop_connection()
                return False
            self.frames_sent += _count_frames(data)
            return True

    def ping(self, timeout=1.0):
        # type: (float) -> Optional[float]
        """Mede o tempo de ida e volta até a placa, em milissegundos."""
        return self._timed_ping(b"", timeout)

    def _timed_ping(self, before, timeout=1.0):
        # type: (bytes, float) -> Optional[float]
        """Como ping(), mas escreve os frames de `before` logo antes do PING."""
        self._pong.clear()
        t0 = time.perf_counter()
        if not self._send_raw(before + protocol.build_frame(protocol.CMD_PING)):
            return None
        if not self._pong.wait(timeout):
            return None
        return (time.perf_counter() - t0) * 1000.0

    def _on_stats(self, payload):
        # type: (bytes) -> None
        self._board_stats = struct.unpack(">IIII", payload) + (self.frames_received,)
        self._stats_evt.set()

    def link_stats(self, timeout=1.0):
        # type: (float) -> dict
        """Contadores do enlace nos dois lados (host e placa)."""
        self._stats_evt.clear()
        answered = self._send(protocol.CMD_GET_STATS) and self._stats_evt.wait(timeout)
        board = self._board_stats if answered else (None,) * 5
        return {
            "frames_sent": self.frames_sent,
            "frames_received": self.frames_received,
            "frames_bad": self._parser.frames_bad,
            "writes_dropped": self.writes_dropped,
            "reconnects": self.reconnects,
            "board_rx_ok": board[0],
            "board_rx_bad": board[1],
            "board_errors": board[2],
            "board_tx": board[3],
            "host_rx_at_stats": board[4],
        }
