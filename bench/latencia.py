# Bancada de latência
# Saídas: comando + PING no mesmo envio (o PONG só volta depois da saída).
# Entradas: CMD_SIM_INPUT, medido até o valor chegar ao cache; inclui a ida
# do comando, então é um limite superior. Não toque na placa.
#   python bench/latencia.py [-n 200] [--porta COM3]

import argparse
import random
import struct
import sys
import time

from _comum import ambiente, resumo, salvar_csv

from bitdoglab import BitDogLab, protocol

LIMIAR_MS = 1000.0 / 30  # um quadro a 30 fps
VOLUME_PADRAO = 234


def _espera(condicao, timeout=1.0):
    fim = time.perf_counter() + timeout
    while time.perf_counter() < fim:
        if condicao():
            return time.perf_counter()
        time.sleep(0)
    return None


def _pausa():
    # aleatória para não sincronizar com o report de 16 ms
    time.sleep(random.uniform(0.02, 0.04))


def medir_ping(board, i):
    return board.ping()


def medir_matriz(board, i):
    cor = (0, 0, 40) if i % 2 else (0, 40, 0)
    frame = protocol.build_frame(protocol.CMD_SET_PIXEL, bytes((i % 5, i // 5 % 5) + cor))
    return board._timed_ping(frame)


def medir_buzzer(board, i):
    frame = protocol.build_frame(protocol.CMD_PLAY_TONE, struct.pack(">HH", 440, 5))
    return board._timed_ping(frame)


def medir_botao(board, i):
    board.was_pressed("A")
    t0 = time.perf_counter()
    board._send(protocol.CMD_SIM_INPUT, struct.pack(">BHHH", protocol.BTN_BIT_A, 0xFFFF, 0, 40))
    t1 = _espera(lambda: board.was_pressed("A"))
    _espera(lambda: not board.is_pressed("A"))
    return None if t1 is None else (t1 - t0) * 1000.0


def medir_joystick(board, i):
    valor = 1234 if i % 2 else 64321
    t0 = time.perf_counter()
    board._send(protocol.CMD_SIM_INPUT, struct.pack(">BHHH", 0, valor, valor, 40))
    t1 = _espera(lambda: board.get_joystick_raw() == (valor, valor))
    _espera(lambda: board.get_joystick_raw() != (valor, valor))
    return None if t1 is None else (t1 - t0) * 1000.0


EVENTOS = [
    ("ping", medir_ping),
    ("saida_matriz", medir_matriz),
    ("saida_buzzer", medir_buzzer),
    ("entrada_botao", medir_botao),
    ("entrada_joystick", medir_joystick),
]


def medir(board, n):
    # devolve {evento: [ms, ...]} e {evento: perdidas}
    amostras, perdidas = {}, {}
    board.ping()
    board._send(protocol.CMD_SET_VOLUME, b"\x00")  # buzzer mudo
    try:
        for nome, funcao in EVENTOS:
            amostras[nome], perdidas[nome] = [], 0
            for i in range(n):
                ms = funcao(board, i)
                if ms is None:
                    perdidas[nome] += 1
                else:
                    amostras[nome].append(ms)
                _pausa()
            print("  %-17s %d/%d" % (nome, len(amostras[nome]), n))
    finally:
        board._send(protocol.CMD_SET_VOLUME, bytes((VOLUME_PADRAO,)))
        board.clear()
    return amostras, perdidas


def relatorio(amostras, perdidas):
    campos = ("n", "media", "mediana", "desvio", "minimo", "maximo", "p95")
    linhas = []
    print("\n%-17s %5s %8s %8s %8s %8s %8s %8s  perdidas  p95 < %.1f ms"
          % (("evento",) + campos + (LIMIAR_MS,)))
    for nome, valores in amostras.items():
        if not valores:
            print("%-17s nenhuma resposta" % nome)
            continue
        r = resumo(valores)
        dentro = "sim" if r["p95"] < LIMIAR_MS else "NAO"
        print("%-17s %5d %8.3f %8.3f %8.3f %8.3f %8.3f %8.3f  %8d  %s"
              % ((nome,) + tuple(r[c] for c in campos) + (perdidas[nome], dentro)))
        linhas.append([nome] + [r["n"]] + ["%.3f" % r[c] for c in campos[1:]]
                      + [perdidas[nome], dentro])
    print("\nResumo:   %s" % salvar_csv(
        "latencia.csv",
        ["evento"] + [c + ("" if c == "n" else "_ms") for c in campos]
        + ["perdidas", "p95_dentro_do_limiar"], linhas))
    print("Amostras: %s" % salvar_csv(
        "latencia_amostras.csv", ["evento", "i", "ms"],
        [(nome, i, "%.3f" % ms) for nome, valores in amostras.items()
         for i, ms in enumerate(valores)]))
    return linhas


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bancada de latência (Seção 4.2).")
    ap.add_argument("-n", type=int, default=200, help="repetições por evento (padrão 200)")
    ap.add_argument("--porta", help="porta serial (padrão: auto-detecta)")
    args = ap.parse_args(argv)

    with BitDogLab(args.porta) as board:
        if board.firmware_version is None:
            sys.exit("A placa não respondeu ao PING: grave o firmware com bitdoglab-flash.")
        for chave, valor in ambiente(board):
            print("%-12s %s" % (chave, valor))
        print("\nMedindo %d repetições por evento. Não toque na placa.\n" % args.n)
        amostras, perdidas = medir(board, args.n)
    relatorio(amostras, perdidas)


if __name__ == "__main__":
    main()
