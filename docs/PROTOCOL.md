# Protocolo de comunicação BitDogLab ↔ PC

Protocolo binário leve sobre USB serial (CDC), no modelo **Host-Device**:
o PC (host) envia comandos de saída e a placa (device) executa; a placa
transmite continuamente o estado das entradas físicas. Inspirado no
Firmata (mensagens compactas de poucos bytes), mas com abstração
orientada a periféricos nomeados em vez de pinos genéricos.

- Transporte: USB CDC (porta serial virtual). Baud nominal 115200 — o
  RP2040 ignora o valor em CDC, mas ele é documentado para reprodutibilidade.
- Inteiros de 16 bits: **big-endian** (`>H` no `struct`).
- Implementações: `src/bitdoglab/protocol.py` (host) e `firmware/main.py`
  (device, espelho). Mudanças devem ser aplicadas nos dois lados.

## Formato do frame

Único formato, idêntico nos dois sentidos:

```
+------+------+------+--------------------+------+
| 0xAA | CMD  | LEN  | payload (LEN bytes)| CHK  |
+------+------+------+--------------------+------+
  SOF    1B     1B      0..255 bytes        1B
```

- **SOF** (`0xAA`): byte de início de frame, usado para sincronização.
- **CMD**: identificador do comando/periférico.
- **LEN**: tamanho do payload (0–255).
- **CHK**: XOR de CMD, LEN e todos os bytes do payload.

### Recepção (máquina de estados)

```
WAIT_SOF --0xAA--> CMD --> LEN --> PAYLOAD (LEN bytes) --> CHK --> WAIT_SOF
```

Regras de robustez (testadas em `tests/test_protocol.py`):

- Bytes fora de um frame (lixo/ruído) são ignorados até o próximo `0xAA`.
- Checksum inválido ⇒ frame descartado (contador `frames_bad`) e
  ressincronização no próximo `0xAA`.
- `0xAA` e qualquer outro valor **dentro** do payload não confundem o
  parser (os estados intermediários não procuram SOF).
- Frame truncado (ex.: queda de conexão) é detectado ao falhar o
  checksum; num fluxo contínuo o parser se recupera sozinho. Após uma
  reconexão o host também chama `FrameParser.reset()`.

No device a validação é a mesma, mas depois do SOF o restante do frame é
lido **em bloco** (o campo LEN à frente permite saber quantos bytes
esperar): ler a serial byte a byte no MicroPython custa ~50–100 µs por
byte e não acompanharia o fluxo de vídeo.

### Ressincronização (frame truncado no device)

A leitura em bloco tem um custo: se um frame chegar pela metade (host
encerrado no meio de uma escrita), o listener fica parado no `read()`
esperando o resto, sem reportar entradas. O MicroPython não oferece
`read()` com tempo limite, então quem destrava é o host, com um
**preâmbulo de 258 bytes nulos** (`connection.RESYNC`):

- enviado a cada abertura da porta, antes de qualquer comando;
- reenviado sempre que a placa conectada fica 0,5 s sem transmitir nada
  (ela reporta as entradas a ~60 Hz, então silêncio indica listener
  travado);
- enviado pelo gravador antes do `EXIT_LISTENER`.

258 é o maior frame possível depois do SOF (2 bytes de cabeçalho, 255 de
payload e o checksum): os nulos completam o frame pendente, que falha no
checksum e é descartado. Com o listener ocioso eles não têm efeito, porque
bytes diferentes de `0xAA` fora de um frame são ignorados.

## Comandos host → placa

