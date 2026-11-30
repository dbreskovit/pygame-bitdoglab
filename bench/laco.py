# Custo da biblioteca no laço do jogo
# Mede cada método da API em N chamadas seguidas e um laço Pygame a 60 fps,
# sem e com a biblioteca. Rode uma placa por vez. Não toque na placa.
#   python bench/laco.py [-n 2000] [-d 60] [--porta COM3]

import argparse
import sys
import time

from _comum import ambiente, resumo, salvar_csv

from bitdoglab import BitDogLab, protocol

FPS = 60
QUADRO_MS = 1000.0 / FPS
ATRASO_MS = 1.5 * QUADRO_MS  # quadro atrasado: mais de 25 ms
VOLUME_PADRAO = 234


def _chamadas(board):
    return [
        ("get_joystick", lambda i: board.get_joystick()),
        ("is_pressed", lambda i: board.is_pressed("A")),
        ("was_pressed", lambda i: board.was_pressed("A")),
        ("set_pixel", lambda i: board.set_pixel(i % 5, (i // 5) % 5, "red")),
        ("play_tone", lambda i: board.play_tone("A5", 20)),
    ]


def medir_chamadas(board, n):
    amostras = {}
    for nome, chamar in _chamadas(board):
        valores = []
        for i in range(n):
            t0 = time.perf_counter()
            chamar(i)
            valores.append((time.perf_counter() - t0) * 1e6)
        amostras[nome] = valores
        time.sleep(0.2)
    board.clear()
    return amostras


def medir_laco(board, segundos):
    # devolve (tempo de quadro, tempo na API) em ms; board=None só desenha (referência)
    import pygame
    tela = pygame.display.set_mode((320, 240))
    relogio = pygame.time.Clock()
    quadros, na_api = [], []
    x = y = 2
    fim = time.perf_counter() + segundos
    anterior = time.perf_counter()
    while time.perf_counter() < fim:
        pygame.event.pump()
        api = 0.0
        if board is not None:
            t0 = time.perf_counter()
            dx, dy = board.get_joystick()
            board.was_pressed("A")
            board.was_pressed("B")
            x = max(0, min(4, x + round(dx)))
            y = max(0, min(4, y - round(dy)))
            board.set_pixel(x, y, "red")
            api = (time.perf_counter() - t0) * 1000
        tela.fill((0, 0, 0))
        pygame.draw.circle(tela, (255, 200, 0), (40 + 60 * x, 30 + 45 * y), 20)
        pygame.display.flip()
        relogio.tick(FPS)
        agora = time.perf_counter()
        quadros.append((agora - anterior) * 1000)
        na_api.append(api)
        anterior = agora
    if board is not None:
        board.clear()
    return quadros[1:], na_api[1:]


def relatorio(chamadas, laco):
    campos = ("n", "media", "mediana", "desvio", "minimo", "maximo", "p95")
    linhas = []
    print("\nCusto de cada chamada (microssegundos)")
    print("%-14s" % "método" + "".join("%10s" % c for c in campos))
    for nome, valores in chamadas.items():
        r = resumo(valores)
        linhas.append([nome] + ["%d" % r["n"]] + ["%.1f" % r[c] for c in campos[1:]])
        print("%-14s" % nome + "".join("%10s" % v for v in linhas[-1][1:]))
    print("Resumo: %s" % salvar_csv("laco_chamadas.csv", ["metodo"] + [
        c if c == "n" else c + "_us" for c in campos], linhas))

    linhas = []
    print("\nLaço a %d fps (ms)" % FPS)
    for modo, (quadros, na_api) in laco.items():
        r, a = resumo(quadros), resumo(na_api)
        atrasados = sum(q > ATRASO_MS for q in quadros)
        linhas.append([modo, r["n"], "%.2f" % r["media"], "%.2f" % r["p95"], "%.2f" % r["maximo"],
                       atrasados, "%.3f" % a["media"], "%.3f" % a["maximo"]])
        print("%-15s quadros=%d  média=%s  p95=%s  máx=%s  atrasados=%d  "
              "API média=%s  API máx=%s" % tuple(linhas[-1]))
    print("Resumo: %s" % salvar_csv("laco_quadros.csv", [
        "modo", "quadros", "media_ms", "p95_ms", "maximo_ms", "atrasados",
        "api_media_ms", "api_maximo_ms"], linhas))
    return linhas


def rodar(board, n, segundos):
    import pygame
    pygame.init()
    try:
        board._send(protocol.CMD_SET_VOLUME, b"\x00")
        chamadas = medir_chamadas(board, n)
        laco = {"sem biblioteca": medir_laco(None, segundos),
                "com biblioteca": medir_laco(board, segundos)}
    finally:
        board._send(protocol.CMD_SET_VOLUME, bytes((VOLUME_PADRAO,)))
        pygame.quit()
    return relatorio(chamadas, laco), chamadas, laco


def main(argv=None):
    ap = argparse.ArgumentParser(description="Custo da biblioteca no laço do jogo.")
    ap.add_argument("-n", type=int, default=2000, help="chamadas por método (padrão 2000)")
    ap.add_argument("-d", type=float, default=60, help="segundos de laço em cada modo (padrão 60)")
    ap.add_argument("--porta", help="porta serial (padrão: auto-detecta)")
    args = ap.parse_args(argv)

    with BitDogLab(args.porta) as board:
        if board.firmware_version is None:
            sys.exit("A placa não respondeu ao PING: grave o firmware com bitdoglab-flash.")
        for chave, valor in ambiente(board):
            print("%-12s %s" % (chave, valor))
        print("\n%d chamadas por método e %g s de laço em cada modo. Não toque na placa."
              % (args.n, args.d))
        rodar(board, args.n, args.d)


if __name__ == "__main__":
    main()
