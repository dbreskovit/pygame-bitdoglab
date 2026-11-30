# Bancada de robustez
# Provoca os cenários de falha e registra o comportamento e se a biblioteca
# se recuperou sozinha. O do cabo é manual: o script pede para tirar e pôr.
#   python bench/robustez.py [--porta COM3] [--sem-cabo]

import argparse
import os
import subprocess
import sys
import time

from _comum import RAIZ, ambiente, salvar_csv

from bitdoglab import BitDogLab, BitDogLabError, protocol

_FILHO = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from bitdoglab import BitDogLab, protocol
board = BitDogLab(sys.argv[2])
board.fill("red")
board.play_tone(880, 3000)
board._ser.write(protocol.build_frame(protocol.CMD_DRAW_FRAME, bytes(75))[:20])
board._ser.flush()
os._exit(1)
"""


def _espera(condicao, timeout):
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.05)
    return False


def _tempo_ate_responder(board, timeout=5.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if board.ping(timeout=0.3) is not None:
            return time.monotonic() - t0
    return None


def porta_inexistente(porta):
    try:
        BitDogLab("COM_INEXISTENTE_99").close()
    except BitDogLabError as exc:
        return "exceção %s: %s" % (type(exc).__name__, str(exc)[:70]), "sim"
    return "abriu uma porta que não existe", "nao"


def porta_ocupada(porta):
    with BitDogLab(porta) as primeira:
        try:
            BitDogLab(primeira.port).close()
        except BitDogLabError as exc:
            ok = primeira.ping() is not None
            return ("exceção %s na 2ª abertura; a 1ª conexão %s"
                    % (type(exc).__name__, "seguiu funcionando" if ok else "PAROU")), \
                "sim" if ok else "nao"
        return "o sistema permitiu a 2ª abertura (porta não exclusiva)", "n/a"


def saturacao(porta, n=5000):
    quadro = [(40, 0, 0)] * 25
    with BitDogLab(porta) as board:
        antes = board.link_stats()
        t0 = time.monotonic()
        for _ in range(n):
            board.draw_matrix(quadro)
        dur = time.monotonic() - t0
        volta = _tempo_ate_responder(board)
        depois = board.link_stats()
        if volta is None or depois["board_rx_ok"] is None:
            return "%d quadros em %.1f s; a placa não voltou a responder" % (n, dur), "nao"
        enviados = depois["frames_sent"] - antes["frames_sent"]
        recebidos = (depois["board_rx_ok"] + depois["board_rx_bad"]
                     - antes["board_rx_ok"] - antes["board_rx_bad"])
        return ("%d quadros em %.1f s (%.0f/s): %d escritas descartadas, %d reconexões, "
                "%d frames perdidos; respondeu ao ping %.2f s depois"
                % (n, dur, n / dur, depois["writes_dropped"] - antes["writes_dropped"],
                   depois["reconnects"] - antes["reconnects"], enviados - recebidos, volta)), "sim"


def mensagens_invalidas(porta):
    bom = protocol.build_frame(protocol.CMD_SET_PIXEL, bytes((2, 2, 0, 40, 0)))
    corrompido = bytearray(bom)
    corrompido[-1] ^= 0xFF  # checksum errado
    truncado = protocol.build_frame(protocol.CMD_DRAW_FRAME, bytes(75))[:20]
    lixo = bytes(range(1, 60)).replace(bytes((protocol.SOF,)), b"")
    with BitDogLab(porta) as board:
        antes = board.link_stats()
        board._send_raw(lixo + bytes(corrompido) + bom)
        meio = board.link_stats()
        board._send_raw(truncado)
        volta = _tempo_ate_responder(board)
        if volta is None or meio["board_rx_bad"] is None:
            return "a placa parou de responder depois das mensagens inválidas", "nao"
        return ("lixo e checksum errado: %d frame(s) descartado(s) pela placa, sem erro; "
                "frame truncado: a placa voltou a responder em %.2f s"
                % (meio["board_rx_bad"] - antes["board_rx_bad"], volta)), "sim"


def timeout_da_placa(porta):
    with BitDogLab(porta) as board:
        board._send(protocol.CMD_EXIT_LISTENER)  # a placa fica muda
        time.sleep(0.5)
        t0 = time.monotonic()
        rtt = board.ping(timeout=1.0)
        board.get_joystick()
        board.set_pixel(0, 0, "red")
        gasto = time.monotonic() - t0
        board._send_raw(b"\r\x03\x03")
        time.sleep(0.3)
        board._send_raw(b"\x04")
        volta = _tempo_ate_responder(board, timeout=8.0)
        if rtt is not None:
            return "a placa respondeu ao ping com o listener encerrado (inesperado)", "nao"
        return ("ping devolveu None em %.2f s, sem exceção; leituras e escritas não "
                "bloquearam; listener reiniciado pelo script %s"
                % (gasto, "respondeu em %.1f s" % volta if volta else "NÃO respondeu")), \
            "nao (exige reiniciar o listener)" if volta else "nao"


def encerramento_abrupto(porta):
    with BitDogLab(porta) as board:
        porta = board.port
    subprocess.call([sys.executable, "-c", _FILHO, os.path.join(RAIZ, "src"), porta])
    t0 = time.monotonic()
    try:
        board = BitDogLab(porta)
    except BitDogLabError as exc:
        return "a porta não foi liberada: %s" % str(exc)[:60], "nao"
    with board:
        volta = _tempo_ate_responder(board)
        if volta is None:
            return "porta liberada, mas a placa não respondeu", "nao"
        return ("porta liberada pelo sistema; nova conexão respondeu em %.2f s, mesmo com "
                "um frame truncado pendente" % (time.monotonic() - t0)), "sim"


def cabo(porta, espera=60.0):
    with BitDogLab(porta) as board:
        print("\n>>> DESCONECTE o cabo USB da placa agora (até %d s)..." % espera)
        if not _espera(lambda: not board.is_connected, espera):
            return "o cabo não foi desconectado (cenário não executado)", "n/a"
        t0 = time.monotonic()
        board.get_joystick()
        board.set_pixel(2, 2, "red")
        print(">>> Desconexão percebida. RECONECTE o cabo (até %d s)..." % espera)
        if not _espera(lambda: board.is_connected, espera):
            return "desconexão percebida; a placa não voltou em %d s" % espera, "nao"
        volta = _tempo_ate_responder(board, timeout=8.0)
        return ("desconexão percebida; leitura e escrita sem exceção; reconectou sozinha "
                "%.1f s depois e %s (reconexões: %d)"
                % (time.monotonic() - t0,
                   "respondeu ao ping" if volta is not None else "NÃO respondeu ao ping",
                   board.reconnects)), "sim" if volta is not None else "nao"


CENARIOS = [
    ("porta inexistente", porta_inexistente),
    ("porta ocupada", porta_ocupada),
    ("saturação do buffer", saturacao),
    ("mensagens inválidas", mensagens_invalidas),
    ("timeout da placa", timeout_da_placa),
    ("encerramento abrupto", encerramento_abrupto),
    ("desconexão física", cabo),
]


def rodar(porta, sem_cabo=False):
    linhas = []
    for nome, funcao in CENARIOS:
        if sem_cabo and funcao is cabo:
            continue
        print("- %s..." % nome)
        try:
            observado, recuperou = funcao(porta)
        except Exception as exc:
            observado, recuperou = "o script falhou: %r" % (exc,), "nao"
        print("    %s  [recuperou: %s]" % (observado, recuperou))
        linhas.append((nome, observado, recuperou))
        time.sleep(1.0)
    return linhas


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bancada de robustez (Seção 4.4).")
    ap.add_argument("--porta", help="porta serial (padrão: auto-detecta)")
    ap.add_argument("--sem-cabo", action="store_true", help="pula o cenário manual do cabo")
    args = ap.parse_args(argv)

    with BitDogLab(args.porta) as board:
        if board.firmware_version is None:
            sys.exit("A placa não respondeu ao PING: grave o firmware com bitdoglab-flash.")
        for chave, valor in ambiente(board):
            print("%-12s %s" % (chave, valor))
    print()
    linhas = rodar(args.porta, args.sem_cabo)
    print("\nResultado: %s" % salvar_csv(
        "robustez.csv", ["cenario", "comportamento_observado", "recuperou_sem_intervencao"], linhas))

if __name__ == "__main__":
    main()