| CMD  | Nome           | Payload                              | Descrição                                                                                                                                                                                                  |
| ---- | -------------- | ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0x01 | SET_PIXEL      | `x u8, y u8, r u8, g u8, b u8` (5 B) | Acende o pixel (x, y); (0,0) = canto superior esquerdo                                                                                                                                                     |
| 0x02 | DRAW_FRAME     | `25 × (r, g, b)` (75 B)              | Matriz inteira, linha a linha a partir do topo                                                                                                                                                             |
| 0x03 | FILL_MATRIX    | `r u8, g u8, b u8` (3 B)             | Preenche a matriz com uma cor                                                                                                                                                                              |
| 0x04 | CLEAR_MATRIX   | — (0 B)                              | Apaga a matriz                                                                                                                                                                                             |
| 0x05 | SET_BRIGHTNESS | `nivel u8` (1 B)                     | Brilho global 0–255 (fator aplicado pelo firmware)                                                                                                                                                         |
| 0x06 | SET_RGB        | `r u8, g u8, b u8` (3 B)             | LED RGB da placa (PWM em GPIO13/11/12)                                                                                                                                                      |
| 0x10 | PLAY_TONE      | `freq u16, dur_ms u16` (4 B)         | Toca um tom; interrompe o que estiver tocando                                                                                                                                                              |
| 0x11 | PLAY_NOTES     | `N × (freq u16, dur_ms u16)` (4N B)  | Sequência de até 63 notas; `freq = 0` é pausa. Substitui o que estiver tocando                                                                                                                             |
| 0x12 | STOP_TONE      | — (0 B)                              | Silencia e descarta notas pendentes                                                                                                                                                                        |
| 0x13 | SET_VOLUME     | `volume u8` (1 B)                    | Duty do PWM das notas: 0–255 → 0–50 % (acima disso o buzzer não fica mais alto)                                                                                                                        |
| 0x14 | QUEUE_NOTES    | `N × (freq u16, dur_ms u16)` (4N B)  | Anexa até 63 notas à fila **sem** cortar a atual (inicia se o buzzer estiver ocioso). A biblioteca divide `play_notes` com mais de 63 notas em um PLAY_NOTES + QUEUE_NOTES, num único write |
| 0x20 | PING           | — (0 B)                              | Placa responde PONG (medição de latência)                                                                                                                                                                  |
| 0x21 | EXIT_LISTENER  | — (0 B)                              | Encerra o listener, reabilita o Ctrl-C e libera o REPL (usado pelo gravador `bitdoglab-flash`)                                                                                                             |
| 0x22 | GET_STATS      | — (0 B)                              | Pede os contadores do enlace; a placa responde com `STATS` (0xA1). Usado por `link_stats()` e pela bancada de estabilidade                                                                                 |
| 0x23 | SIM_INPUT      | `botoes u8, joyX u16, joyY u16, dur_ms u16` (7 B) | Entrada sintética: por `dur_ms` os botões da máscara contam como pressionados e o joystick reporta (joyX, joyY); `joyX = 0xFFFF` não mexe no joystick. Entra antes do debounce e do report, percorrendo o caminho de um aperto real. Usado pelas bancadas de latência e de estabilidade |
| 0x30 | OLED_CLEAR     | — (0 B)                              | Limpa o buffer do display (não atualiza a tela)                                                                                                                                                            |
| 0x31 | OLED_TEXT      | `x u8, y u8, texto ASCII` (2+N B)    | Escreve texto no buffer na posição de pixel (x, y), fonte 8x8                                                                                                                                              |
| 0x32 | OLED_SHOW      | — (0 B)                              | Transfere o buffer ao display via I2C                                                                                                                                                                      |
| 0x33 | OLED_BITMAP    | `offset u16, dados crus` (2+N B)     | Copia bytes direto no framebuffer (MONO_VLSB) a partir de `offset`; usado para imagens e vídeo                                                                                                             |

O firmware ignora comandos desconhecidos ou com LEN inconsistente
(compatibilidade com versões futuras do protocolo).

### Display OLED (0x30–0x32)

O display SSD1306 128x64 trabalha com um framebuffer na placa: CLEAR e
TEXT só alteram o buffer; SHOW transfere o buffer por I2C (400 kHz) e
pausa brevemente o listener. O SHOW retransmite
**apenas as páginas de 128 bytes alteradas** desde o último SHOW (~3 ms
por página); o pior caso (buffer inteiro, 1 KB) continua custando
**~20–30 ms**. Por isso o buffer é separado do show: o host agrupa
várias escritas e atualiza a tela uma única vez. Se a placa não tiver
display funcional, os comandos de OLED são ignorados silenciosamente.

### Vídeo no OLED (0x33)

`OLED_BITMAP` transporta bytes **no formato nativo do display**
(MONO_VLSB: 8 páginas de 128 bytes; bit 0 = linha de cima da página):
a placa apenas copia o payload para `buffer[offset:]`, sem nenhum
reprocessamento — toda a conversão (escala, dithering, empacotamento)
acontece no host (`src/bitdoglab/video.py`). Um quadro completo são
1024 bytes = 8 comandos de 1 página + `OLED_SHOW`.

Durante um vídeo o host aplica **delta por página**: só as páginas que
mudaram desde o último frame são reenviadas (se nada mudou, nem o SHOW
é enviado), e todos os comandos de um mesmo quadro são agrupados em um
único `write()` na serial. A 12 fps o pior caso (frame inteiro) é
~13 KB/s; com a leitura em bloco do firmware e o SHOW parcial por
páginas, o conjunto acompanha até o limite de 20 fps. A eficiência do
delta depende do dithering: Floyd-Steinberg (padrão, melhor qualidade
por frame) propaga erro entre pixels e "fervilha" no tempo, reenviando
quase todas as páginas; o dithering ordenado (Bayer, `dither="bayer"`)
é estável — regiões estáticas geram os mesmos bytes e são puladas.
Esquema inspirado no projeto ESP32_Video_Display (BadApple), mas
transmitindo pela USB em vez de gravar o vídeo na flash do dispositivo,
coerente com a arquitetura Host-Device.

## Comandos placa → host

