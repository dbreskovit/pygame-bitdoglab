"""Firmware listener da BitDogLab V7 (MicroPython)

Grave este arquivo na placa como ``main.py`` ele executa sozinho a cada boot.

O programa opera como listener contínuo:

  * recebe pela USB serial (stdin) comandos binários para a matriz de
    LEDs 5x5, o LED RGB, o buzzer e o display OLED;
  * transmite (stdout) o estado dos botões, do joystick e do microfone
    a ~60 Hz;

MODO MANUTENÇÃO: segure o botão A ao ligar/resetar a placa para pular o
listener e cair no REPL (necessário para regravar via Thonny, já que o
listener desabilita o Ctrl-C).
"""

import select
import struct
import sys
import time
import framebuf
import micropython
import neopixel
from machine import ADC, I2C, PWM, Pin, unique_id

FW_VERSION = 1

# ---------------------------------------------------------------------- #
# Hardware (pinagem BitDogLab V7 )                                       #
# ---------------------------------------------------------------------- #

btn_a = Pin(5, Pin.IN, Pin.PULL_UP)
btn_b = Pin(6, Pin.IN, Pin.PULL_UP)
btn_c = Pin(10, Pin.IN, Pin.PULL_UP)
btn_joy = Pin(22, Pin.IN, Pin.PULL_UP)
adc_x = ADC(Pin(27))
adc_y = ADC(Pin(26))
adc_mic = ADC(Pin(28))
np = neopixel.NeoPixel(Pin(7), 25)
buzzer = PWM(Pin(21))
buzzer.duty_u16(0)
led_rgb = (PWM(Pin(13)), PWM(Pin(11)), PWM(Pin(12)))
for _pwm in led_rgb:
    _pwm.freq(1000)
    _pwm.duty_u16(0)

# --- Display OLED SSD1306 128x64 (I2C1: SDA=GPIO2, SCL=GPIO3) --- #
# Driver mínimo embutido (baseado no ssd1306.py padrão do MicroPython)

class _SSD1306:
    def __init__(self, i2c, addr=0x3C, width=128, height=64):
        self.i2c = i2c
        self.addr = addr
        self.width = width
        self.pages = height // 8
        self.buffer = bytearray(self.pages * width)
        self.fb = framebuf.FrameBuffer(self.buffer, width, height, framebuf.MONO_VLSB)
        for cmd in (
            0xAE,              # display off
            0x20, 0x00,        # modo de endereçamento horizontal
            0x40,              # start line 0
            0xA1,              # segment remap
            0xA8, height - 1,  # multiplex
            0xC8,              # COM scan invertido
            0xD3, 0x00,        # display offset
            0xDA, 0x12,        # pinos COM
            0xD5, 0x80,        # clock
            0xD9, 0xF1,        # pre-charge
            0xDB, 0x30,        # vcom
            0x81, 0xFF,        # contraste
            0xA4,              # saída segue a RAM
            0xA6,              # não invertido
            0x8D, 0x14,        # charge pump ligado
            0xAF,              # display on
        ):
            self._cmd(cmd)
        self.fb.fill(0)
        self.show()

    def _cmd(self, cmd):
        self.i2c.writeto(self.addr, bytes((0x80, cmd)))

    def show(self, dirty=0xFF):
        if dirty & 0xFF == 0xFF:
            self._cmd(0x21)
            self._cmd(0)
            self._cmd(self.width - 1)
            self._cmd(0x22)
            self._cmd(0)
            self._cmd(self.pages - 1)
            self.i2c.writevto(self.addr, (b"\x40", self.buffer))
            return
        mv = memoryview(self.buffer)
        for page in range(self.pages):
            if dirty & (1 << page):
                self._cmd(0x21)
                self._cmd(0)
                self._cmd(self.width - 1)
                self._cmd(0x22)
                self._cmd(page)
                self._cmd(page)
                self.i2c.writevto(
                    self.addr,
                    (b"\x40", mv[page * self.width:(page + 1) * self.width]),
                )

try:
    oled = _SSD1306(I2C(1, scl=Pin(3), sda=Pin(2), freq=400000))
except Exception:  # display ausente/com defeito
    oled = None

oled_dirty = 0xFF


# Mapeamento serpentino da matriz (linha 0 = topo)
LED_MATRIX = (
    (24, 23, 22, 21, 20),
    (15, 16, 17, 18, 19),
    (14, 13, 12, 11, 10),
    (5, 6, 7, 8, 9),
    (4, 3, 2, 1, 0),
)

# ---------------------------------------------------------------------- #
# Protocolo (espelho de src/bitdoglab/protocol.py)                       #
# ---------------------------------------------------------------------- #

SOF = 0xAA

