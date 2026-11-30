import csv
import os
import statistics
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
# BENCH_RESULTADOS troca a pasta de saída (ex.: uma por placa)
RESULTADOS = (os.environ.get("BENCH_RESULTADOS")
              or os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados"))

# usa a biblioteca desta árvore mesmo sem "pip install -e ."
sys.path.insert(0, os.path.join(RAIZ, "src"))


def resumo(valores):
    return {
        "n": len(valores),
        "media": statistics.mean(valores),
        "mediana": statistics.median(valores),
        "desvio": statistics.stdev(valores) if len(valores) > 1 else 0.0,
        "minimo": min(valores),
        "maximo": max(valores),
        "p95": (statistics.quantiles(valores, n=20, method="inclusive")[-1]
                if len(valores) > 1 else valores[0]),
    }


def salvar_csv(nome, cabecalho, linhas):
    os.makedirs(RESULTADOS, exist_ok=True)
    caminho = os.path.join(RESULTADOS, nome)
    with open(caminho, "w", newline="", encoding="utf-8") as fh:
        escritor = csv.writer(fh)
        escritor.writerow(cabecalho)
        escritor.writerows(linhas)
    return caminho


def ambiente(board=None):
    import platform
    import serial
    itens = [
        ("sistema", platform.platform()),
        ("processador", platform.processor()),
        ("python", platform.python_version()),
        ("pyserial", serial.__version__),
    ]
    try:
        import pygame
        itens.append(("pygame", pygame.version.ver))
    except ImportError:
        pass
    if board is not None:
        itens += [("porta", board.port), ("firmware", board.firmware_version),
                  ("unique_id", board.unique_id)]
    return itens