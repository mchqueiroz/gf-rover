# GF Rover — o reflexo de fuga da mosca pilotando um robô

![testes](../../actions/workflows/tests.yml/badge.svg)

Um rover que desvia de obstáculos inesperados usando o **circuito Giant Fiber** da
*Drosophila*: o reflexo que faz a mosca saltar e voar quando algo se aproxima rápido
demais. **Não há rede treinada.** O comportamento sai das conexões reais entre neurônios,
medidas por microscopia eletrônica (connectoma *hemibrain* e *MANC*, via neuPrint).

![cérebro da mosca ao vivo](cerebro_mosca_ao_vivo.gif)

## A ideia

```
câmera / laser ──► LC4 (71 neurônios: velocidade de aproximação) ─┐
                   LPLC2 (85 neurônios: tamanho angular)  ─────────┴─► Giant Fiber ─► TTMn (salto = ré imediata)
                                                                              └──────► PSI ─► DLMn (voo = fuga)
```

- Cada LC4 e cada LPLC2 é um neurônio LIF próprio, com o **número real de sinapses** até
  o GF (2.283 sinapses de LC4, 1.471 de LPLC2) e um campo receptivo tirado da posição do
  dendrito na lóbula. Do GF para baixo, as contagens vêm do MANC (GF→TTMn 285, GF→PSI 156).
- **Arquitetura em camadas (subsunção):** um planejador (BFS + pure pursuit) navega o
  labirinto; o reflexo só assume diante do que o planejador não previu (intrusos).
- **Cópia eferente:** o rover desconta da expansão visual o que ele mesmo causa ao andar
  (v·cos φ / d). Sem isso, toda parede parece um predador.

## Resultados (fase 2)

100 labirintos procedurais 12×12, física com inércia de atuador, ruído de sensor e jitter
de tempo. Cada labirinto roda duas vezes: **com intrusos** (mede colisões) e **sem
intrusos** (mede disparos falsos do reflexo). Intervalos de confiança de 95% por
bootstrap sobre *labirintos*, com diferenças pareadas. Tabela completa:
[`results/bench_table.md`](results/bench_table.md).

![ablações](results/bench_ablacoes.png)

| configuração | colisões | disparos falsos / episódio | chegou ao objetivo |
|---|---|---|---|
| só o planejador | 100% | — (reflexo não atua) | 100% |
| circuito agregado (1 LC4 + 1 LPLC2) | 16,4% [12,6–20,3] | 0,58 [0,38–0,82] | 99% |
| **neurônio a neurônio, pesos reais** | **17,5% [13,4–21,9]** | **0,19 [0,08–0,33]** | 99% |
| neurônio a neurônio, pesos sintéticos | 21,8% [16,9–26,7] | 0,10 [0,02–0,20] | 99% |
| pesos reais, **sem cópia eferente** | 37,6% [25,4–50,0] | 67,4 | **0%** |
| agregado, **sem cópia eferente** | 3,8% [1,7–6,2] | 24,6 | 31% |
| pesos reais, **ré cega** (sem fuga inteligente) | **4,7% [2,4–7,2]** | 0,13 [0,06–0,22] | 99% |
| pesos reais, ré cega **sem fuga sustentada** | 18,0% [13,5–22,8] | 0,13 [0,06–0,22] | 99% |

O que os números dizem, incluindo o que **não** deu certo:

1. **O reflexo funciona.** Sem ele, o rover bate em 100% dos intrusos; com ele, em ~17%.
2. **Neurônio a neurônio não colide menos que o modelo agregado.** A diferença é
   −1,1 p.p. [−5,2, +3,1]: empate. Uma rodada anterior com só 8 labirintos sugeria
   16% × 22%; com 100 labirintos isso não se sustentou.
3. **A vantagem real do modelo populacional está nos alarmes falsos:** 0,19 contra 0,58
   disparos por episódio (diferença de 0,39 [0,14, 0,65]), ou seja, ~3× menos.
4. **A cópia eferente é indispensável.** Sem ela o modelo populacional dispara ~67 vezes
   por episódio e o rover nunca chega ao objetivo. O agregado sem cópia eferente parece
   ótimo em colisões (3,8%), mas só porque foge o tempo todo (24,6 disparos por episódio,
   chega em 31%). **Uma métrica sozinha engana.**
5. **Pesos reais × sintéticos (mesmos totais, distribuição inventada):** os reais colidem
   menos (+4,3 p.p. [+1,5, +7,3] para os sintéticos), mas disparam um pouco mais. Ressalva:
   o ganho `POP_GAIN` foi calibrado com os pesos reais e não foi recalibrado para os
   sintéticos.
