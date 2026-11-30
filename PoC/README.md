# Mergulho: jogo da prova de conceito

- [mergulho.py](mergulho.py): o jogo completo, com a biblioteca e peixes no
  OLED do menu.
- [teste_comparacao/](teste_comparacao/): o mesmo jogo sem os peixes, escrito
  com a biblioteca (`com_biblioteca.py`) e sem ela (`sem_biblioteca_jogo.py`
  no PC e `sem_biblioteca_firmware.py` na placa). A bancada
  [bench/complexidade.py](../bench/complexidade.py) compara as duas versões.

## O jogo

O mar está escuro: a tela do PC mostra só a luz da lanterna em volta do
mergulhador, e o resto está na placa.

| Na placa | O que mostra |
|---|---|
| matriz 5x5 | sonar: tesouro amarelo, mina vermelha |
| buzzer | bipa mais rápido perto do tesouro |
| OLED | oxigênio, tesouros, nível e pontos |
| LED RGB | oxigênio: verde, amarelo e vermelho piscando |

Joystick (eixo X) move para os lados, segurar **A** sobe, **B** pausa e **C**
liga e desliga o som. Cada mina tira 30% do oxigênio, que recarrega na
superfície. São 3 níveis com 3 tesouros cada.

## Rodar

Com a placa gravada com o firmware da biblioteca
([docs/FLASHING.md](../docs/FLASHING.md)):

```
python PoC/mergulho.py
python PoC/teste_comparacao/com_biblioteca.py
```

## Rodar a versão sem a biblioteca

Ela usa outro programa na placa, e gravá-lo **apaga o firmware da biblioteca**.

1. Segure **A** ao conectar o USB (modo manutenção) e abra a placa no Thonny
   ou no MicroPico do VS Code.
2. Copie para a placa o driver do OLED, `ssd1306.py`, da pasta `libs_software/`
   do [repositório da BitDogLab](https://github.com/BitDogLab/BitDogLab), e o
   `teste_comparacao/sem_biblioteca_firmware.py` com o nome `main.py`.
3. Feche a IDE (para liberar a porta), reconecte o USB e rode:
   ```
   python PoC/teste_comparacao/sem_biblioteca_jogo.py
   ```
   Com mais de uma placa ligada, ele abre a primeira que encontrar.

Para voltar ao firmware da biblioteca, segure **A** ao conectar o USB e rode
`bitdoglab-flash`.
