"""Gravador de firmware da BitDogLab — sem precisar de IDE (Thonny/mpremote)."""

import argparse
import os
import shutil
import string
import sys
import time

import serial

from . import protocol
from .connection import RESYNC, find_port

CHUNK = 256
BAUDRATE = 115200


class FlashError(Exception):
    pass


def _log(msg):
    print(msg)
    sys.stdout.flush()


def _repo_root():
    return os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def default_firmware_path():
    """Procura firmware/main.py no diretório atual e na raiz do projeto."""
    for base in (os.getcwd(), _repo_root()):
        candidate = os.path.join(base, "firmware", "main.py")
        if os.path.isfile(candidate):
            return candidate
    return None


def default_uf2_path():
    """Procura o MicroPython .uf2 do repositório oficial da BitDogLab."""
    for base in (os.getcwd(), _repo_root()):
        candidate = os.path.join(base, "BitDogLab-main", "Firmware", "BitDogLab_W.uf2")
        if os.path.isfile(candidate):
            return candidate
    return None


def find_bootsel_drive():
    """Retorna a raiz da unidade RPI-RP2 (placa em modo BOOTSEL), se houver."""
    if os.name == "nt":
        roots = ["%s:\\" % letter for letter in string.ascii_uppercase]
    else:
        media = "/media/%s" % os.environ.get("USER", "")
        roots = []
        for base in (media, "/run/media/%s" % os.environ.get("USER", ""), "/Volumes"):
            if os.path.isdir(base):
                roots += [os.path.join(base, d) for d in os.listdir(base)]
    for root in roots:
        info = os.path.join(root, "INFO_UF2.TXT")
        try:
            if os.path.isfile(info):
                with open(info, "r", errors="ignore") as fh:
                    if "RPI-RP2" in fh.read():
                        return root
        except OSError:
            continue
    return None


