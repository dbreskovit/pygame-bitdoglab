# Bancada de estabilidade
# Um pedido por segundo (SET_PIXEL + PING) durante 1 hora e uma linha de CSV
# por minuto. Ctrl+C encerra e salva o que já foi medido. Não toque na placa.
#   python bench/estabilidade.py [--minutos 60] [--porta COM3]

import argparse
import statistics
import sys
import time

from _comum import ambiente, salvar_csv

from bitdoglab import BitDogLab, protocol

COLUNAS = ["minuto", "pedidos", "respostas", "media_ms", "maximo_ms",
           "placa_enviadas", "host_recebidas", "perdidas", "reconexoes"]


def _delta(agora, antes, chave):
    if agora[chave] is None or antes[chave] is None:
        return None
    return agora[chave] - antes[chave]


def linha_do_minuto(minuto, tempos, agora, antes):
    ok = [t for t in tempos if t is not None]
    enviadas = _delta(agora, antes, "board_tx")
    recebidas = _delta(agora, antes, "host_rx_at_stats")
    if enviadas is not None and enviadas < 0:  # a placa reiniciou e zerou os contadores
        enviadas = recebidas = None
    return [
        minuto, len(tempos), len(ok),
        round(statistics.mean(ok), 3) if ok else None,
        round(max(ok), 3) if ok else None,
        enviadas, recebidas,
        None if enviadas is None or recebidas is None else enviadas - recebidas,
        _delta(agora, antes, "reconnects"),
    ]


def rodar(board, minutos, intervalo_s=1.0, janela_s=60.0, linhas=None):
    linhas = [] if linhas is None else linhas
    tempos = []
    antes = board.link_stats()
    inicio = time.monotonic()
    fim = inicio + minutos * 60.0
    prox_janela = inicio + janela_s
    i = 0
    while True:
        espera = inicio + i * intervalo_s - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        agora = time.monotonic()
        if agora >= prox_janela or agora >= fim:
            prox_janela += janela_s
            stats = board.link_stats()
            linha = linha_do_minuto(len(linhas) + 1, tempos, stats, antes)
            linhas.append(linha)
            print("  minuto %3d (faltam %2d min): %s/%s respostas, média %s ms, "
                  "perdidas %s, reconexões %s"
                  % (linha[0], max(0, round((fim - agora) / 60)), linha[2], linha[1],
                     linha[3], linha[7], linha[8]))
            antes, tempos = stats, []
        if agora >= fim:
            return linhas
        cor = (0, 40, 0) if i % 2 else (0, 0, 40)
        frame = protocol.build_frame(protocol.CMD_SET_PIXEL, bytes((2, 2) + cor))
        tempos.append(board._timed_ping(frame))
        i += 1


def totais(linhas):
    # soma as contagens; média ponderada pelas respostas; maior máximo
    def soma(col):
        valores = [linha[col] for linha in linhas if linha[col] is not None]
        return sum(valores) if valores else None

    c = COLUNAS.index
    respostas = soma(c("respostas"))
    medias = [(linha[c("media_ms")], linha[c("respostas")]) for linha in linhas
              if linha[c("media_ms")] is not None]
    maximos = [linha[c("maximo_ms")] for linha in linhas if linha[c("maximo_ms")] is not None]
    return [
        "total", soma(c("pedidos")), respostas,
        round(sum(m * n for m, n in medias) / respostas, 3) if respostas else None,
        max(maximos) if maximos else None,
        soma(c("placa_enviadas")), soma(c("host_recebidas")), soma(c("perdidas")),
        soma(c("reconexoes")),
    ]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bancada de estabilidade (Seção 4.3).")
    ap.add_argument("--minutos", type=float, default=60.0, help="duração (padrão 60)")
    ap.add_argument("--porta", help="porta serial (padrão: auto-detecta)")
    args = ap.parse_args(argv)

    linhas = []
    with BitDogLab(args.porta) as board:
        if board.firmware_version is None:
            sys.exit("A placa não respondeu ao PING: grave o firmware com bitdoglab-flash.")
        for chave, valor in ambiente(board):
            print("%-12s %s" % (chave, valor))
        print("\nRodando por %g minutos. Não toque na placa; Ctrl+C encerra antes.\n"
              % args.minutos)
        try:
            rodar(board, args.minutos, linhas=linhas)
        except KeyboardInterrupt:
            print("\nInterrompido: salvando os %d minuto(s) medidos." % len(linhas))
    if not linhas:
        sys.exit("Nada medido.")
    linhas.append(totais(linhas))
    print("\n" + "\n".join("%-15s %s" % par for par in zip(COLUNAS, linhas[-1])))
    print("\nResultado: %s" % salvar_csv("estabilidade.csv", COLUNAS, linhas))


if __name__ == "__main__":
    main()
