# Créditos e código de terceiros

Este projeto é um projeto de TCC e reutiliza os seguintes códigos de terceiros, com suas respectivas licenças:

## Efeitos sonoros e animações prontos (`src/bitdoglab/sfx.py`, `src/bitdoglab/matrix.py`)

### micro:bit MicroPython — licença MIT
https://github.com/bbcmicrobit/micropython e
https://github.com/microbit-foundation/micropython-microbit-v2
(c) 2015 Damien P. George e Nicholas H. Tollervey.
- Melodias `MELODIES` (dadadadum, entertainer, prelude, ode, nyan,
  ringtone, funk, blues, birthday, wedding, funeral, punchline, python,
  baddy, chase) e os efeitos `ba_ding`, `wawawawaa`, `jump_up`,
  `jump_down`, `power_up`, `power_down`: transcritos de
  `source/microbit/modmusictunes.c` (notação "c4:4" a 120 bpm, convertida
  por `sfx.microbit_tune`).
- Imagens 5x5 em MAIÚSCULAS de `IMAGES` (HEART, HAPPY, SAD, ANGRY,
  ARROW_*, CLOCK*, GHOST, PACMAN, SKULL, DUCK, ... 61 imagens) e as
  animações `clock` e `arrows`: `src/codal_port/microbit_constimage.c`.
  O micro:bit também tem uma matriz 5x5, por isso as imagens servem sem
  adaptação; aqui elas ganham cor na hora de exibir.

### BitDogLab (Escola 4.0 – FEEC/Unicamp, Prof. Fabiano Fruett)
https://github.com/BitDogLab/BitDogLab — hardware sob CERN-OHL-S v2.
- Do programa oficial de teste de periféricos (`Firmware/main.py`):
  sons `beep`, `star_trek`, `door_swish`, `r2d2`, `triple_zero`,
  `explosion`, `l3_37`; imagem `smile_bdl` (rosto azul/ciano) e animações
  `wink`, `explosion` (7 quadros) e `heartbeat` (traçado de ECG com rastro
  esmaecendo, seguido do coração). Os quadros originais são escritos na
  ordem física dos LEDs; `matrix._from_physical` os converte.
- Pinagem da BitDogLab V7 e mapa serpentino da matriz 5x5 (`LED_MATRIX`),
  conforme `basic-examples/README.md` e `libs_software/matriz_bdl.py`.
- Convenção de orientação do joystick e técnica de leitura do microfone,
  conforme `basic-examples/06-joystick` e `basic-examples/07-microfone`.
- Firmware MicroPython 1.22.1 pré-compilado (`Firmware/BitDogLab_W.uf2`),
  usado como padrão pelo gravador `bitdoglab-flash`.

### ChrisHodgesUK/ArduinoAlarms — Unlicense (domínio público)
https://github.com/ChrisHodgesUK/ArduinoAlarms
- Varreduras `zap` (zap1), `zap2`, `siren` (risefall), `fall`, `rise` e
  `twotone`, portadas de `Alarms.ino` (laços de `tone()`/`delay()` viraram
  listas de `(Hz, ms)`).

### bboyho — gist "8-bit sound effects with a piezo"
https://gist.github.com/bboyho/0fcd284f411b1cfc7274336fde6abb45
(a partir de https://bikeshedeffect.weebly.com/arduino-piezo-sounds.html)
- `coin` (segunda nota encurtada de 850 para 400 ms), `one_up`, `fireball`.

## MicroPython (MIT)
https://github.com/micropython/micropython
- A classe `_SSD1306` em `firmware/main.py` é derivada do driver
  `drivers/display/ssd1306.py` com a adição de atualização parcial por página.
- Módulo `neopixel` e runtime MicroPython executados na placa.

## ESP32 Video Display System (MIT) e ESP32_BadApple (Hackerspace-FFM)
https://github.com/younes-makhchan/ESP32_Video_Display
- Inspiração para o módulo `bitdoglab.video` (conversão de vídeo para
  128x64 1-bit).

## Firmata (Hans-Christoph Steiner, 2009)
- Referência conceitual para o protocolo binário orientado a mensagens e
  para a topologia host-device com listener fixo na placa.
