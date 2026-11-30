"""Mergulho: o jogo da prova de conceito BitDogLab + Pygame.

É o com_biblioteca.py com um extra: no menu, peixes nadam no OLED
(peixes.gif, tocado com play_video). O par com_biblioteca.py e
sem_biblioteca_*.py fica sem os peixes, só para a comparação de complexidade.

O mar está escuro. A tela do PC mostra só a luz da lanterna em volta do
mergulhador; o resto da informação está na placa, e sem ela não dá para jogar:

  matriz 5x5   sonar centrado no mergulhador: tesouro amarelo, mina vermelha
  buzzer       bipa mais rápido quanto mais perto do tesouro
  OLED         painel com oxigênio, tesouros, nível e pontos
  LED RGB      oxigênio: verde, amarelo, vermelho piscando

Controles (só o eixo X do joystick, para rodar também na placa Pico):
  joystick X   nada para os lados; sem nada apertado, o mergulhador afunda
  segurar A    sobe, mais rápido quanto mais tempo segura (gasta oxigênio)
  B            pausa (no menu e no fim: sai / volta ao menu)
  C            liga e desliga o som

Na superfície o oxigênio recarrega; mina tira oxigênio. São 3 níveis: pegue
os tesouros de cada um para passar. Oxigênio zerado é o fim.

    python PoC/mergulho.py
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import pygame

from bitdoglab import MELODIES, SFX, BitDogLab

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
VOLUME = 0.02
MUSICA_MENU = "prelude"
PEIXES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "peixes.gif")  # OLED do menu

FUNDO = (10, 30, 70)
AGUA_RASA = (60, 120, 200)
AMARELO = (240, 190, 40)
VERMELHO = (200, 40, 40)
LARANJA = (255, 140, 30)
BRANCO = (240, 240, 240)

# três bipes junto com os dígitos 3, 2, 1 da animação "countdown"
BIPES_CONTAGEM = [("C5", 100), (None, 900), ("C5", 100), (None, 900), ("C5", 100)]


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
        return "green"
    if oxigenio > 25:
        return "yellow"
    return "red" if int(t * 4) % 2 else "off"     # pisca 2 vezes por segundo


def desenhar_painel(painel, fonte, jogo):
    """Painel do OLED, desenhado num Surface à parte: a tela do PC não o mostra."""
    painel.fill((0, 0, 0))
    painel.blit(fonte.render("OXIGENIO", False, BRANCO), (2, 2))
    pygame.draw.rect(painel, BRANCO, (2, 14, 124, 12), 1)
    pygame.draw.rect(painel, BRANCO, (4, 16, int(120 * max(jogo.oxigenio, 0.0) / 100), 8))
    achados = N_TESOUROS - len(jogo.tesouros)
    painel.blit(fonte.render("TESOUROS %d/%d" % (achados, N_TESOUROS), False, BRANCO), (2, 34))
    painel.blit(fonte.render("NIVEL %d/%d  PTS %d" % (jogo.nivel, NIVEIS, jogo.pontos), False, BRANCO), (2, 48))


def resultado(jogo):
    """(título, efeito, imagem, cor) da tela de fim: venceu os níveis ou ficou sem ar."""
    if jogo.oxigenio > 0:
        return "VOCE VENCEU!", "power_up", "HAPPY", "green"
    return "SEM AR!", "game_over", "SAD", "red"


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
    board = BitDogLab()          # auto-detecta a porta (BitDogLab("COM3") se preciso)
    board.set_brightness(0.15)
    board.set_volume(VOLUME)

    pygame.init()
    tela = pygame.display.set_mode((LARGURA, ALTURA))
    pygame.display.set_caption("Mergulho - BitDogLab + Pygame")
    clock = pygame.time.Clock()
    fonte = pygame.font.SysFont(None, 30)
    fonte_grande = pygame.font.SysFont(None, 72)
    fonte_painel = pygame.font.SysFont(None, 16)
    painel = pygame.Surface((128, 64))          # vai só para o OLED
    escuro = pygame.Surface((LARGURA, ALTURA), pygame.SRCALPHA)

    jogo = Jogo()
    estado = "menu"
    t = 0.0                      # relógio do jogo, em segundos
    volume = VOLUME
    animacao = None              # animação da matriz em andamento
    ultimo_sonar = ultima_cor = None   # só reenvia à placa o que mudou
    silencio_ate = proximo_bip = musica_ate = 0.0
    estava_conectado = True

    def som(nome):
        nonlocal silencio_ate
        board.play_sfx(nome)
        silencio_ate = t + sum(ms for _, ms in SFX[nome]) / 1000.0   # o detector espera

    def animar(nome, cor="red", loop=False):
        nonlocal animacao, ultimo_sonar
        animacao = board.play_animation(nome, cor, loop=loop)
        ultimo_sonar = None      # ao terminar, a animação apaga a matriz

    def entrar(novo):
        """Troca de estado; a placa muda junto."""
        nonlocal estado, ultimo_sonar, ultima_cor, musica_ate
        estado = novo
        ultimo_sonar = ultima_cor = None
        board.was_pressed("A")   # descarta o A de nadar, para não pular a próxima tela
        board.stop_video()       # os peixes só nadam no menu
        if novo == "menu":
            animar("rain", loop=True)
            board.set_rgb("blue")
            board.play_video(PEIXES, loop=True)
            musica_ate = 0.0
        elif novo == "preparar":
            animar("countdown", "cyan")
            board.play_notes(BIPES_CONTAGEM)
            board.oled_message("PREPARE-SE", "", "Sonar, ar e", "detector ficam", "aqui na placa")
        elif novo == "jogando":
            som("start")
        elif novo == "pausa":
            board.stop_animation()
            board.show_image("ASLEEP", "blue")
            board.oled_message("PAUSA", "", "B: continuar")
        elif novo == "fim":
            titulo, efeito, imagem, cor = resultado(jogo)
            som(efeito)
            board.stop_animation()
            board.show_image(imagem, cor)
            board.set_rgb(cor)
            board.oled_message(titulo, "", "Pontos: %d" % jogo.pontos,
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
        conectado = board.is_connected
        if conectado and not estava_conectado:
            board.set_volume(volume)
            entrar(estado)
        estava_conectado = conectado

        if board.was_pressed("C"):
            volume = 0.0 if volume else VOLUME
            board.set_volume(volume)

        # ------------------------------ MENU ------------------------------ #
        if estado == "menu":
            if t >= musica_ate:  # a melodia acabou: toca de novo depois de 1 s
                board.play_sfx(MUSICA_MENU)
                musica_ate = t + sum(ms for _, ms in MELODIES[MUSICA_MENU]) / 1000.0 + 1.0
            if board.was_pressed("A"):
                jogo = Jogo()
                entrar("preparar")
            elif board.was_pressed("B"):
                rodando = False

        # ------------------------- CONTAGEM 3, 2, 1 ------------------------ #
        elif estado == "preparar":
            if not animacao.is_playing:
                entrar("jogando")

        # ----------------------------- JOGANDO ---------------------------- #
        elif estado == "jogando":
            if board.was_pressed("B"):
                entrar("pausa")
                continue

            m = jogo.mergulhador
            jx, _ = board.get_joystick()        # só o X: o Y da placa Pico fica travado
            segurando = board.held_ms("A")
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
                animar("explosion")

            if jogo.oxigenio <= 0 or (not jogo.tesouros and jogo.nivel == NIVEIS):
                entrar("fim")
            elif not jogo.tesouros:
                jogo = Jogo(jogo.nivel + 1, jogo.pontos)
                som("level_up")
                animar("sparkle")
            else:
                # matriz = sonar, quando nenhuma animação está usando a matriz
                if not animacao or not animacao.is_playing:
                    sonar = quadro_sonar(m, jogo.tesouros, jogo.minas)
                    if sonar != ultimo_sonar:
                        board.draw_matrix(sonar)
                        ultimo_sonar = sonar

                # LED RGB = oxigênio
                cor = cor_oxigenio(jogo.oxigenio, t)
                if cor != ultima_cor:
                    board.set_rgb(cor)
                    ultima_cor = cor

                # buzzer = detector de tesouro
                intervalo = intervalo_bip(min(math.dist(m, p) for p in jogo.tesouros))
                if intervalo is not None and t >= max(proximo_bip, silencio_ate):
                    board.play_tone("C6", 25)
                    proximo_bip = t + intervalo

                # OLED = painel (a biblioteca limita a taxa e manda só o que mudou)
                desenhar_painel(painel, fonte_painel, jogo)
                board.mirror_surface(painel, max_fps=8)

        # ------------------------------ PAUSA ------------------------------ #
        elif estado == "pausa":
            if board.was_pressed("B"):
                entrar("jogando")

        # ------------------------------- FIM ------------------------------- #
        elif estado == "fim":
            if board.was_pressed("A"):
                jogo = Jogo()
                entrar("preparar")
            elif board.was_pressed("B"):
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

        if not board.is_connected:
            tela.blit(fonte.render("placa desconectada - reconectando...", True, VERMELHO),
                      (12, ALTURA - 32))

        pygame.display.flip()

    board.close()   # apaga matriz, LED e OLED, silencia o buzzer e libera a porta
    pygame.quit()


if __name__ == "__main__":
    main()
