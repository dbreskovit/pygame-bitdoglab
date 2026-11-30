"""Mergulho: versão SEM a biblioteca (jogo no PC, com pyserial).

O mesmo jogo de com_biblioteca.py, falando direto com a placa pela porta
serial. Antes, grave na placa o sem_biblioteca_firmware.py desta pasta como main.py
(pelo Thonny), junto com o ssd1306.py de BitDogLab-main/libs_software, e
feche o Thonny para liberar a porta.

Sem a biblioteca, este arquivo também tem a conexão serial (thread de
leitura, quadros, reconexão) e os sons, imagens e animações da placa.

    python PoC/teste_comparacao/sem_biblioteca_jogo.py
"""

import math
import random
import struct
import threading
import time

import pygame
import serial
import serial.tools.list_ports

# ------------------- protocolo (igual ao do firmware) -------------------- #

SOF = 0xAA
CMD_MATRIZ = 0x01      # 25 cores (r, g, b), linha a linha a partir do topo
CMD_NOTAS = 0x02       # (freq, ms) em 2 + 2 bytes; substitui o que está tocando
CMD_MAIS_NOTAS = 0x03  # o mesmo, mas entra no fim da fila
CMD_RGB = 0x04
CMD_SOM = 0x05         # 1 liga, 0 desliga
CMD_TEXTO = 0x06       # linhas separadas por "\n"; a placa centraliza
CMD_PAINEL = 0x07      # oxigênio (0-100) e linhas de texto
CMD_ENTRADAS = 0x80    # placa -> PC: botões e joystick X
BOTOES = {"A": 0x01, "B": 0x02, "C": 0x04}
RPI_VID = 0x2E8A       # fabricante USB da Raspberry Pi
BAUDRATE = 115200
ZONA_MORTA = 0.12      # joystick solto não fica exatamente no centro

# ----------------------------- configurações ----------------------------- #

LARGURA, ALTURA = 640, 480
FPS = 60
SUPERFICIE = 60          # px: acima desta linha o mergulhador respira
RAIO_LUZ = 70            # px iluminados em volta do mergulhador
CELULA = 60              # px de mar por célula do sonar (a matriz cobre 300 px)
LADO = 20                # lado dos quadrados (mergulhador, tesouro, mina)
RAIO_PEGAR = 20          # distância entre centros que conta como toque
VEL_LADO = 200.0         # px/s com o joystick no máximo
VEL_AFUNDA = 35.0
VEL_SOBE = 140.0         # px/s com A segurado por RAMPA_MS ou mais
RAMPA_MS = 500.0
O2_GASTO = 3.0           # % por segundo debaixo d'água
O2_GASTO_SUBINDO = 3.0   # % por segundo a mais segurando A
O2_RECARGA = 25.0        # % por segundo na superfície
O2_MINA = 30.0
N_TESOUROS = 3
NIVEIS = 3
ALCANCE_BIP = 400.0      # px: mais longe que isso o detector fica quieto

FUNDO = (10, 30, 70)
AGUA_RASA = (60, 120, 200)
AMARELO = (240, 190, 40)
VERMELHO = (200, 40, 40)
LARANJA = (255, 140, 30)
BRANCO = (240, 240, 240)
PRETO = (0, 0, 0)
# cores da placa
VERDE_LED = (0, 255, 0)
AMARELO_LED = (255, 255, 0)
VERMELHO_LED = (255, 0, 0)
AZUL_LED = (0, 0, 255)
CIANO_LED = (0, 255, 255)

# ------------------ sons, imagens e animações, à mão --------------------- #

# (frequência em Hz, ms); frequência 0 = pausa
SONS = {
    "start": [(262, 90), (330, 90), (392, 90), (523, 180)],
    "coin": [(988, 100), (1319, 400)],
    "explosion": [(f, 5) for f in range(2000, 50, -50)] + [(50, 100), (0, 100)] * 5,
    "level_up": [(523, 70), (659, 70), (784, 70), (1047, 140)],
    "game_over": [(523, 150), (392, 150), (330, 150), (262, 400)],
    "power_up": [(392, 125), (523, 125), (659, 125), (784, 250), (659, 125), (784, 375)],
}
BIP = [(1047, 25)]
# três bipes junto com os dígitos 3, 2, 1 da contagem
BIPES_CONTAGEM = [(523, 100), (0, 900), (523, 100), (0, 900), (523, 100)]
# música do menu: prelúdio em dó de Bach, cada acorde arpejado duas vezes
ACORDES = [(262, 330, 392, 523, 659), (262, 294, 392, 587, 698),
           (247, 294, 392, 587, 698), (262, 330, 392, 523, 659)]
