# GF Rover — o reflexo de fuga da mosca pilotando um robô

[![testes](https://github.com/mchqueiroz/gf-rover/actions/workflows/tests.yml/badge.svg)](https://github.com/mchqueiroz/gf-rover/actions/workflows/tests.yml)
[![licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![cérebro 3D](https://img.shields.io/badge/c%C3%A9rebro%203D-abrir%20no%20navegador-orange.svg)](https://mchqueiroz.github.io/gf-rover/)

Um rover que desvia de obstáculos inesperados usando o **circuito Giant Fiber** da
*Drosophila*: o reflexo que faz a mosca saltar e voar quando algo se aproxima rápido
demais. **Não há rede treinada.** O comportamento sai das conexões reais entre neurônios,
medidas por microscopia eletrônica (conectomas *hemibrain* e *MANC*, via neuPrint).

![rover no labirinto e o circuito da mosca disparando](docs/img/cerebro_mosca_ao_vivo.gif)

**[Abrir o cérebro 3D no navegador →](https://mchqueiroz.github.io/gf-rover/)** (157 neurônios
com morfologia real dentro da malha do cérebro da mosca, acendendo num episódio gravado)

## A ideia

```
laser / câmera ─► LC4   (71 neurônios, velocidade de aproximação) ─┐
                  LPLC2 (85 neurônios, tamanho angular)  ───────────┴─► Giant Fiber ─┬─► TTMn  salto = ré imediata
                                                                                     └─► PSI ─► DLMn  voo = ré sustentada
```

- Cada LC4 e cada LPLC2 é um neurônio LIF próprio, com o **número real de sinapses** até
  o GF (2.283 sinapses de LC4, 1.471 de LPLC2) e um campo receptivo tirado da posição do
  dendrito na lóbula. Do GF para baixo, as contagens vêm do MANC (GF→TTMn 285, GF→PSI 156).
- **Arquitetura em camadas (subsunção):** um planejador (BFS + pure pursuit) navega o
  labirinto; o reflexo só assume diante do que o planejador não previu (intrusos).
- **Cópia eferente:** o rover desconta da expansão visual o que ele mesmo causa ao andar
  (v·cos φ / d, por setor do campo visual). Sem isso, toda parede parece um predador.
- **Fuga:** o padrão motor do próprio circuito — salto (ré brusca) e voo (ré), prolongado
  enquanto o GF volta a disparar, isto é, enquanto a ameaça persiste.

## Resultados

Labirintos procedurais 12×12 com física realista (inércia dos motores, ruído no sensor,
jitter no passo de tempo). Cada labirinto roda duas vezes: **com intrusos** (mede colisões)
e **sem intrusos** (mede disparos falsos do reflexo, porque uma métrica sozinha engana).
Intervalos de confiança de 95% por bootstrap sobre *labirintos*; as diferenças (Δ) são
pareadas, nos mesmos labirintos. 4.600 episódios no conjunto principal (labirintos 0–99)
e 800 na validação (labirintos 100–199). Tabelas completas:
[`results/bench_table.md`](results/bench_table.md) e [`results/holdout_table.md`](results/holdout_table.md).

![ablações](results/bench_ablacoes.png)

| configuração (intruso avança 3 m) | colisões | disparos falsos / episódio | chegou |
|---|---|---|---|
| só o planejador, sem reflexo | 100% | — | 100% |
| circuito agregado (1 LC4 + 1 LPLC2) | 6,6% [3,5–10,2] | 0,51 [0,35–0,69] | 99% |
| **neurônio a neurônio, pesos reais** | **4,7% [2,4–7,2]** | **0,13 [0,06–0,22]** | 99% |
| neurônio a neurônio, pesos sintéticos | 5,0% [2,6–7,9] | 0,05 [0,01–0,10] | 98% |
| ablação: sem voo sustentado | 18,0% [13,5–22,8] | 0,13 | 99% |
| ablação: sem cópia eferente | 36,4% [24,4–49,0] | 69,6 | **0%** |
| ablação: agregado sem cópia eferente | 2,4% [0,8–4,6] | 43,1 | 19% |
| fuga planejada (v6, `smart=True`) | 17,5% [13,4–21,9] | 0,19 [0,08–0,33] | 99% |

### O que os números dizem (incluindo o que não deu certo)

1. **O reflexo funciona.** Sem ele, o rover bate em 100% dos intrusos; com ele, em ~5%.
2. **O padrão motor do circuito vence a fuga que eu planejei.** A versão anterior (v6)
   recuava por uma rota até a ramificação lateral mais próxima: 17,5% de colisões. Deixar o
   próprio circuito comandar uma ré reta e sustentada: 4,7%. O diagnóstico quadro a quadro
   ([`diagnose_flee.py`](diagnose_flee.py)) mostra por quê: o GF dispara com o intruso a
   menos de 1 m, e qualquer manobra para virar custa o tempo que não existe. **Confirmado em
   100 labirintos novos**: 5,9% × 13,6% (Δ 7,7 p.p. [4,1, 11,4]).
3. **O voo sustentado é essencial.** Sem ele, a ré sustentada volta a 18% (validação:
   Δ +6,7 p.p. [2,9, 10,5]). Ressalva honesta: prolongar o voo enquanto o GF re-dispara é
   uma **extensão de engenharia**, não um mecanismo descrito na mosca.
4. **Neurônio a neurônio não colide menos que o modelo agregado.** Nos labirintos 0–99 houve
   uma vantagem pequena (Δ 1,9 p.p. [0,3, 3,9]), mas **ela não se repetiu na validação**
   (5,9% × 6,1%, Δ 0,2 [−1,3, 1,8]). Conclusão: empate.
5. **A vantagem real do modelo populacional são os alarmes falsos:** ~4 a 6× menos disparos
   sem ameaça nenhuma (validação: 0,10 × 0,59, Δ 0,49 [0,29, 0,71]).
6. **A cópia eferente é indispensável.** Sem ela o modelo populacional dispara ~70 vezes por
   episódio e o rover nunca chega. O agregado sem cópia eferente *parece* ótimo em colisões
   (2,4%), mas só porque foge o tempo todo (43 disparos por episódio, chega em 19%).
7. **Pesos reais × sintéticos** (mesmo total de sinapses, distribuição inventada): empate em
   colisões (Δ 0,3 p.p. [−0,8, 1,5]); os sintéticos disparam um pouco menos em falso. Ou seja,
   **não há evidência aqui de que a distribuição real neurônio a neurônio importe** — o que
   importa são os totais e a arquitetura. Ressalva: o ganho `POP_GAIN` foi calibrado com os
   pesos reais e não foi recalibrado para os sintéticos.

![distância do intruso](results/bench_distancia.png)

8. **Intrusos longos ainda vencem.** Se o intruso avança só 2 m, as colisões zeram (0 em
   384). Com 4 m, todas as estratégias ficam em ~20%. O diagnóstico mostra o motivo: o rover
   recua, **bate na parede de trás e fica encurralado**. Tentei desviar para a lateral só
   quando encurralado: piorou de 4% para 31%. Girar sob ataque sempre perdeu. Este é o
   principal problema em aberto.

## O que é real e o que é aproximação

| | |
|---|---|
| **Real** (neuPrint: hemibrain v1.2.1 + MANC) | nº de neurônios LC4/LPLC2, sinapses de cada um no GF, posição dos dendritos, GF→TTMn, GF→PSI |
| **Aproximação** | retinotopia 1D (a lóbula real é 2D; o sensor só tem azimute útil); neurônios LIF em vez de modelos biofísicos; PSI→DLMn sem contagem sináptica |
| **Engenharia** | cópia eferente, voo sustentado enquanto o GF re-dispara, planejador em camadas |
| **Calibrado** | `POP_GAIN` e limiares, em 8 labirintos com os pesos reais (o script de calibração se perdeu; possivelmente sobrepostos ao conjunto principal — por isso a validação em labirintos 100–199) |
| **Simulado** | tudo acima roda em simulação 2D e no Gazebo; o rover físico ainda não foi testado |

## Como rodar

Núcleo só com a biblioteca padrão do Python (≥ 3.10):

```bash
python3 tests.py                                     # 17 testes de regressão
python3 live_2d.py                                   # rover + cérebro ao vivo (matplotlib)
python3 sim_maze.py                                  # benchmark rápido reflexo ON × OFF
python3 run_benchmark.py --n 100 --jobs 14           # benchmark completo (retomável)
python3 run_benchmark.py --holdout                   # validação em labirintos novos
python3 run_benchmark.py --analyze                   # só refaz tabelas e gráficos
python3 diagnose_flee.py --n 40 --verbose 2          # por que uma fuga colide, quadro a quadro
python3 brain3d_build.py --neurons neurons_3d.json   # gera o cérebro 3D (numpy)
```

**ROS 2 Humble + Gazebo Classic 11** (pacote em [`ros2_ws/src/gf_rover_sim`](ros2_ws/src/gf_rover_sim)):

```bash
cd ros2_ws && colcon build --packages-select gf_rover_sim && source install/setup.zsh
ros2 launch gf_rover_sim maze.launch.py seed:=7 population:=true
```

Argumentos: `seed`, `size`, `reflex`, `charge`, `speed`, `explore` (mapa desconhecido),
`smart` (fuga planejada da v6), `brain` (janela do cérebro), `bridge` (rosbridge para o
cérebro 3D ao vivo), `population`. A raiz do repositório é a fonte da verdade:
`./sync_ros_pkg.sh` copia os módulos para o pacote ROS, e o CI confere que estão iguais.

## Estrutura

| | |
|---|---|
| `connectome_sim.py`, `population_sim.py` | circuito agregado e neurônio a neurônio |
| `layered_controller.py`, `planner.py` | navegação em camadas + reflexo (o mesmo código no 2D e no ROS) |
| `sim_maze.py`, `maze.py`, `intruders.py` | simulador 2D, gerador de labirintos, intrusos |
| `run_benchmark.py`, `diagnose_flee.py` | benchmark estatístico e diagnóstico |
| `brain_view.py`, `live_2d.py`, `brain3d_*` | visualizações 2D e 3D |
| `pull_*.py` | baixam os dados do neuPrint (token em `NEUPRINT_APPLICATION_CREDENTIALS`) |
| `rover_bridge.py` | ponte TCP para o rover físico (LAFVIN + ESP32-CAM), `dry_run` por padrão |
| `docs/` | página do cérebro 3D (GitHub Pages), imagens e resultados de versões antigas |

## Próximos passos

- **Encurralamento** com intrusos longos (item 8).
- **Safe RL:** ambiente Gymnasium a partir do simulador; comparar o reflexo, um agente
  treinado e um agente com o reflexo como escudo de segurança.
- Cérebro 3D acendendo neurônio a neurônio (hoje acende por fração de recrutamento).
- Câmera + YOLO no Gazebo; depois o rover físico da GEAR.

## Dados e créditos

O código está sob a [licença MIT](LICENSE). Os dados de conectoma são derivados de
terceiros e seguem as licenças das fontes — cite-as se reutilizar:

- **hemibrain v1.2.1** (Janelia/FlyEM, CC BY 4.0) — Scheffer et al. (2020), *A connectome and analysis of the adult Drosophila central brain*, eLife.
- **MANC** (Janelia/FlyEM, CC BY 4.0) — Takemura et al. (2024), *A connectome of the male Drosophila ventral nerve cord*, eLife.
- Malhas do cérebro em `assets/`: FlyWire (cérebro inteiro) e o template JRCFIB2018F (natverse/flybrains).
- Consultas via [neuPrint](https://neuprint.janelia.org) e `neuprint-python`.

Referências do circuito: Card & Dickinson (2008), *Visually mediated motor planning in the
escape response of Drosophila*; von Reyn et al. (2014), *A spike-timing mechanism for action
selection*; Ache et al. (2019), *Neural basis for looming size and velocity encoding in the
Drosophila giant fiber escape pathway*; Brooks (1986), *A robust layered control system for
a mobile robot*.

---
Michael Queiroz — Ciência da Computação, UFSCar Sorocaba · fundador da GEAR
