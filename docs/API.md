# API da biblioteca `bitdoglab`

Referência completa dos métodos da classe `BitDogLab`. Para começar, veja o
[README principal](../README.md).

- [Construtor](#construtor)
- [Entradas](#entradas) · [Microfone](#microfone)
- [Matriz de LEDs e LED RGB](#matriz-de-leds-5x5-e-led-rgb) · [Buzzer](#buzzer) · [Efeitos prontos](#efeitos-prontos-sons-e-animações)
- [Display OLED](#display-oled-128x64) · [Vídeo no OLED](#vídeo-no-oled)
- [Conexão e diagnóstico](#conexão-e-diagnóstico)

## Construtor

```python
BitDogLab(port=None, serial_id=None, auto_reconnect=True, deadzone=0.12,
          invert_x=False, invert_y=False, swap_axes=False,
          mic_scale=6000)
```

Conecta no construtor (auto-detecta pelo VID USB 0x2E8A da Raspberry Pi;
com várias placas, tenta as portas pela ordem do número, COM5 antes de
COM19, e pula as que estiverem ocupadas)
e faz um PING: se a placa não responder ou o firmware for mais velho que
o esperado, emite um `RuntimeWarning` dizendo o que regravar.
Suporta `with BitDogLab() as board:`.

## Entradas

| Método | Retorno |
|---|---|
| `get_joystick()` | `(x, y)` floats −1.0..1.0; +x = direita, +y = cima; zona morta aplicada |
| `get_joystick_raw()` | ADCs crus `(0..65535, 0..65535)` |
| `get_direction(threshold=0.5, eight_way=True)` | `"up"`, `"down-left"`, ... ou `None`; com histerese, para menus e jogos de grade |
| `is_pressed("A"\|"B"\|"C"\|"JOY")` | `True` enquanto pressionado |
| `was_pressed(botao)` | `True` uma vez por aperto (borda; ideal para jogos). Nenhum toque se perde, por mais curto que seja, e a vibração do contato não gera aperto falso |
| `was_released(botao)` | `True` uma vez por soltura |
| `held_ms(botao)` | há quantos ms está pressionado (0 se solto): pulo carregado, segurar para confirmar |
| `get_buttons()` | dict com o estado dos 4 botões |

## Microfone

O microfone diz quanto barulho está sendo feito, sem reconhecer notas. O
firmware calibra o silêncio quando a placa liga e manda, junto com os
botões (~60 vezes por segundo), o maior pico de som desde o envio anterior.

| Método | Retorno |
|---|---|
| `get_mic_level()` | nível de som de 0.0 (silêncio) a 1.0 (bem alto): o pico cru dividido por `mic_scale` |
| `get_mic_raw()` | pico cru do último envio (0–65535), para calibrar `mic_scale` |
| `is_loud(threshold=0.5)` | `True` enquanto o nível estiver em `threshold` ou acima (grito, palma, sopro) |

```python
gritando = board.is_loud(0.55)
if gritando and not gritou_antes:   # um pulo por grito, não um por quadro
    pular()
gritou_antes = gritando
```

> **Ajuste:** se o nível fica em 1.0 com o ambiente quieto (o microfone da
> Pico W satura com o ruído da sala), aumente `mic_scale`; se nunca sobe,
> diminua. `get_mic_raw()` mostra o valor cru para calibrar.

## Matriz de LEDs 5x5 e LED RGB

| Método | Descrição |
|---|---|
| `set_pixel(x, y, cor)` | (0,0) = canto superior esquerdo; cor = nome (`"red"`, `"cyan"`, ...) ou `(r, g, b)` |
| `draw_matrix(frame)` | matriz inteira em 1 comando: lista de 25 cores ou 5 linhas × 5 |
| `fill(cor)` / `clear()` | preenche / apaga |
| `set_brightness(0.0..1.0)` | brilho global (padrão do firmware ≈ 0.16) |
| `set_rgb(cor)` | cor do LED RGB da placa (nome ou `(r, g, b)`; `"off"` apaga). Vidas, dano, status, sem gastar a matriz |

## Buzzer

| Método | Descrição |
|---|---|
| `play_tone(freq_ou_nota, ms)` | ex.: `play_tone(440, 200)` ou `play_tone("A4", 200)` |
| `play_notes(seq)` | ex.: `play_notes([("C4", 200), (None, 100), ("G4", 400)])` — `None` = pausa |
| `queue_notes(seq)` | como `play_notes`, mas **anexa** à fila sem cortar o que toca (músicas longas em lotes) |
| `stop_tone()` | silencia e descarta a fila |
| `set_volume(0.0..1.0)` | volume (escala perceptual: 0.3 já é baixo; padrão ≈ 0.97) |

Sequências com mais de 63 notas são divididas automaticamente.
Notas iguais em sequência ganham uma pausa de 20 ms, tirada da primeira, para
não soarem como uma só; a duração total não muda. Notas de até 40 ms não são
separadas, para preservar as varreduras.

## Efeitos prontos: sons e animações

Não precisa modelar cada som ou quadro: a biblioteca traz uma coleção
pronta (módulos `bitdoglab.sfx` e `bitdoglab.matrix`; origens em
[CREDITS.md](../CREDITS.md)).

| Método | Descrição |
|---|---|
| `play_sfx(nome)` | efeito sonoro ou melodia pelo nome (listas abaixo) |
| `show_image(nome, cor="red")` | imagem 5x5 pelo nome (lista abaixo); ou uma máscara própria `"09090:99999:99999:09990:00900"` (0–9 = brilho); ou 25 cores |
| `play_animation(nome, cor="red", loop=False)` | animação na matriz pelo nome (lista abaixo) ou lista própria `[(imagem, ms), ...]`. Sem `loop`, apaga a matriz ao terminar; retorna o player (`.stop()`, `.wait()`, `.is_playing`) |
| `stop_animation()` | interrompe a animação |

Nomes disponíveis:

- **Efeitos sonoros:** `coin`, `one_up`, `fireball`, `jump_up`, `jump_down`, `power_up`, `power_down`, `ba_ding`, `wawawawaa`, `start`, `level_up`, `hurt`, `game_over`, `select`, `menu`, `error`, `laser`, `explosion`, `beep`, `star_trek`, `door_swish`, `r2d2`, `triple_zero`, `l3_37`, `zap`, `zap2`, `siren`, `fall`, `rise`, `twotone`
- **Melodias** (micro:bit): `ode`, `entertainer`, `prelude`, `nyan`, `birthday`, `wedding`, `funeral`, `dadadadum`, `ringtone`, `funk`, `blues`, `punchline`, `python`, `baddy`, `chase`
- **Imagens:** rostos `HAPPY`, `SAD`, `ANGRY`, `SURPRISED`, `ASLEEP`...; `HEART`, `HEART_SMALL`, `ARROW_N`..`ARROW_NW`, `CLOCK1`..`CLOCK12`, `GHOST`, `PACMAN`, `SKULL`, `SWORD`, `TARGET`, `DUCK`, `RABBIT`, `HOUSE`, `YES`, `NO`, dígitos `"0"`..`"9"` (placar/vidas) e mais 30
- **Animações:** `heartbeat` (bater do coração do programa de teste da placa), `heart_pulse`, `explosion`, `wink`, `rainbow`, `fire`, `rain`, `sparkle`, `clock`, `arrows`, `countdown`

```python
if board.was_pressed("A"):
    board.play_sfx("coin")
    board.play_animation("explosion")
board.show_image(str(vidas), "green")     # dígito na matriz
board.play_animation("rainbow", loop=True)
```

As tabelas `SFX`, `MELODIES`, `IMAGES` e `ANIMATIONS` são dicionários
comuns: importe, copie e altere à vontade (`from bitdoglab import SFX`).

### Música própria

```python
from bitdoglab import melody
board.play_notes(melody.load_midi("musica.mid"))
```

`melody.load_midi` lê um `.mid` (a cada instante a nota mais aguda, sem a
bateria; `track=N` para uma faixa só; `arpeggio_ms=20` alterna a melodia
(2 de cada 3 fatias) com a segunda voz logo abaixo dela, o truque chiptune
para duas vozes num buzzer só) e devolve `[(nota, ms), ...]`. Áudio
gravado (.wav, .mp3) não é lido: procure o MIDI da música. Músicas
longas podem ser enviadas em lotes com `queue_notes`.

## Display OLED (128x64)

| Método | Descrição |
|---|---|
| `oled_message("GAME OVER", "", "PONTOS: 12")` | limpa e escreve até 6 linhas (centralizadas; `center=False` alinha à esquerda) |
| `oled_text(texto, x=0, y=0, show=True)` | texto na posição de pixel (x, y), fonte 8x8 (16 col × 8 linhas) |
| `oled_clear()` | apaga o display |
| `oled_bitmap(dados, offset=0)` | escreve bytes crus no framebuffer (imagens estáticas) |
| `mirror_surface(surface, max_fps=15)` | **espelha a tela do jogo** (`pygame.Surface`) no OLED em 1 bit, com dithering e delta por página; chame a cada frame, ele mesmo limita a taxa |

Acentos são transliterados automaticamente ("ação" → "acao"). Cada
atualização de texto leva ~25 ms na placa — use para placar/mensagens
(eventos), não para animação a cada frame.

## Vídeo no OLED

Módulo `bitdoglab.video`.

| Método | Descrição |
|---|---|
| `play_video(fonte, fps=12, loop=False)` | toca em segundo plano; `fonte` = caminho `.mp4`/`.gif`/`.bdv` ou objeto `Video` |
| `stop_video()` / `is_playing_video` | interrompe / consulta |
| `video.convert_video(caminho, fps, dither, invert)` | converte para 128x64 1-bit (dithering Floyd-Steinberg) |
| `Video.save("x.bdv")` / `Video.load` | formato próprio: converte uma vez, reproduz sem dependências |

Converter exige dependências opcionais: `pip install opencv-python`
(mp4/avi) e/ou `pip install pillow` (gif + dithering). A reprodução em
si usa só o protocolo (delta por página: só o que mudou é reenviado).
Limite prático: 20 fps (o `show()` do display leva ~25 ms via I2C).

## Conexão e diagnóstico

| Método/atributo | Descrição |
|---|---|
| `ping(timeout=1.0)` | latência de ida e volta em ms (ou `None`) |
| `firmware_version`, `unique_id` | preenchidos pelo PING inicial (`unique_id` = 16 hex do RP2040). Se a versão da placa for diferente da esperada pela biblioteca, a conexão avisa para regravar |
| `bitdoglab.list_boards()` | `[(porta, unique_id, versao_fw), ...]` das placas conectadas |
| `BitDogLab(serial_id="e660...")` | conecta numa placa específica pelo `unique_id` (ou prefixo): **dois jogadores, duas placas** no mesmo PC, sem depender da ordem das portas |
| `is_connected` | `False` durante uma queda (com `auto_reconnect=True` a biblioteca reconecta sozinha; saídas viram no-op enquanto isso) |
| `close()` | apaga matriz, silencia buzzer e libera a porta (também registrado via `atexit` para fechamentos abruptos) |
| `link_stats(timeout=1.0)` | contadores do enlace nos dois lados (frames enviados, recebidos e descartados no host e na placa, escritas descartadas, reconexões); a diferença entre os lados dá as mensagens perdidas |
| `frames_sent`, `frames_received`, `writes_dropped`, `reconnects` | os contadores do host, como atributos |