| CMD  | Nome        | Payload                                                                                 | Descrição                                                                                                |
| ---- | ----------- | --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| 0x80 | INPUT_STATE | `botoes u8, joyX u16, joyY u16, mic u16, press u8, solt u8` (9 B)                        | Transmitido a ~60 Hz                                                                                        |
| 0xA0 | PONG        | `versao_fw u8, unique_id 8 B` (9 B)                                                     | Resposta ao PING; `unique_id` = `machine.unique_id()` do RP2040, identifica a placa física (multi-placa) |
| 0xA1 | STATS       | `rx_ok u32, rx_bad u32, erros u32, tx u32` (16 B)                                       | Resposta ao GET_STATS: frames recebidos válidos, descartados por checksum, comandos cuja execução falhou e frames enviados (sem contar este). Zeram quando a placa reinicia |

### Byte de botões (INPUT_STATE)

| Bit | Máscara | Botão             |
| --- | ------- | ----------------- |
| 0   | 0x01    | A (GPIO5)         |
| 1   | 0x02    | B (GPIO6)         |
| 2   | 0x04    | C (GPIO10)        |
| 3   | 0x08    | Joystick (GPIO22) |

`1` = pressionado (o firmware já inverte a lógica ativo-baixo dos pull-ups).

Os bytes `press` e `solt` usam a mesma máscara e trazem
as **bordas acumuladas** desde o report anterior: o firmware lê os botões
a cada volta do laço (~1 ms) e marca cada transição solto→pressionado em
`press` e pressionado→solto em `solt`. Um toque de 5 ms entre dois reports
de 16 ms chega com `botoes = 0` nos dois, mas `press` e `solt` marcados —
`was_pressed()`/`was_released()` no host não perdem o toque.

Os botões têm debounce: a primeira borda vale na hora e
trava aquele botão por 10 ms (`DEBOUNCE_MS`), e a vibração do contato cai
nessa janela. Ao destravar, o nível real é comparado de novo; por isso um
toque de 5 ms ainda gera `press` e `solt`, com o `solt` só depois dos 10 ms.

### Joystick (INPUT_STATE)

`joyX` = ADC do GPIO27, `joyY` = ADC do GPIO26, valores crus 0–65535
(centro ≈ 32768). A **interpretação de direção fica no host**
(`BitDogLab.get_joystick()`), pois os próprios exemplos oficiais da
BitDogLab divergem quanto à orientação física do módulo; a biblioteca
usa a convenção dos exemplos V7 (ADC menor = direita/cima) e expõe
`invert_x`/`invert_y`/`swap_axes` para calibração.

### Microfone (INPUT_STATE)

`mic` = **pico de amplitude** (`|amostra − centro|`, 0–65535) captado no
ADC do GPIO28 (MAX4466) durante a janela de ~16 ms desde o report
anterior — não é uma amostra instantânea nem uma medição de dB
calibrada, mas basta para saber se há barulho e quanto (palmas, gritos,
assopros). A placa não manda as amostras: o microfone não reconhece notas.
O firmware calibra o centro (silêncio) uma vez no boot, pois o offset DC
do módulo varia entre placas; por isso é importante que o ambiente
esteja relativamente silencioso no instante em que a placa liga. A
normalização para 0.0–1.0 (`BitDogLab.get_mic_level()`) e o ganho
(`mic_scale`) ficam no host, pela mesma razão de calibração citada para
o joystick.

## Exemplos de frames (hex)

Acender o pixel (2, 3) em vermelho — `SET_PIXEL`:

```
AA 01 05 02 03 FF 00 00 FA
         └x └y └r └g └b   └CHK = 01^05^02^03^FF^00^00 = FA
```

Tocar Lá 440 Hz por 500 ms — `PLAY_TONE`:

```
AA 10 04 01 B8 01 F4 58
         └freq=0x01B8  └dur=0x01F4
```

Estado: botão A pressionado, joystick centrado, mic em silêncio — `INPUT_STATE`:

```
AA 80 09 01 80 00 80 00 00 00 01 00 89
         └botoes └joyX  └joyY  └mic  └press └solt
```

## Justificativa do formato binário

Escolhido frente a strings compactas (decisão da Fase 1 da metodologia):

1. **Tamanho**: comandos comuns cabem em 4–10 bytes (um frame de matriz
   inteira: 79 bytes); o equivalente textual seria 2–3× maior.
2. **Custo de parsing**: no RP2040 evita `split`/`int()` por mensagem;
   a máquina de estados processa 1 byte por iteração com custo O(1).
3. **Integridade**: framing explícito (SOF + LEN) + checksum permitem
   detectar e descartar pacotes corrompidos/incompletos — requisito dos
   testes de robustez do TCC. Texto delimitado por `\n` não oferece
   verificação nativa.
4. **Precedente**: mesma linha do Firmata (mensagens binárias de 3 bytes
   herdadas do MIDI), citado como fundamento no referencial teórico.
