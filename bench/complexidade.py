# Complexidade de integração: compara as duas versões da PoC. 
# Linhas de código não contam vazias, comentários nem docstrings;
# python -m bench/complexidade.py

import ast
import io
import os
import tokenize

from _comum import RAIZ, salvar_csv

POC = os.path.join(RAIZ, "PoC", "teste_comparacao")
TUDO = object()

VERSOES = {
    "com biblioteca": ["com_biblioteca.py"],
    "sem biblioteca": ["sem_biblioteca_firmware.py", "sem_biblioteca_jogo.py"],
}

# Nomes do nível do módulo que só existem para falar com a placa. O firmware
# conta inteiro; chamar a API é uso, não comunicação.
COMUNICACAO = {
    "com_biblioteca.py": set(),
    "sem_biblioteca_firmware.py": TUDO,
    "sem_biblioteca_jogo.py": {
        "Placa", "checksum", "SOF", "CMD_MATRIZ", "CMD_NOTAS", "CMD_MAIS_NOTAS", "CMD_RGB",
        "CMD_SOM", "CMD_TEXTO", "CMD_PAINEL", "CMD_TELA", "CMD_ENTRADAS", "BOTOES", "RPI_VID", "BAUDRATE",
        "ZONA_MORTA", "struct", "threading", "time", "serial", "serial.tools.list_ports",
    },
}

ETAPAS = {
    "com biblioteca": [
        "pip install da biblioteca (traz o pyserial) e do pygame",
        "bitdoglab-flash (grava o MicroPython e o listener, sem IDE)",
    ],
    "sem biblioteca": [
        "instalar uma IDE de MicroPython (Thonny)",
        "gravar o .uf2 do MicroPython na placa em modo BOOTSEL",
        "copiar o driver do OLED (ssd1306.py) do repositório da BitDogLab para a placa",
        "abrir o firmware na IDE e salvá-lo na placa como main.py",
        "pip install pyserial pygame",
        "fechar a IDE para liberar a porta serial antes de rodar o jogo",
    ],
}


def linhas_de_codigo(fonte, arvore):
    linhas = set()
    ignorar = (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
               tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER)
    for tok in tokenize.generate_tokens(io.StringIO(fonte).readline):
        if tok.type not in ignorar:
            linhas.update(range(tok.start[0], tok.end[0] + 1))
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(no):
            doc = no.body[0]
            linhas.difference_update(range(doc.lineno, doc.end_lineno + 1))
    return linhas


def _nomes(no):
    if isinstance(no, (ast.ClassDef, ast.FunctionDef)):
        return {no.name}
    if isinstance(no, ast.Assign):
        return {alvo.id for alvo in no.targets if isinstance(alvo, ast.Name)}
    if isinstance(no, ast.Import):
        return {apelido.name for apelido in no.names}
    if isinstance(no, ast.ImportFrom):
        return {no.module}
    return set()


def medir(arquivo):
    with open(os.path.join(POC, arquivo), encoding="utf-8") as fh:
        fonte = fh.read()
    arvore = ast.parse(fonte)
    codigo = linhas_de_codigo(fonte, arvore)
    marcados = COMUNICACAO[arquivo]
    if marcados is TUDO:
        comunicacao = set(codigo)
    else:
        comunicacao = set()
        for no in arvore.body:
            if _nomes(no) & marcados:
                comunicacao.update(range(no.lineno, no.end_lineno + 1))
        comunicacao &= codigo
    nos = list(ast.walk(arvore))
    return {
        "linhas de código": len(codigo),
        "funções e classes": sum(isinstance(n, (ast.FunctionDef, ast.ClassDef)) for n in nos),
        "chamadas": sum(isinstance(n, ast.Call) for n in nos),
        "linhas de comunicação": len(comunicacao),
    }


def comparar():
    resultado = {}
    for versao, arquivos in VERSOES.items():
        total = {}
        for arquivo in arquivos:
            for metrica, valor in medir(arquivo).items():
                total[metrica] = total.get(metrica, 0) + valor
        total["arquivos"] = len(arquivos)
        total["etapas de configuração"] = len(ETAPAS[versao])
        resultado[versao] = total
    return resultado


def main():
    resultado = comparar()
    com, sem = resultado["com biblioteca"], resultado["sem biblioteca"]
    linhas = []
    print("%-24s %15s %15s %10s" % ("métrica", "sem biblioteca", "com biblioteca", "redução"))
    for metrica in ("arquivos", "linhas de código", "funções e classes", "chamadas",
                    "linhas de comunicação", "etapas de configuração"):
        reducao = "%.0f%%" % (100.0 * (sem[metrica] - com[metrica]) / sem[metrica])
        print("%-24s %15d %15d %10s" % (metrica, sem[metrica], com[metrica], reducao))
        linhas.append((metrica, sem[metrica], com[metrica], reducao))
    for versao, etapas in ETAPAS.items():
        print("\nEtapas de configuração, %s:" % versao)
        for i, etapa in enumerate(etapas, 1):
            print("  %d. %s" % (i, etapa))
    print("\nResultado: %s" % salvar_csv(
        "complexidade.csv", ["metrica", "sem_biblioteca", "com_biblioteca", "reducao"], linhas))


if __name__ == "__main__":
    main()