def wait_serial_port(timeout=45.0):
    """Espera a porta serial da placa aparecer (após gravar o .uf2)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        port = find_port()
        if port:
            return port
        time.sleep(0.5)
    return None


def _read_until(ser, pattern, timeout):
    deadline = time.time() + timeout
    buf = b""
    while time.time() < deadline:
        data = ser.read(256)
        if data:
            buf += data
            if pattern in buf:
                return buf
    raise FlashError(
        "a placa não respondeu como esperado (aguardando %r; recebido %r)"
        % (pattern, buf[-120:])
    )


def stop_listener(ser):
    """Se o listener do protocolo estiver transmitindo, pede para ele sair."""
    time.sleep(0.4)
    streaming = ser.in_waiting > 0
    ser.reset_input_buffer()
    if streaming:
        _log("Listener em execução detectado — enviando comando de manutenção...")
        ser.write(RESYNC + protocol.build_frame(protocol.CMD_EXIT_LISTENER))
        time.sleep(1.0)
        ser.reset_input_buffer()
    return streaming


def probe_repl(ser, timeout=2.0):
    """Interrompe qualquer programa (Ctrl-C) e verifica se o REPL responde."""
    ser.write(b"\r\x03")
    time.sleep(0.1)
    ser.write(b"\x03")
    time.sleep(0.2)
    ser.reset_input_buffer()
    ser.write(b"\r\n")
    try:
        _read_until(ser, b">>>", timeout)
        return True
    except FlashError:
        return False


def enter_raw_repl(ser):
    ser.reset_input_buffer()
    ser.write(b"\r\x01")  # Ctrl-A: raw REPL
    _read_until(ser, b"raw REPL; CTRL-B to exit", 3.0)


def exec_raw(ser, code, timeout=10.0):
    """Executa `code` no raw REPL e confere que não houve exceção na placa."""
    ser.write(code.encode() if isinstance(code, str) else code)
    ser.write(b"\x04")  # Ctrl-D: executa
    resp = _read_until(ser, b"\x04\x04", timeout)  # saída: OK <stdout> \x04 <stderr> \x04
    if b"OK" not in resp:
        raise FlashError("raw REPL não confirmou a execução: %r" % resp[-120:])
    stderr = resp.split(b"\x04")[-2] if resp.count(b"\x04") >= 2 else b""
    if stderr.strip():
        raise FlashError("erro na placa: %s" % stderr.decode(errors="replace").strip())


def write_board_file(ser, filename, data, log=_log):
    """Grava `data` em `filename` na flash da placa, em blocos, via raw REPL."""
    exec_raw(ser, "f = open(%r, 'wb')" % filename)
    total = len(data)
    for offset in range(0, total, CHUNK):
        chunk = data[offset:offset + CHUNK]
        exec_raw(ser, "f.write(%r)" % chunk)
        log("  gravando... %3d%%" % min(100, (offset + len(chunk)) * 100 // total))
    exec_raw(ser, "f.close()")


def start_maintenance_animation(ser, main_py_path, firmware_src, log=_log):
    """Grava manutencao.bdv (se existir ao lado do main.py) e liga a animação nativa do OLED
    durante a gravação."""
    bdv = os.path.join(os.path.dirname(main_py_path), "manutencao.bdv")
    firmware_src = firmware_src.replace(b"\r\n", b"\n")
    start = firmware_src.find(b"def anim_manutencao(")
    if start < 0 or not os.path.isfile(bdv):
        return
    try:
        with open(bdv, "rb") as fh:
            write_board_file(ser, "manutencao.bdv", fh.read(), lambda _m: None)
        source = firmware_src[start:firmware_src.index(b"\n\n\n", start)]
        exec_raw(ser, source + b"\nanim_manutencao()\n")
        log("Animação de manutenção ligada no OLED.")
    except (FlashError, ValueError) as exc:
        log("(sem animação no OLED: %s)" % exc)


def soft_reset(ser):
    """Sai do raw REPL e faz soft reset (roda o main.py recém-gravado)."""
    ser.write(b"\r\x02")  # Ctrl-B: volta ao REPL amigável
    time.sleep(0.3)
    ser.reset_input_buffer()
    ser.write(b"\x04")    # Ctrl-D no REPL amigável: soft reset


def verify_listener(ser, timeout=5.0):
    """Confirma que o listener novo está no ar; retorna a versão do firmware."""
    parser = protocol.FrameParser()
    ser.write(protocol.build_frame(protocol.CMD_PING))
    deadline = time.time() + timeout
    version = None
    while time.time() < deadline:
        for cmd, payload in parser.feed(ser.read(256) or b""):
            if cmd == protocol.CMD_PONG and payload:
                version = payload[0]
            elif cmd == protocol.CMD_INPUT_STATE and version is not None:
                return version
        if version is not None and parser.frames_ok > 2:
            return version
    return version


def _wait_bootsel_drive(timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        drive = find_bootsel_drive()
        if drive is not None:
            return drive
        time.sleep(0.5)
    return None


def _bootsel_via_repl(port, log):
    """MicroPython: entra em BOOTSEL executando machine.bootloader() no REPL."""
    port = port if port else find_port()
    if port is None:
        return
    try:
        ser = serial.Serial(port, BAUDRATE, timeout=0.2, write_timeout=2.0)
    except serial.SerialException:
        return
    try:
        if probe_repl(ser):
            log("REPL do MicroPython detectado — executando machine.bootloader()...")
            enter_raw_repl(ser)
            # A placa reinicia no meio da execução: envia e não espera resposta.
            ser.write(b"import machine\nmachine.bootloader()")
            ser.write(b"\x04")
            time.sleep(0.3)
    except (FlashError, serial.SerialException, OSError):
        pass
    finally:
        try:
            ser.close()
        except Exception:
            pass


def flash_uf2_only(uf2_path, port=None, log=_log):
    """Instala um .uf2 (ex.: outra versão do MicroPython) e nada mais."""
    if not os.path.isfile(uf2_path):
        raise FlashError("arquivo .uf2 não encontrado: %s" % uf2_path)

    drive = find_bootsel_drive()
    if drive is None:
        port = port or find_port()
        if port is None:
            raise FlashError(
                "Nenhuma BitDogLab encontrada (nem porta serial, nem unidade\n"
                "BOOTSEL). Segure o botão BOOTSEL do módulo Pico e conecte o USB."
            )
        log("Pedindo à placa (em %s) para entrar em modo BOOTSEL..." % port)
        try:
            ser = serial.Serial(port, BAUDRATE, timeout=0.2, write_timeout=2.0)
            ser.write(RESYNC + protocol.build_frame(protocol.CMD_EXIT_LISTENER))
            ser.close()
        except serial.SerialException as exc:
            raise FlashError("não foi possível abrir %s: %s" % (port, exc))
        drive = _wait_bootsel_drive(6.0)
        if drive is None:
            _bootsel_via_repl(port, log)
            drive = _wait_bootsel_drive(10.0)
        if drive is None:
            raise FlashError(
                "A placa não entrou em modo BOOTSEL. Entre manualmente:\n"
                "segure o botão BOOTSEL do módulo Pico, reconecte o USB e\n"
                "rode este comando de novo."
            )

    log("Placa em BOOTSEL (%s). Copiando %s ..." % (drive, os.path.basename(uf2_path)))
    try:
        shutil.copyfile(uf2_path, os.path.join(drive, os.path.basename(uf2_path)))
    except OSError:
        pass
    log("Copiado. Aguardando a placa reiniciar...")
    new_port = wait_serial_port()
    if new_port is None:
        raise FlashError("A porta serial não apareceu após gravar o .uf2.")
    try:
        ser = serial.Serial(new_port, BAUDRATE, timeout=0.2)
        time.sleep(0.5)
        ser.reset_input_buffer()
        version = verify_listener(ser)
        ser.close()
    except serial.SerialException:
        version = None
    if version is None:
        log("Gravado, mas o listener ainda não respondeu ao ping — replugue o USB.")
    else:
        log("Sucesso! Listener ativo (firmware v%d)." % version)
    return version


def flash(main_py_path, port=None, uf2_path=None, log=_log):
    with open(main_py_path, "rb") as fh:
        data = fh.read()
    log("Firmware a gravar: %s (%d bytes)" % (main_py_path, len(data)))

    port = port or find_port()
    if port is None:
        drive = find_bootsel_drive()
        if drive is None:
            raise FlashError(
                "Nenhuma BitDogLab encontrada.\n"
                "- Se a placa nunca recebeu MicroPython: segure o botão BOOTSEL,\n"
                "  conecte o USB (aparece a unidade RPI-RP2) e rode de novo.\n"
                "- Se já tem MicroPython: confira o cabo USB (precisa ser de dados)\n"
                "  e feche programas que possam estar usando a porta serial."
            )
        uf2 = uf2_path or default_uf2_path()
        if uf2 is None:
            raise FlashError(
                "Placa em modo BOOTSEL (%s), mas nenhum .uf2 do MicroPython foi\n"
                "encontrado. Baixe em https://micropython.org/download/RPI_PICO_W/\n"
                "e rode: python -m bitdoglab.flash --uf2 caminho/para/arquivo.uf2" % drive
            )
        log("Placa em modo BOOTSEL (%s). Instalando MicroPython: %s" % (drive, uf2))
        try:
            shutil.copyfile(uf2, os.path.join(drive, os.path.basename(uf2)))
        except OSError:
            pass
        log("MicroPython copiado. Aguardando a placa reiniciar...")
        port = wait_serial_port()
        if port is None:
            raise FlashError("A porta serial não apareceu após instalar o MicroPython.")

    log("Conectando em %s..." % port)
    try:
        ser = serial.Serial(port, BAUDRATE, timeout=0.2, write_timeout=2.0)
    except serial.SerialException as exc:
        raise FlashError(
            "Não foi possível abrir %s: %s\n(feche o Thonny/monitor serial e "
            "qualquer jogo usando a placa)" % (port, exc)
        )
    try:
        stop_listener(ser)
        if not probe_repl(ser):
            raise FlashError(
                "Não consegui acessar o REPL da placa.\n"
                "Coloque-a em modo manutenção: segure o botão A, reconecte o USB\n"
                "(pixel vermelho aceso) e rode este gravador de novo."
            )

        log("Gravando main.py na placa...")
        enter_raw_repl(ser)
        start_maintenance_animation(ser, main_py_path, data, log)
        write_board_file(ser, "main.py", data, log)

        log("Reiniciando a placa...")
        soft_reset(ser)
        time.sleep(1.5)
        ser.reset_input_buffer()
        version = verify_listener(ser)
    finally:
        ser.close()

    if version is None:
        log("Gravado, mas o listener ainda não respondeu ao ping.")
        log("Desconecte e reconecte o USB e rode: python examples/01_console_test.py")
    else:
        log("Sucesso! Listener ativo (firmware v%d). A placa está pronta." % version)
    return version


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="bitdoglab-flash",
        description="Grava o firmware listener na BitDogLab sem precisar de IDE.",
    )
    ap.add_argument(
        "firmware",
        nargs="?",
        help="caminho do main.py a gravar (padrão: firmware/main.py do projeto)",
    )
    ap.add_argument("--port", help='porta serial (ex.: COM5); padrão: auto-detectar')
    ap.add_argument(
        "--uf2",
        help="arquivo .uf2 do MicroPython para instalação inicial em modo BOOTSEL "
        "(padrão: BitDogLab-main/Firmware/BitDogLab_W.uf2 do projeto)",
    )
    ap.add_argument(
        "--uf2-only",
        action="store_true",
        help="grava apenas o .uf2 indicado em --uf2 e para, sem copiar o main.py",
    )
    args = ap.parse_args(argv)

    try:
        if args.uf2_only:
            if not args.uf2:
                ap.error("--uf2-only exige --uf2 caminho/para/arquivo.uf2")
            flash_uf2_only(args.uf2, port=args.port)
            return 0
        main_py = args.firmware or default_firmware_path()
        if not main_py or not os.path.isfile(main_py):
            ap.error(
                "firmware/main.py não encontrado — rode a partir da raiz do projeto "
                "ou informe o caminho: python -m bitdoglab.flash caminho/para/main.py"
            )
        flash(main_py, port=args.port, uf2_path=args.uf2)
        return 0
    except FlashError as exc:
        _log("ERRO: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
