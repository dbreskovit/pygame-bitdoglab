# Medições do TCC

As bancadas desta pasta geram os números da metodologia do TCC e
gravam CSVs em `bench/resultados/`:

| Script | O que mede | Precisa da placa |
|---|---|---|
| `python bench/latencia.py` | latência de ping, de saída (matriz e buzzer) e de entrada (botão e joystick), 200 repetições cada, com média, mediana, desvio, mínimo, máximo e p95 | sim |
| `python bench/estabilidade.py` | 1 hora conectada: uma vez por segundo acende um LED e espera a confirmação da placa; por minuto, pedidos respondidos, tempo médio e máximo de resposta, mensagens perdidas e reconexões | sim |
| `python bench/laco.py` | custo da biblioteca no laço do jogo: tempo de cada chamada da API (2000 vezes) e tempo de quadro de um laço Pygame a 60 fps, 60 s sem e 60 s com a biblioteca | sim |
| `python bench/robustez.py` | seis cenários de falha (porta inexistente/ocupada, saturação, mensagens inválidas, timeout, encerramento abrupto, cabo removido) | sim; o do cabo é manual |
| `python bench/complexidade.py` | linhas de código, funções, chamadas, linhas de comunicação e etapas de configuração do mesmo jogo com e sem a biblioteca ([PoC/teste_comparacao/](../PoC/teste_comparacao/)) | não |

Antes das bancadas, confira se a placa e o firmware estão respondendo (seção
"Conferindo" de [docs/FLASHING.md](../docs/FLASHING.md)).

Não toque na placa durante as bancadas de latência e de estabilidade: na
latência, as entradas são geradas pelo próprio firmware (comando `SIM_INPUT`).

Para comparar placas, passe `--porta` e mude a pasta de saída com a
variável `BENCH_RESULTADOS`, assim os CSVs do artigo não são sobrescritos.
As duas placas podem rodar ao mesmo tempo, cada uma no seu terminal. A
exceção é o `laco.py`: rode uma placa por vez, porque dois laços Pygame
juntos disputariam o processador e distorceriam o tempo de quadro.

```bash
BENCH_RESULTADOS=bench/resultados/comparacao/pico_COM5    python bench/estabilidade.py --porta COM5
BENCH_RESULTADOS=bench/resultados/comparacao/pico_w_COM19 python bench/estabilidade.py --porta COM19
```

Os resultados do TCC estão em `bench/resultados/comparacao/`: uma placa
com Raspberry Pi Pico (`pico_COM5`) e outra com Pico W (`pico_w_COM19`),
medidas ao mesmo tempo. A estabilidade mostra no terminal, a cada minuto,
quanto falta; Ctrl+C encerra antes e salva o que já foi medido.