6. **A "fuga inteligente" (padrão atual) é pior que a ré cega.** Recuar pelo padrão motor
   do próprio circuito colide 4,7% contra 17,5% da fuga planejada (−12,8 p.p.
   [−16,8, −9,1]), com os mesmos alarmes falsos, chegando ao objetivo do mesmo jeito (99%)
   e só ~5% mais lento. É o resultado mais importante da fase 2, e ainda falta entender
   *por que* a fuga planejada perde.
7. **O que faz a ré cega funcionar é a fuga sustentada** (o GF re-dispara e estende o
   recuo enquanto a ameaça persiste). Sem ela, a ré cega volta a 18,0%. Com a fuga
   inteligente ligada, a ablação do sustento não muda nada (17,4% × 17,5%), porque a
   rota planejada ignora o comando motor sustentado.

![distância do intruso](results/bench_distancia.png)

Com intrusos que avançam só 2 m, os dois modelos quase zeram as colisões (agregado 0,3%,
populacional 2,4%). A 3 e 4 m eles ficam em 16–20%.

## O que é real e o que é aproximação

| | |
|---|---|
| **Real** (neuPrint, hemibrain v1.2.1 + MANC) | número de neurônios LC4/LPLC2, sinapses de cada um no GF, posição dos dendritos, GF→TTMn, GF→PSI |
| **Aproximação** | retinotopia 1D (a lóbula real é 2D; a câmera só tem azimute útil); neurônios LIF em vez de modelos biofísicos; PSI→DLMn sem contagem sináptica |
| **Calibrado** | `POP_GAIN` e limiares, em 8 labirintos com os pesos reais |
| **Esquemático** | a prévia do cérebro 3D sem `--neurons` desenha neurônios esquemáticos; com `neurons_3d.json`, são os esqueletos reais |

## Como rodar

Núcleo só com a biblioteca padrão do Python (≥ 3.10):

```bash
python3 tests.py                                 # testes de regressão
python3 sim_maze.py                              # simulador 2D + benchmark rápido
python3 live_2d.py                               # rover e cérebro ao vivo (matplotlib)
python3 run_benchmark.py --n 100 --jobs 14       # fase 2 completa (retomável)
python3 run_benchmark.py --analyze               # só refaz tabela e gráficos
python3 brain3d_build.py --neurons neurons_3d.json   # gera brain3d.html (numpy)
```

**ROS 2 Humble + Gazebo Classic 11** (pacote em `ros2_ws/src/gf_rover_sim`):

```bash
cd ros2_ws && colcon build --packages-select gf_rover_sim && source install/setup.zsh
ros2 launch gf_rover_sim maze.launch.py seed:=7 population:=true
```

Argumentos: `seed`, `size`, `reflex`, `charge`, `speed`, `explore` (mapa desconhecido),
`smart`, `brain` (janela do cérebro), `bridge` (rosbridge para o cérebro 3D), `population`.
A raiz do repositório é a fonte da verdade; depois de editar, `./sync_ros_pkg.sh` copia
os módulos para o pacote ROS (o CI confere que estão iguais).

Os scripts `pull_*.py` baixam os dados do neuPrint e precisam de um token em
`NEUPRINT_APPLICATION_CREDENTIALS`.

## Próximos passos

- **Safe RL:** ambiente Gymnasium a partir do simulador; comparar reflexo, agente
  treinado e agente com o reflexo como escudo de segurança.
- Cérebro 3D acendendo neurônio a neurônio (hoje acende por fração de recrutamento).
- Câmera + YOLO no Gazebo, depois o rover físico (LAFVIN + ESP32-CAM, entidade GEAR).
- Problemas conhecidos: trajetória serpenteia nos corredores; poucos intrusos no modo
  exploração.

## Referências

- Card & Dickinson (2008), *Visually mediated motor planning in the escape response of Drosophila*.
- von Reyn et al. (2014), *A spike-timing mechanism for action selection*.
- Ache et al. (2019), *Neural basis for looming size and velocity encoding in the Drosophila giant fiber escape pathway*.
- Scheffer et al. (2020), *A connectome and analysis of the adult Drosophila central brain* (hemibrain).
- Takemura et al. (2024), *A connectome of the male Drosophila ventral nerve cord* (MANC).

---
Michael Q. Cardoso — Ciência da Computação, UFSCar Sorocaba · GEAR
