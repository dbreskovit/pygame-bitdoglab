# Gravando o firmware na BitDogLab

Dois passos: (1) instalar o MicroPython na placa (uma única vez) e
(2) enviar o listener `firmware/main.py` para a placa. Depois disso a
placa inicia o listener sozinha a cada boot — nunca mais precisa ser
regravada quando o jogo mudar (essa é a vantagem da arquitetura
Host-Device do TCC).

## Caminho rápido: gravador embutido (sem instalar IDE nenhuma)

A biblioteca traz seu próprio gravador, que faz os dois passos. Na raiz
do projeto, com a placa conectada no USB:

```bash
pip install -e .            # se ainda não instalou a biblioteca
python -m bitdoglab.flash   # ou simplesmente: bitdoglab-flash
```

O gravador:

- acha a placa sozinho pela porta serial;
- **primeira vez (placa sem MicroPython)**: segure BOOTSEL e conecte o
  USB antes de rodar — ele encontra a unidade `RPI-RP2`, copia o
  `BitDogLab-main/Firmware/BitDogLab_W.uf2` automaticamente e espera a
  placa reiniciar (para usar outro MicroPython: `--uf2 caminho.uf2`);
- **regravação**: se o listener antigo estiver rodando, ele pede à placa
  (comando `EXIT_LISTENER` do protocolo) para liberar o REPL — sem
  precisar segurar botão;
- grava `firmware/main.py` como `main.py` na placa (raw REPL, via
  pyserial), reinicia e confirma com um ping que o listener está no ar.

Opções: `python -m bitdoglab.flash caminho/main.py --port COM5 --uf2 caminho.uf2`

As seções abaixo descrevem o processo manual, caso prefira (ou o
gravador não consiga acessar a placa).

## 1. Instalar o MicroPython (.uf2) — manual

1. **Desconecte** o cabo USB da placa.
2. **Segure o botão BOOTSEL** (o botão branco no módulo Raspberry Pi
   Pico, na parte de trás da BitDogLab) e, segurando, **conecte o USB**.
3. Solte o botão. O computador monta uma unidade chamada **`RPI-RP2`**.
4. Copie (arraste) para essa unidade **um** destes arquivos:
   - Recomendado: o `.uf2` oficial mais recente para **Raspberry Pi Pico W**
     em <https://micropython.org/download/RPI_PICO_W/> (é o que o guia
     V7 do repositório oficial recomenda); ou
   - `BitDogLab-main/Firmware/BitDogLab_W.uf2` (MicroPython 1.22.1
     customizado do repositório oficial, com drivers extras congelados).
5. A unidade desaparece e a placa reinicia já rodando MicroPython.

## 2. Enviar o listener (`firmware/main.py`) — manual

O arquivo precisa ficar salvo **na placa** com o nome exato `main.py`
(o MicroPython executa `main.py` automaticamente no boot).

### Opção A — mpremote (linha de comando)

```bash
pip install mpremote
mpremote cp firmware/main.py :main.py
mpremote reset
```

(`mpremote` acha a placa sozinho; se tiver mais de uma serial, use
`mpremote connect COM5 cp firmware/main.py :main.py`.)

### Opção B — Thonny (interface gráfica)

1. Instale o Thonny (<https://thonny.org>) e abra-o.
2. Canto inferior direito → selecione o interpretador
   **MicroPython (Raspberry Pi Pico)** na porta COM da placa.
3. Abra o arquivo `firmware/main.py` deste projeto.
4. **File → Save as... → Raspberry Pi Pico** → salve como `main.py`.
5. Desconecte e reconecte o USB (ou aperte o reset). Pronto.

### Conferindo

Ao ligar, o pixel central da matriz pisca **verde** por um instante:
o listener está ativo. (O driver do display OLED já vem embutido no
`main.py` — não é preciso copiar `ssd1306.py` nem nenhum outro arquivo
para a placa.) Depois rode no PC:

```bash
python -c "from bitdoglab import BitDogLab; p = BitDogLab(); print('firmware', p.firmware_version, '| ping', p.ping(), 'ms'); p.close()"
```

Se aparecer a versão do firmware e um tempo em ms, a placa está pronta.

## Avisos importantes

- **Feche o Thonny antes de rodar o jogo.** A porta serial é exclusiva:
  se o Thonny (ou outro monitor serial) estiver conectado, a biblioteca
  não consegue abrir a porta.
- **Não abra o monitor serial enquanto o listener roda** — o protocolo é
  binário; o que aparece é "lixo", e teclas enviadas podem virar bytes
  de comando.

## Recuperando a placa para reprogramar (modo manutenção)

O listener desabilita o Ctrl-C (`micropython.kbd_intr(-1)`) para que
bytes `0x03` do protocolo não o interrompam. Consequência: o botão
"Stop" do Thonny **não** consegue parar o programa. Para voltar ao REPL
e trocar o `main.py`:

1. **Segure o botão A da BitDogLab** e, segurando, reconecte o USB (ou
   resete a placa). O pixel superior-esquerdo acende **vermelho**, o OLED
   mostra o cachorrinho animado (`firmware/manutencao.bdv`, gravado na
   placa pelo `bitdoglab-flash`; sem ele, o texto "MODO MANUTENCAO") e o
   listener não inicia — a placa fica livre no REPL para o Thonny/mpremote.
   A animação roda por `machine.Timer` no próprio firmware, por isso
   continua durante o envio do `main.py` novo e só some no reset.

   Para trocar a animação, converta qualquer gif/vídeo (128x64 fica
   melhor; precisa de `pip install pillow`) e regrave o firmware:

   ```bash
   python -m bitdoglab.video firmware/manutencao.gif firmware/manutencao.bdv --fps 8.33 --dither none
   python -m bitdoglab.flash
   ```

   `--fps` = 1000 ÷ menor duração de quadro do gif (aqui 120 ms); cada
   quadro ocupa 1 KB de RAM na placa, então prefira animações curtas
   (até ~30 quadros). `--dither none` para gifs já em preto e branco;
   `fs` (padrão) para imagens em tons de cinza.

2. Alternativa nuclear: entre em BOOTSEL e regrave o `.uf2` (apaga tudo;
   use `BitDogLab-main/Firmware/clean.uf2` antes, se quiser limpar a flash).