MUSICA_MENU = [(f, 125) for acorde in ACORDES for _ in range(2) for f in acorde + acorde[2:]]

# imagens 5x5: 1 = aceso
HAPPY = "00000:01010:00000:10001:01110"
SAD = "00000:01010:00000:01110:10001"
ASLEEP = "00000:11011:00000:01110:00000"
DIGITOS = {
    3: "01110:00010:01110:00010:01110",
    2: "01110:00010:01110:01000:01110",
    1: "00100:01100:00100:00100:01110",
}


def imagem(mascara, cor):
    """Máscara "01010:..." (5 linhas de 5) -> 25 cores para a matriz."""
    return [cor if c == "1" else PRETO for c in mascara.replace(":", "")]


# animações: listas de (quadro, ms)
def chuva():
    """Gotas azuis caindo, cada coluna começando num ponto diferente."""
    quadros = []
    for passo in range(8):
        quadro = [PRETO] * 25
        for x, atraso in enumerate((0, 3, 6, 1, 4)):
            y = (passo + atraso) % 8
            if y < 5:
                quadro[y * 5 + x] = (0, 85, 255)
        quadros.append((quadro, 80))
    return quadros


def contagem(cor):
    return [(imagem(DIGITOS[n], cor), 1000) for n in (3, 2, 1)]