CMD_SET_PIXEL = 0x01
CMD_DRAW_FRAME = 0x02
CMD_FILL_MATRIX = 0x03
CMD_CLEAR_MATRIX = 0x04
CMD_SET_BRIGHTNESS = 0x05
CMD_SET_RGB = 0x06
CMD_PLAY_TONE = 0x10
CMD_PLAY_NOTES = 0x11
CMD_STOP_TONE = 0x12
CMD_SET_VOLUME = 0x13
CMD_QUEUE_NOTES = 0x14
CMD_PING = 0x20
CMD_EXIT_LISTENER = 0x21
CMD_GET_STATS = 0x22
CMD_SIM_INPUT = 0x23
CMD_OLED_CLEAR = 0x30
CMD_OLED_TEXT = 0x31
CMD_OLED_SHOW = 0x32
CMD_OLED_BITMAP = 0x33

CMD_INPUT_STATE = 0x80
CMD_PONG = 0xA0
CMD_STATS = 0xA1

INPUT_PERIOD_MS = 16      # ~60 Hz
MAX_FRAMES_PER_LOOP = 16  # evita que um fluxo contínuo monopolize o laço

# ---------------------------------------------------------------------- #
# Matriz de LEDs                                                          #
# ---------------------------------------------------------------------- #

fb = [(0, 0, 0)] * 25  # framebuffer indexado pelo índice físico do neopixel
brightness = 40        # 0-255; padrão baixo para limitar corrente/ofuscamento


