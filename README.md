# bitdoglab — BitDogLab como controle para jogos Pygame

Biblioteca Python que transforma a placa educacional
[BitDogLab V7](https://github.com/BitDogLab/BitDogLab) em controle e em saída
de luz e som para jogos em Pygame, sem que o jogo precise lidar com porta
serial, threads ou protocolo. Projeto do TCC de Diego Breskovit Morcelli
(IFFar Frederico Westphalen).

## Como funciona

```
   PC (host)                                      BitDogLab (device)
┌───────────────────────────┐   USB serial    ┌──────────────────────┐
│ jogo Pygame               │  (protocolo     │ firmware/main.py     │
│   └─ biblioteca bitdoglab │◄── binário ────►│ (listener contínuo)  │
│      (thread de leitura)  │                 │ matriz | buzzer |    │
└───────────────────────────┘                 │ botões | joystick    │
                                              └──────────────────────┘
```

- A placa é gravada **uma única vez**. Depois, todo o jogo roda no PC.
- Uma thread lê a porta em segundo plano e guarda o estado das entradas.
  Os métodos de leitura só consultam esse estado e **nunca bloqueiam** o jogo.
- As saídas não esperam resposta da placa. A escrita só espera se o jogo
  mandar comandos mais rápido do que a placa executa (no máximo 0,5 s).
- Se o cabo sai, a biblioteca reconecta sozinha, sem lançar exceção.

## Instalação

Na raiz do projeto, com a placa no USB:

```bash
pip install -e .              # instala a biblioteca (única dependência: pyserial)
python -m bitdoglab.flash     # grava o MicroPython e o firmware na placa, uma vez
```

Gravação manual e problemas comuns: [docs/FLASHING.md](docs/FLASHING.md).

## Uso

```python
import pygame
from bitdoglab import BitDogLab

pygame.init()
tela = pygame.display.set_mode((320, 240))
relogio = pygame.time.Clock()
x, y = 160, 120
with BitDogLab() as placa:              # encontra a porta e conecta
    while not placa.was_pressed("B"):   # botão B encerra
        pygame.event.pump()
        dx, dy = placa.get_joystick()   # -1.0 a 1.0, não bloqueia
        x, y = x + 4 * dx, y - 4 * dy
        if placa.was_pressed("A"):
            placa.play_tone("A5", 100)  # nota Lá por 100 ms
        tela.fill("black")
        pygame.draw.circle(tela, "gold", (x, y), 10)
        pygame.display.flip()
        relogio.tick(60)
```

## Comandos principais

| Grupo | Métodos |
|---|---|
| Entradas | `get_joystick()`, `is_pressed(b)`, `was_pressed(b)`, `get_direction()`, `get_mic_level()` |
| Matriz e LED RGB | `set_pixel(x, y, cor)`, `draw_matrix(quadro)`, `fill(cor)`, `clear()`, `set_rgb(cor)` |
| Som | `play_tone(nota, ms)`, `play_notes(seq)`, `play_sfx(nome)` |
| Efeitos prontos | `show_image(nome)`, `play_animation(nome)` |
| Display OLED | `oled_message(...)`, `oled_text(texto, x, y)`, `mirror_surface(surface)`, `play_video(arquivo)` |
| Conexão | `BitDogLab(port=None)`, `ping()`, `is_connected`, `list_boards()`, `close()` |

Botões: `"A"`, `"B"`, `"C"` e `"JOY"`. Cores: nome (`"red"`) ou `(r, g, b)`.
Todos os métodos, parâmetros e efeitos disponíveis estão em
**[docs/API.md](docs/API.md)**.

## Mais documentação

| Onde | O quê |
|---|---|
| [docs/API.md](docs/API.md) | referência completa da API |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | o protocolo binário entre o PC e a placa |
| [docs/FLASHING.md](docs/FLASHING.md) | como gravar o firmware na placa |
| [PoC/](PoC/README.md) | *Mergulho*, o jogo da prova de conceito do TCC, e o teste de comparação com e sem a biblioteca |
| [bench/](bench/README.md) | bancadas de medição do TCC (latência, estabilidade, laço do jogo, robustez, complexidade) |
| [CREDITS.md](CREDITS.md) | origem dos efeitos, das melodias e do código de terceiros |
| [LICENSE](LICENSE) | licença GPL v3 |