def explosao():
    """Anéis do centro para a borda, duas vezes."""
    aneis = []
    for raio, cor in ((0, (255, 255, 255)), (1, (255, 200, 0)), (2, (255, 0, 0))):
        aneis.append([cor if max(abs(i % 5 - 2), abs(i // 5 - 2)) == raio else PRETO
                      for i in range(25)])
    return [(quadro, 200) for quadro in aneis] * 2


def brilhos():
    """Quatro pontos brancos sorteados por quadro."""
    quadros = []
    for _ in range(16):
        acesos = random.sample(range(25), 4)
        quadros.append(([(200, 200, 200) if i in acesos else PRETO for i in range(25)], 80))
    return quadros


def quadro_da_vez(animacao, t):
    """Quadro da animação no instante `t`, ou None se ela acabou."""
    decorrido = (t - animacao["inicio"]) * 1000
    if animacao["loop"]:
        decorrido %= sum(ms for _, ms in animacao["quadros"])
    for quadro, ms in animacao["quadros"]:
        if decorrido < ms:
            return quadro
        decorrido -= ms
    return None


# ------------------------- conexão com a placa --------------------------- #

def checksum(cmd, dados):
    chk = cmd ^ len(dados)
    for b in dados:
        chk ^= b
    return chk


class Placa:
    """Porta serial com a placa: thread de leitura, cache das entradas e reconexão."""

    def __init__(self):
        self.ser = None
        self.conectado = False
        self.rodando = True
        self.lock = threading.Lock()
        self.botoes = 0
        self.apertos = set()        # botões apertados desde a última consulta
        self.apertado_em = {}       # botão -> instante em que foi apertado
        self.joy_x = 32768
        self._conectar()
        threading.Thread(target=self._ler, daemon=True).start()

    def _conectar(self):
        """Procura a placa pelo fabricante USB e abre a porta."""
        for porta in serial.tools.list_ports.comports():
            if porta.vid == RPI_VID:
                try:
                    self.ser = serial.Serial(porta.device, BAUDRATE, timeout=0.05, write_timeout=0.5)
                    self.conectado = True
                    return
                except (serial.SerialException, OSError):
                    pass

    def _cair(self):
        self.conectado = False
        try:
            self.ser.close()
        except Exception:
            pass

    def _ler(self):
        """Thread: lê a serial sem parar, para o jogo nunca esperar pela placa."""
        recebido = bytearray()
        while self.rodando:
            if not self.conectado:
                time.sleep(1.0)          # cabo fora: tenta de novo a cada segundo
                self._conectar()
                recebido.clear()
                continue
            try:
                recebido += self.ser.read(self.ser.in_waiting or 1)
            except (serial.SerialException, OSError):
                self._cair()
                continue
            self._receber(recebido)

    def _receber(self, recebido):
        """Tira de `recebido` os quadros completos e atualiza o cache."""
        while True:
            inicio = recebido.find(bytes([SOF]))
            if inicio < 0:
                recebido.clear()
                return
            del recebido[:inicio]
            if len(recebido) < 3 or len(recebido) < 4 + recebido[2]:
                return                   # quadro pela metade: espera o resto
            cmd, tamanho = recebido[1], recebido[2]
            dados = bytes(recebido[3:3 + tamanho])
            if recebido[3 + tamanho] != checksum(cmd, dados):
                del recebido[:1]         # não era início de quadro: procura o próximo
                continue
            del recebido[:4 + tamanho]
            if cmd == CMD_ENTRADAS and tamanho == 3:
                self._atualizar(*struct.unpack(">BH", dados))

    def _atualizar(self, botoes, joy_x):
        agora = time.monotonic()
        with self.lock:
            for nome, bit in BOTOES.items():
                if botoes & bit and not self.botoes & bit:     # acabou de apertar
                    self.apertos.add(nome)
                    self.apertado_em[nome] = agora
            self.botoes, self.joy_x = botoes, joy_x

    def apertou(self, nome):
        """True uma vez por aperto, mesmo que o botão já tenha sido solto."""
        with self.lock:
            apertou = nome in self.apertos
            self.apertos.discard(nome)
        return apertou

    def segurando_ms(self, nome):
        """Há quantos ms o botão está apertado (0 se solto)."""
        with self.lock:
            if not self.botoes & BOTOES[nome]:
                return 0.0
            return (time.monotonic() - self.apertado_em[nome]) * 1000

    def joystick_x(self):
        """Eixo X de -1 (esquerda) a 1 (direita), com zona morta."""
        with self.lock:
            x = (32768 - self.joy_x) / 32768
        x = max(-1.0, min(1.0, x))
        return 0.0 if abs(x) < ZONA_MORTA else x

    def enviar(self, cmd, dados=b""):
        """Monta o quadro e escreve na serial; desconectado, descarta."""
        if not self.conectado:
            return
        try:
            self.ser.write(bytes([SOF, cmd, len(dados)]) + dados + bytes([checksum(cmd, dados)]))
        except (serial.SerialException, OSError):
            self._cair()

    def tocar(self, notas):
        """Toca [(freq, ms), ...] no buzzer, cortando o que estiver tocando."""
        dados = b"".join(struct.pack(">HH", f, ms) for f, ms in notas)
        self.enviar(CMD_NOTAS, dados[:252])
        for i in range(252, len(dados), 252):     # um quadro leva até 63 notas
            self.enviar(CMD_MAIS_NOTAS, dados[i:i + 252])

    def matriz(self, quadro):
        self.enviar(CMD_MATRIZ, bytes(c for cor in quadro for c in cor))

    def rgb(self, cor):
        self.enviar(CMD_RGB, bytes(cor))

    def texto(self, *linhas):
        self.enviar(CMD_TEXTO, "\n".join(linhas).encode())

    def fechar(self):
        """Apaga a placa, silencia o buzzer e libera a porta."""
        self.matriz([PRETO] * 25)
        self.rgb(PRETO)
        self.tocar([])
        self.texto()
        self.rodando = False
        self._cair()


# ----------------------- o que a placa mostra (puro) --------------------- #

def quadro_sonar(mergulhador, tesouros, minas):
    """Matriz 5x5 centrada no mergulhador; mina tem prioridade sobre tesouro."""
    quadro = [(0, 0, 0)] * 25
    quadro[12] = (0, 40, 60)                       # o mergulhador, no centro
    for objetos, cor in ((tesouros, (255, 180, 0)), (minas, (255, 0, 0))):
        for ox, oy in objetos:
            cx = 2 + int(round((ox - mergulhador[0]) / CELULA))
            cy = 2 + int(round((oy - mergulhador[1]) / CELULA))
            if 0 <= cx < 5 and 0 <= cy < 5:
                quadro[cy * 5 + cx] = cor
    return quadro


def intervalo_bip(dist):
    """Segundos entre dois bipes do detector; None se o tesouro está longe."""
    if dist > ALCANCE_BIP:
        return None
    return 0.08 + 0.9 * dist / ALCANCE_BIP


def cor_oxigenio(oxigenio, t):
    if oxigenio > 50:
        return VERDE_LED
    if oxigenio > 25:
        return AMARELO_LED
    return VERMELHO_LED if int(t * 4) % 2 else PRETO     # pisca 2 vezes por segundo


def dados_painel(jogo):
    """Oxigênio (0-100) e as linhas do painel; a placa desenha a barra e o texto."""
    achados = N_TESOUROS - len(jogo.tesouros)
    linhas = "TESOUROS %d/%d\nNIVEL %d/%d PTS %d" % (achados, N_TESOUROS, jogo.nivel, NIVEIS, jogo.pontos)
    return bytes([int(max(jogo.oxigenio, 0.0))]) + linhas.encode()


def resultado(jogo):
    """(título, som, imagem, cor) da tela de fim: venceu os níveis ou ficou sem ar."""
    if jogo.oxigenio > 0:
        return "VOCE VENCEU!", "power_up", HAPPY, VERDE_LED
    return "SEM AR!", "game_over", SAD, VERMELHO_LED


# ------------------------------ estado do jogo --------------------------- #

def sortear_pontos(n, longe_de):
    """`n` pontos no fundo do mar, a pelo menos 50 px uns dos outros."""
    pontos = []
    while len(pontos) < n:
        p = (random.uniform(30, LARGURA - 30), random.uniform(SUPERFICIE + 80, ALTURA - 30))
        if all(math.dist(p, q) >= 50 for q in pontos + longe_de):
            pontos.append(p)
    return pontos


class Jogo:
    def __init__(self, nivel=1, pontos=0):
        self.nivel = nivel
        self.pontos = pontos
        self.mergulhador = [LARGURA / 2.0, SUPERFICIE / 2.0]
        self.oxigenio = 100.0
        self.tesouros = sortear_pontos(N_TESOUROS, [])
        self.minas = sortear_pontos(2 + 2 * nivel, self.tesouros)


# -------------------------------- desenho -------------------------------- #

def quadrado(tela, cor, x, y):
    pygame.draw.rect(tela, cor, (x - LADO / 2, y - LADO / 2, LADO, LADO))


def desenhar_cena(tela, escuro, jogo):
    tela.fill(FUNDO)
    pygame.draw.rect(tela, AGUA_RASA, (0, 0, LARGURA, SUPERFICIE))
    for x, y in jogo.tesouros:
        quadrado(tela, AMARELO, x, y)
    for x, y in jogo.minas:
        quadrado(tela, VERMELHO, x, y)
    mx, my = jogo.mergulhador
    quadrado(tela, LARANJA, mx, my)
    # escuridão: preto opaco, com a superfície e o círculo da lanterna recortados
    escuro.fill((0, 0, 0, 255))
    pygame.draw.rect(escuro, (0, 0, 0, 0), (0, 0, LARGURA, SUPERFICIE))
    pygame.draw.circle(escuro, (0, 0, 0, 0), (int(mx), int(my)), RAIO_LUZ)
    tela.blit(escuro, (0, 0))


def texto_central(tela, fonte, msg, y, cor=BRANCO):
    surf = fonte.render(msg, True, cor)
    tela.blit(surf, (LARGURA // 2 - surf.get_width() // 2, y))


# --------------------------------- jogo ---------------------------------- #

def main():
    board = Placa()              # procura a placa pelo fabricante USB

    pygame.init()
    tela = pygame.display.set_mode((LARGURA, ALTURA))
    pygame.display.set_caption("Mergulho - sem a biblioteca")
    clock = pygame.time.Clock()
    fonte = pygame.font.SysFont(None, 30)
    fonte_grande = pygame.font.SysFont(None, 72)
    escuro = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)

    jogo = Jogo()
    estado = "menu"
    t = 0.0                      # relógio do jogo, em segundos
    som_ligado = True
    animacao = None              # animação da matriz em andamento
    ultimo_sonar = ultima_cor = ultimo_painel = None   # só reenvia à placa o que mudou
    silencio_ate = proximo_bip = musica_ate = painel_livre_em = 0.0
    estava_conectado = True

    def som(nome):
        nonlocal silencio_ate
        board.tocar(SONS[nome])
        silencio_ate = t + sum(ms for _, ms in SONS[nome]) / 1000.0   # o detector espera

    def animar(quadros, loop=False):
        nonlocal animacao, ultimo_sonar
        animacao = {"quadros": quadros, "inicio": t, "loop": loop, "enviado": None}
        ultimo_sonar = None      # ao terminar, a animação apaga a matriz

    def entrar(novo):
        """Troca de estado; a placa muda junto."""
        nonlocal estado, animacao, ultimo_sonar, ultima_cor, ultimo_painel, musica_ate
        estado = novo
        ultimo_sonar = ultima_cor = ultimo_painel = None
        board.apertou("A")       # descarta o A de nadar, para não pular a próxima tela
        if novo == "menu":
            animar(chuva(), loop=True)
            board.rgb(AZUL_LED)
            board.texto("MERGULHO", "", "A: jogar", "B: sair")
            musica_ate = 0.0
        elif novo == "preparar":
            animar(contagem(CIANO_LED))
            board.tocar(BIPES_CONTAGEM)
            board.texto("PREPARE-SE", "", "Sonar, ar e", "detector ficam", "aqui na placa")
        elif novo == "jogando":
            som("start")
        elif novo == "pausa":
            animacao = None
            board.matriz(imagem(ASLEEP, AZUL_LED))
            board.texto("PAUSA", "", "B: continuar")
        elif novo == "fim":
            titulo, efeito, figura, cor = resultado(jogo)
            som(efeito)
            animacao = None
            board.matriz(imagem(figura, cor))
            board.rgb(cor)
            board.texto(titulo, "", "Pontos: %d" % jogo.pontos,
                        "Nivel: %d/%d" % (jogo.nivel, NIVEIS), "", "A: de novo")

    entrar("menu")

    rodando = True
    while rodando:
        dt = clock.tick(FPS) / 1000.0
        t += dt

        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                rodando = False
            elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_ESCAPE:
                rodando = False

        # cabo de volta: a placa reiniciou apagada, então refaz nela o estado atual
        conectado = board.conectado
        if conectado and not estava_conectado:
            board.enviar(CMD_SOM, bytes([som_ligado]))
            entrar(estado)
        estava_conectado = conectado

        if board.apertou("C"):
            som_ligado = not som_ligado
            board.enviar(CMD_SOM, bytes([som_ligado]))

        # animação da matriz: manda o quadro da vez, sem parar o jogo
        if animacao:
            quadro = quadro_da_vez(animacao, t)
            if quadro is None:             # acabou: apaga a matriz
                board.matriz([PRETO] * 25)
                animacao = None
            elif quadro is not animacao["enviado"]:
                board.matriz(quadro)
                animacao["enviado"] = quadro

        # ------------------------------ MENU ------------------------------ #
        if estado == "menu":
            if t >= musica_ate:  # a melodia acabou: toca de novo depois de 1 s
                board.tocar(MUSICA_MENU)
                musica_ate = t + sum(ms for _, ms in MUSICA_MENU) / 1000.0 + 1.0
            if board.apertou("A"):
                jogo = Jogo()
                entrar("preparar")
            elif board.apertou("B"):
                rodando = False

        # ------------------------- CONTAGEM 3, 2, 1 ------------------------ #
        elif estado == "preparar":
            if not animacao:
                entrar("jogando")

        # ----------------------------- JOGANDO ---------------------------- #
        elif estado == "jogando":
            if board.apertou("B"):
                entrar("pausa")
                continue

            m = jogo.mergulhador
            jx = board.joystick_x()             # só o X: o Y da placa Pico fica travado
            segurando = board.segurando_ms("A")
            subida = VEL_SOBE * min(1.0, segurando / RAMPA_MS)
            m[0] = max(LADO / 2, min(LARGURA - LADO / 2, m[0] + jx * VEL_LADO * dt))
            m[1] = max(LADO / 2, min(ALTURA - LADO / 2, m[1] + (VEL_AFUNDA - subida) * dt))

            if m[1] < SUPERFICIE:
                jogo.oxigenio = min(100.0, jogo.oxigenio + O2_RECARGA * dt)
            else:
                jogo.oxigenio -= (O2_GASTO + (O2_GASTO_SUBINDO if segurando else 0.0)) * dt

            for tesouro in [p for p in jogo.tesouros if math.dist(m, p) < RAIO_PEGAR]:
                jogo.tesouros.remove(tesouro)
                jogo.pontos += 1
                som("coin")
            for mina in [p for p in jogo.minas if math.dist(m, p) < RAIO_PEGAR]:
                jogo.minas.remove(mina)
                jogo.oxigenio -= O2_MINA
                som("explosion")
                animar(explosao())

            if jogo.oxigenio <= 0 or (not jogo.tesouros and jogo.nivel == NIVEIS):
                entrar("fim")
            elif not jogo.tesouros:
                jogo = Jogo(jogo.nivel + 1, jogo.pontos)
                som("level_up")
                animar(brilhos())
            else:
                # matriz = sonar, quando nenhuma animação está usando a matriz
                if not animacao:
                    sonar = quadro_sonar(m, jogo.tesouros, jogo.minas)
                    if sonar != ultimo_sonar:
                        board.matriz(sonar)
                        ultimo_sonar = sonar

                # LED RGB = oxigênio
                cor = cor_oxigenio(jogo.oxigenio, t)
                if cor != ultima_cor:
                    board.rgb(cor)
                    ultima_cor = cor

                # buzzer = detector de tesouro
                intervalo = intervalo_bip(min(math.dist(m, p) for p in jogo.tesouros))
                if intervalo is not None and t >= max(proximo_bip, silencio_ate):
                    board.tocar(BIP)
                    proximo_bip = t + intervalo

                # OLED = painel, até 8 vezes por segundo e só quando muda
                painel = dados_painel(jogo)
                if painel != ultimo_painel and t >= painel_livre_em:
                    board.enviar(CMD_PAINEL, painel)
                    ultimo_painel, painel_livre_em = painel, t + 1 / 8

        # ------------------------------ PAUSA ------------------------------ #
        elif estado == "pausa":
            if board.apertou("B"):
                entrar("jogando")

        # ------------------------------- FIM ------------------------------- #
        elif estado == "fim":
            if board.apertou("A"):
                jogo = Jogo()
                entrar("preparar")
            elif board.apertou("B"):
                entrar("menu")

        # ----------------------------- DESENHO ----------------------------- #
        if estado == "menu":
            tela.fill(FUNDO)
            texto_central(tela, fonte_grande, "MERGULHO", ALTURA // 3, AMARELO)
            texto_central(tela, fonte, "Aperte A na placa para jogar", ALTURA // 2 + 20)
            texto_central(tela, fonte, "Sonar, oxigenio e detector ficam na placa", ALTURA // 2 + 55)
        else:
            desenhar_cena(tela, escuro, jogo)
            if estado == "preparar":
                texto_central(tela, fonte_grande, "OLHE A PLACA", ALTURA // 2 - 30, AMARELO)
            elif estado == "pausa":
                texto_central(tela, fonte_grande, "PAUSA", ALTURA // 2 - 30)
            elif estado == "fim":
                titulo, _, _, cor = resultado(jogo)
                texto_central(tela, fonte_grande, titulo, ALTURA // 3, cor)
                texto_central(tela, fonte, "Pontos: %d" % jogo.pontos, ALTURA // 2 + 20)
                texto_central(tela, fonte, "A joga de novo  |  B volta ao menu", ALTURA // 2 + 55)

        if not board.conectado:
            tela.blit(fonte.render("placa desconectada - reconectando...", True, VERMELHO),
                      (12, ALTURA - 32))

        pygame.display.flip()

    board.fechar()   # apaga matriz, LED e OLED, silencia o buzzer e libera a porta
    pygame.quit()


if __name__ == "__main__":
    main()