def flush_matrix():
    for i in range(25):
        r, g, b = fb[i]
        np[i] = (r * brightness // 255, g * brightness // 255, b * brightness // 255)
    np.write()


def clear_matrix():
    for i in range(25):
        fb[i] = (0, 0, 0)
    flush_matrix()


# ---------------------------------------------------------------------- #
# Buzzer: agendador não-bloqueante de notas                               #
# ---------------------------------------------------------------------- #

note_q = []        # fila de (freq_hz, dur_ms); freq 0 = pausa
buzzer_duty = 30000  # duty PWM das notas
note_end = 0       # ticks_ms em que a nota atual termina
note_active = False


def buzzer_start(freq, dur_ms, now):
    global note_end, note_active
    if freq >= 20:
        buzzer.freq(freq)
        buzzer.duty_u16(buzzer_duty)
    else:
        buzzer.duty_u16(0)
    note_end = time.ticks_add(now, dur_ms)
    note_active = True


def buzzer_stop():
    global note_active
    del note_q[:]
    buzzer.duty_u16(0)
    note_active = False


def buzzer_tick(now):
    global note_active
    if note_active and time.ticks_diff(now, note_end) >= 0:
        if note_q:
            freq, dur_ms = note_q.pop(0)
            buzzer_start(freq, dur_ms, note_end)
        else:
            buzzer.duty_u16(0)
            note_active = False


# ---------------------------------------------------------------------- #
# Microfone (GPIO28 / ADC2, MAX4466)                                      #
# ---------------------------------------------------------------------- #
# O sinal é AC polarizado em torno de uma tensão DC própria do módulo;
# calibramos o centro no boot (silêncio ambiente) em vez de assumir 32768
# fixo, pois o offset varia entre placas/microfones.

mic_center = 32768
mic_peak = 0


def calibrate_mic(samples=300):
    global mic_center
    total = 0
    for _ in range(samples):
        total += adc_mic.read_u16()
    mic_center = total // samples


def mic_sample():
    """Chamada a cada volta do laço: atualiza o pico de amplitude da janela."""
    global mic_peak
    amplitude = abs(adc_mic.read_u16() - mic_center)
    if amplitude > mic_peak:
        mic_peak = amplitude


# ---------------------------------------------------------------------- #
# Comunicação                                                             #
# ---------------------------------------------------------------------- #


# Contadores do enlace (CMD_GET_STATS): frames recebidos válidos, frames
# descartados por checksum, erros ao executar um comando e frames enviados.
# O host compara com os contadores dele para achar mensagens perdidas.
ST_RX_OK, ST_RX_BAD, ST_ERRORS, ST_TX = range(4)
stats = [0, 0, 0, 0]


def send_frame(cmd, payload=b""):
    stats[ST_TX] += 1
    chk = cmd ^ len(payload)
    for byte in payload:
        chk ^= byte
    sys.stdout.buffer.write(bytes((SOF, cmd, len(payload))) + payload + bytes((chk,)))

DEBOUNCE_MS = 10
btn_state = 0
edge_press = 0
edge_release = 0
btn_locked = 0
btn_unlock = [0, 0, 0, 0]

sim_buttons = 0
sim_joy = None
sim_end = 0


def buttons_tick():
    global btn_state, edge_press, edge_release, btn_locked, sim_buttons, sim_joy
    now = time.ticks_ms()
    if (sim_buttons or sim_joy) and time.ticks_diff(now, sim_end) >= 0:
        sim_buttons = 0
        sim_joy = None
    if btn_locked:
        for i in range(4):
            if btn_locked & (1 << i) and time.ticks_diff(now, btn_unlock[i]) >= 0:
                btn_locked &= ~(1 << i)
    b = 0
    if not btn_a.value():
        b |= 0x01
    if not btn_b.value():
        b |= 0x02
    if not btn_c.value():
        b |= 0x04
    if not btn_joy.value():
        b |= 0x08
    b |= sim_buttons
    changed = (b ^ btn_state) & ~btn_locked
    if changed:
        edge_press |= changed & b
        edge_release |= changed & ~b
        btn_state ^= changed
        btn_locked |= changed
        for i in range(4):
            if changed & (1 << i):
                btn_unlock[i] = time.ticks_add(now, DEBOUNCE_MS)


def send_input_state():
    global mic_peak, edge_press, edge_release
    buttons_tick()
    jx, jy = adc_x.read_u16(), adc_y.read_u16()
    if sim_joy:
        jx, jy = sim_joy
    send_frame(
        CMD_INPUT_STATE,
        struct.pack(
            ">BHHHBB", btn_state, jx, jy,
            min(mic_peak, 0xFFFF), edge_press, edge_release,
        ),
    )
    mic_peak = 0
    edge_press = 0
    edge_release = 0


exit_listener = False


anim_timer = None


def anim_manutencao():
    global anim_timer
    if globals().get("anim_timer") is not None:
        return True
    if oled is None:
        return False
    try:
        with open("manutencao.bdv", "rb") as f:
            if f.read(4) != b"BDV1":
                return False
            h = f.read(4)
            fps_centi = (h[0] << 8) | h[1]
            frames = [f.read(1024) for _ in range((h[2] << 8) | h[3])]
    except OSError:
        return False
    if not frames or not fps_centi:
        return False
    idx = [0]

    def tick(t):
        oled.buffer[:] = frames[idx[0]]
        idx[0] = (idx[0] + 1) % len(frames)
        try:
            oled.show()
        except OSError:
            pass

    from machine import Timer
    anim_timer = Timer(period=100000 // fps_centi, mode=Timer.PERIODIC, callback=tick)
    return True


def sinal_manutencao():
    np[LED_MATRIX[0][0]] = (16, 0, 0)
    np.write()
    if oled and not anim_manutencao():
        try:
            oled.fb.fill(0)
            oled.fb.text("MODO", 48, 20, 1)
            oled.fb.text("MANUTENCAO", 24, 32, 1)
            oled.show()
        except OSError:
            pass


def handle_frame(cmd, p):
    global brightness, exit_listener, oled_dirty, buzzer_duty
    global sim_buttons, sim_joy, sim_end
    if cmd == CMD_SET_PIXEL and len(p) == 5:
        x, y = p[0], p[1]
        if x < 5 and y < 5:
            fb[LED_MATRIX[y][x]] = (p[2], p[3], p[4])
            flush_matrix()
    elif cmd == CMD_DRAW_FRAME and len(p) == 75:
        for i in range(25):
            fb[LED_MATRIX[i // 5][i % 5]] = (p[3 * i], p[3 * i + 1], p[3 * i + 2])
        flush_matrix()
    elif cmd == CMD_FILL_MATRIX and len(p) == 3:
        for i in range(25):
            fb[i] = (p[0], p[1], p[2])
        flush_matrix()
    elif cmd == CMD_CLEAR_MATRIX:
        clear_matrix()
    elif cmd == CMD_SET_BRIGHTNESS and len(p) == 1:
        brightness = p[0]
        flush_matrix()
    elif cmd == CMD_SET_RGB and len(p) == 3:
        for i in range(3):
            led_rgb[i].duty_u16(p[i] * 257)
    elif cmd == CMD_PLAY_TONE and len(p) == 4:
        freq, dur_ms = struct.unpack(">HH", p)
        del note_q[:]
        buzzer_start(freq, dur_ms, time.ticks_ms())
    elif cmd == CMD_PLAY_NOTES and len(p) >= 4 and len(p) % 4 == 0:
        del note_q[:]
        for i in range(0, len(p), 4):
            note_q.append(struct.unpack_from(">HH", p, i))
        freq, dur_ms = note_q.pop(0)
        buzzer_start(freq, dur_ms, time.ticks_ms())
    elif cmd == CMD_QUEUE_NOTES and len(p) >= 4 and len(p) % 4 == 0:
        for i in range(0, len(p), 4):
            note_q.append(struct.unpack_from(">HH", p, i))
        if not note_active:
            freq, dur_ms = note_q.pop(0)
            buzzer_start(freq, dur_ms, time.ticks_ms())
    elif cmd == CMD_STOP_TONE:
        buzzer_stop()
    elif cmd == CMD_SET_VOLUME and len(p) == 1:
        buzzer_duty = p[0] * 128
        if note_active:
            buzzer.duty_u16(buzzer_duty if buzzer.freq() >= 20 else 0)
    elif cmd == CMD_PING:
        send_frame(CMD_PONG, bytes((FW_VERSION,)) + unique_id())
    elif cmd == CMD_EXIT_LISTENER:
        exit_listener = True
    elif cmd == CMD_GET_STATS:
        send_frame(CMD_STATS, struct.pack(">IIII", *stats))
    elif cmd == CMD_SIM_INPUT and len(p) == 7:
        mask, jx, jy, dur_ms = struct.unpack(">BHHH", p)
        sim_buttons = mask & 0x0F
        sim_joy = None if jx == 0xFFFF else (jx, jy)
        sim_end = time.ticks_add(time.ticks_ms(), dur_ms)
    elif cmd == CMD_OLED_CLEAR:
        if oled:
            oled.fb.fill(0)
            oled_dirty = 0xFF
    elif cmd == CMD_OLED_TEXT and len(p) >= 2:
        if oled:
            try:
                oled.fb.text(bytes(p[2:]).decode(), p[0], p[1], 1)
            except (ValueError, UnicodeError):
                pass
            else:
                first = p[1] >> 3
                last = (p[1] + 7) >> 3
                oled_dirty |= 1 << first
                if last != first and last < 8:
                    oled_dirty |= 1 << last
    elif cmd == CMD_OLED_SHOW:
        if oled and oled_dirty:
            try:
                oled.show(oled_dirty)
            except OSError:
                pass
            oled_dirty = 0
    elif cmd == CMD_OLED_BITMAP and len(p) > 2:
        if oled:
            offset = (p[0] << 8) | p[1]
            data = p[2:]
            if offset + len(data) <= len(oled.buffer):
                oled.buffer[offset:offset + len(data)] = data
                page = offset >> 7  # 128 bytes por página
                last = (offset + len(data) - 1) >> 7
                while page <= last:
                    oled_dirty |= 1 << page
                    page += 1
    # comandos desconhecidos são ignorados (compatibilidade futura)


def main():
    # Modo manutenção: botão A pressionado no boot -> sinaliza e sai pro REPL.
    if not btn_a.value():
        sinal_manutencao()
        return

    buzzer_stop()
    clear_matrix()
    for _pwm in led_rgb:
        _pwm.duty_u16(0)
    np[LED_MATRIX[2][2]] = (0, 12, 0)
    np.write()
    calibrate_mic()  # ambiente deve estar em silêncio relativo neste instante
    time.sleep_ms(150)
    clear_matrix()

    micropython.kbd_intr(-1)

    poller = select.poll()
    poller.register(sys.stdin, select.POLLIN)

    stdin = sys.stdin.buffer
    last_report = time.ticks_ms()

    while True:
        # 1) Drena a entrada e despacha frames completos. Depois do SOF o
        #    resto do frame é lido em BLOCO (2 chamadas), não byte a byte —
        #    ler 1 byte por vez custa ~50-100 us/byte no MicroPython e não
        #    acompanha o fluxo de vídeo. O host escreve cada frame de uma
        #    vez só, então os read() bloqueiam por microssegundos. Se um
        #    frame vier truncado (host encerrado no meio da escrita), o
        #    listener fica parado no read() até chegarem mais bytes: o
        #    MicroPython não tem read() com tempo limite, e ler byte a byte
        #    com poll() custaria o desempenho do vídeo. Quem destrava é o
        #    host, que manda um preâmbulo de bytes nulos ao conectar e
        #    sempre que a placa fica muda (connection.py, RESYNC); o frame
        #    pendente se completa, falha no checksum e é descartado.
        handled = 0
        while handled < MAX_FRAMES_PER_LOOP and poller.poll(0):
            data = stdin.read(1)
            if not data:
                break
            if data[0] != SOF:
                continue
            header = stdin.read(2)
            length = header[1]
            body = stdin.read(length + 1)
            chk = header[0] ^ length
            for b in body:
                chk ^= b
            if chk == 0:
                stats[ST_RX_OK] += 1
                try:
                    handle_frame(header[0], body[:-1])
                except Exception:
                    stats[ST_ERRORS] += 1
            else:
                stats[ST_RX_BAD] += 1
            handled += 1

        if exit_listener:
            micropython.kbd_intr(3)
            buzzer_stop()
            clear_matrix()
            for _pwm in led_rgb:
                _pwm.duty_u16(0)
            sinal_manutencao()
            return

        now = time.ticks_ms()

        buzzer_tick(now)
        buttons_tick()
        mic_sample()

        if time.ticks_diff(now, last_report) >= INPUT_PERIOD_MS:
            last_report = now
            send_input_state()

        time.sleep_ms(1)

main()