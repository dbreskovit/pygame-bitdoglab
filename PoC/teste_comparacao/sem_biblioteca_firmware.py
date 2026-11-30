"""Mergulho: programa da placa da versão SEM a biblioteca (MicroPython).

Salve na BitDogLab com o nome main.py (pelo Thonny), junto com o ssd1306.py de
BitDogLab-main/libs_software. A placa só faz entrada e saída; o jogo roda no
PC (sem_biblioteca_jogo.py), e os dois conversam pela USB serial:

  PC -> placa   quadro da matriz, notas do buzzer, LED RGB, som ligado ou
                não, textos e painel do OLED
  placa -> PC   botões A, B e C e o eixo X do joystick, a cada 16 ms

Cada quadro: SOF (0xAA), comando, tamanho, dados e o XOR de comando,
tamanho e dados. Segure A ao ligar a placa para o programa não rodar e o
Thonny conseguir regravar (com ele rodando, o Ctrl-C fica desligado).
"""

import select
import struct
import sys
import time

import micropython
import neopixel
from machine import ADC, I2C, PWM, Pin
from ssd1306 import SSD1306_I2C

# --- hardware da BitDogLab V7 ---
btn_a = Pin(5, Pin.IN, Pin.PULL_UP)        # 0 = apertado
btn_b = Pin(6, Pin.IN, Pin.PULL_UP)
btn_c = Pin(10, Pin.IN, Pin.PULL_UP)
joy_x = ADC(Pin(27))
np = neopixel.NeoPixel(Pin(7), 25)
buzzer = PWM(Pin(21))
buzzer.duty_u16(0)
led_rgb = (PWM(Pin(13)), PWM(Pin(11)), PWM(Pin(12)))
for pwm in led_rgb:
    pwm.freq(1000)
    pwm.duty_u16(0)
oled = SSD1306_I2C(128, 64, I2C(1, scl=Pin(3), sda=Pin(2), freq=400000))

BRILHO = 38       # matriz a 15% (de 255): os 25 LEDs no máximo puxam corrente demais
VOLUME = 128      # duty do buzzer (de 65535): mais que isso incomoda

# Matriz em serpentina: LED_MATRIX[linha][coluna] = índice do LED (linha 0 = topo)
LED_MATRIX = (
    (24, 23, 22, 21, 20),
    (15, 16, 17, 18, 19),
    (14, 13, 12, 11, 10),
    (5, 6, 7, 8, 9),
    (4, 3, 2, 1, 0),
)

# --- protocolo (igual ao do jogo) ---
SOF = 0xAA
CMD_MATRIZ = 0x01      # 25 cores (r, g, b), linha a linha a partir do topo
CMD_NOTAS = 0x02       # (freq, ms) em 2 + 2 bytes; substitui o que está tocando
CMD_MAIS_NOTAS = 0x03  # o mesmo, mas entra no fim da fila
CMD_RGB = 0x04
CMD_SOM = 0x05         # 1 liga, 0 desliga
CMD_TEXTO = 0x06       # linhas separadas por "\n", centralizadas
CMD_PAINEL = 0x07      # oxigênio (0-100) e linhas de texto
CMD_ENTRADAS = 0x80    # placa -> PC: botões e joystick X

notas = []            # (freq, ms) que faltam tocar; freq 0 = pausa
nota_acaba = 0        # ticks_ms em que a nota atual termina
som_ligado = True


def checksum(cmd, dados):
    chk = cmd ^ len(dados)
    for b in dados:
        chk ^= b
    return chk


def enviar(cmd, dados):
    sys.stdout.buffer.write(bytes([SOF, cmd, len(dados)]) + dados + bytes([checksum(cmd, dados)]))


def enviar_entradas():
    botoes = 0
    if not btn_a.value():
        botoes |= 0x01
    if not btn_b.value():
        botoes |= 0x02
    if not btn_c.value():
        botoes |= 0x04
    enviar(CMD_ENTRADAS, struct.pack(">BH", botoes, joy_x.read_u16()))


def ler_quadro(entrada):
    """Lê um quadro da serial; devolve (cmd, dados), ou None se veio lixo."""
    if entrada.read(1)[0] != SOF:
        return None
    cmd, tamanho = entrada.read(2)
    dados = entrada.read(tamanho)
    if entrada.read(1)[0] != checksum(cmd, dados):
        return None
    return cmd, dados


def tocar_buzzer():
    """Passa para a próxima nota quando a atual acaba, sem parar o laço."""
    global nota_acaba
    agora = time.ticks_ms()
    if time.ticks_diff(agora, nota_acaba) < 0:
        return
    if not notas:
        buzzer.duty_u16(0)
        return
    freq, ms = notas.pop(0)
    if freq >= 20 and som_ligado:
        buzzer.freq(freq)
        buzzer.duty_u16(VOLUME)
    else:
        buzzer.duty_u16(0)
    nota_acaba = time.ticks_add(agora, ms)


def executar(cmd, dados):
    global nota_acaba, som_ligado
    if cmd == CMD_MATRIZ and len(dados) == 75:
        for i in range(25):
            r, g, b = dados[3 * i:3 * i + 3]
            np[LED_MATRIX[i // 5][i % 5]] = (r * BRILHO // 255, g * BRILHO // 255, b * BRILHO // 255)
        np.write()
    elif cmd in (CMD_NOTAS, CMD_MAIS_NOTAS):
        novas = [struct.unpack(">HH", dados[i:i + 4]) for i in range(0, len(dados) - 3, 4)]
        if cmd == CMD_NOTAS:               # substitui: esvazia a fila e corta a nota atual
            del notas[:]
            nota_acaba = time.ticks_ms()
        notas.extend(novas)
    elif cmd == CMD_RGB and len(dados) == 3:
        for pwm, valor in zip(led_rgb, dados):
            pwm.duty_u16(valor * 257)
    elif cmd == CMD_SOM and len(dados) == 1:
        som_ligado = bool(dados[0])
        if not som_ligado:
            buzzer.duty_u16(0)
    elif cmd == CMD_TEXTO:
        oled.fill(0)
        for i, linha in enumerate(dados.decode().split("\n")):
            oled.text(linha, (128 - 8 * len(linha)) // 2, 2 + 10 * i)
        oled.show()
    elif cmd == CMD_PAINEL and dados:
        oled.fill(0)
        oled.text("OXIGENIO", 2, 2)
        oled.rect(2, 14, 124, 12, 1)
        oled.fill_rect(4, 16, 120 * dados[0] // 100, 8, 1)
        for i, linha in enumerate(dados[1:].decode().split("\n")):
            oled.text(linha, 2, 34 + 14 * i)
        oled.show()


def main():
    if not btn_a.value():          # A apertado ao ligar: sai para o Thonny regravar
        return
    micropython.kbd_intr(-1)       # o byte 0x03 (Ctrl-C) pode aparecer nos dados
    poller = select.poll()
    poller.register(sys.stdin, select.POLLIN)
    entrada = sys.stdin.buffer
    ultimo_envio = time.ticks_ms()
    while True:
        if poller.poll(0):
            quadro = ler_quadro(entrada)
            if quadro:
                executar(*quadro)
        tocar_buzzer()
        agora = time.ticks_ms()
        if time.ticks_diff(agora, ultimo_envio) >= 16:   # ~60 vezes por segundo
            ultimo_envio = agora
            enviar_entradas()
        time.sleep_ms(1)


if __name__ == "__main__":
    main()
