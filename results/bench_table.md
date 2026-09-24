# Benchmark fase 2 -- 100 labirintos 12x12, fisica realista

IC 95% por bootstrap sobre labirintos (5000 reamostragens). Δ = diferenca PAREADA (mesmos
labirintos reamostrados) contra `pop_real` com a mesma distancia de intruso e a mesma estrategia
de fuga. Falsos = disparos do GF por episodio SEM intrusos; em `sem_reflexo*` o GF roda mas
nao atua (sanidade). Chegou = fracao dos episodios com intrusos que chegaram ao objetivo.

## Configuracao padrao (v7: re sustentada) e ablacoes

| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |
|---|---|---|---|---|---|---|---|---|
| `sem_reflexo` | so o planejador | 100.0% (231/231) | 100.0%–100.0% | +95.3% [+92.8%, +97.6%] | 0.400 (40) | 0.280–0.520 | +0.27 [+0.12, +0.41] | 100% |
| `agregado` | LIF agregado (1 LC4, 1 LPLC2) | 6.6% (25/377) | 3.5%–10.2% | +1.9% [+0.3%, +3.9%] | 0.510 (51) | 0.350–0.690 | +0.38 [+0.20, +0.57] | 99% |
| `pop_real` | neuronio a neuronio, pesos reais | 4.7% (18/382) | 2.4%–7.2% | — | 0.130 (13) | 0.060–0.220 | — | 99% |
| `pop_sintetico` | neuronio a neuronio, pesos SINTETICOS | 5.0% (19/377) | 2.6%–7.9% | +0.3% [-0.8%, +1.5%] | 0.050 (5) | 0.010–0.100 | -0.08 [-0.16, +0.00] | 98% |
| `pop_sem_eferente` | ablacao: sem copia eferente | 36.4% (75/206) | 24.4%–49.0% | +31.7% [+19.5%, +44.6%] | 69.640 (6964) | 67.530–71.680 | +69.51 [+67.42, +71.54] | 0% |
| `pop_sem_sustento` | ablacao: sem fuga sustentada | 18.0% (67/373) | 13.5%–22.8% | +13.3% [+8.9%, +17.9%] | 0.130 (13) | 0.060–0.220 | +0.00 [+0.00, +0.00] | 99% |
| `agregado_sem_eferente` | ablacao: agregado sem copia eferente | 2.4% (9/371) | 0.8%–4.6% | -2.3% [-4.7%, -0.0%] | 43.110 (4311) | 40.330–45.710 | +42.98 [+40.15, +45.58] | 19% |

## Fuga planejada (v6, `smart=True`) -- Δ contra `pop_real_fp`; a linha `pop_real_fp` compara com `pop_real`

| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |
|---|---|---|---|---|---|---|---|---|
| `agregado_fp` | agregado, fuga planejada | 16.4% (62/378) | 12.6%–20.3% | -1.1% [-5.2%, +3.1%] | 0.580 (58) | 0.380–0.820 | +0.39 [+0.14, +0.65] | 99% |
| `pop_real_fp` | pesos reais, fuga planejada | 17.5% (65/372) | 13.4%–21.9% | +12.8% [+9.1%, +16.8%] | 0.190 (19) | 0.080–0.330 | +0.06 [+0.00, +0.14] | 99% |
| `pop_sintetico_fp` | pesos sinteticos, fuga planejada | 21.8% (81/372) | 16.9%–26.7% | +4.3% [+1.5%, +7.3%] | 0.100 (10) | 0.020–0.200 | -0.09 [-0.20, +0.01] | 99% |
| `pop_sem_eferente_fp` | fuga planejada, sem copia eferente | 37.6% (74/197) | 25.4%–50.0% | +20.1% [+7.5%, +32.9%] | 67.440 (6744) | 64.850–70.170 | +67.25 [+64.67, +69.98] | 0% |
| `pop_sem_sustento_fp` | fuga planejada, sem fuga sustentada | 17.4% (64/368) | 13.4%–21.6% | -0.1% [-3.2%, +3.0%] | 0.190 (19) | 0.080–0.330 | +0.00 [+0.00, +0.00] | 99% |
| `agregado_sem_eferente_fp` | agregado, fuga planejada, sem copia eferente | 3.8% (13/344) | 1.7%–6.2% | -13.7% [-18.4%, -9.0%] | 24.600 (2460) | 22.650–26.550 | +24.41 [+22.45, +26.37] | 31% |

## Distancia percorrida pelo intruso (2 e 4 m; 3 m nas secoes acima)

| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |
|---|---|---|---|---|---|---|---|---|
| `sem_reflexo_2m` | so o planejador, intruso 2 m | 100.0% (238/238) | 100.0%–100.0% | +100.0% [+100.0%, +100.0%] | 0.400 (40) | 0.280–0.520 | +0.27 [+0.12, +0.41] | 100% |
| `agregado_2m` | agregado, intruso 2 m | 0.0% (0/378) | 0.0%–0.0% | +0.0% [+0.0%, +0.0%] | 0.510 (51) | 0.350–0.690 | +0.38 [+0.20, +0.57] | 100% |
| `pop_real_2m` | pesos reais, intruso 2 m | 0.0% (0/384) | 0.0%–0.0% | — | 0.130 (13) | 0.060–0.220 | — | 100% |
| `agregado_fp_2m` | agregado, fuga planejada, intruso 2 m | 0.3% (1/377) | 0.0%–0.8% | -2.1% [-3.9%, -0.8%] | 0.580 (58) | 0.380–0.820 | +0.39 [+0.14, +0.65] | 99% |
| `pop_real_fp_2m` | pesos reais, fuga planejada, intruso 2 m | 2.4% (9/376) | 0.8%–4.2% | +2.4% [+0.8%, +4.2%] | 0.190 (19) | 0.080–0.330 | +0.06 [+0.00, +0.14] | 100% |
| `sem_reflexo_4m` | so o planejador, intruso 4 m | 100.0% (222/222) | 100.0%–100.0% | +79.8% [+75.4%, +83.9%] | 0.400 (40) | 0.280–0.520 | +0.27 [+0.12, +0.41] | 100% |
| `agregado_4m` | agregado, intruso 4 m | 19.1% (71/372) | 14.7%–23.6% | -1.1% [-4.1%, +1.8%] | 0.510 (51) | 0.350–0.690 | +0.38 [+0.20, +0.57] | 99% |
| `pop_real_4m` | pesos reais, intruso 4 m | 20.2% (76/376) | 16.1%–24.6% | — | 0.130 (13) | 0.060–0.220 | — | 99% |
| `agregado_fp_4m` | agregado, fuga planejada, intruso 4 m | 16.7% (61/366) | 12.6%–20.9% | -3.8% [-7.9%, +0.2%] | 0.580 (58) | 0.380–0.820 | +0.39 [+0.14, +0.65] | 99% |
| `pop_real_fp_4m` | pesos reais, fuga planejada, intruso 4 m | 20.4% (74/362) | 16.4%–24.7% | +0.2% [-5.1%, +5.5%] | 0.190 (19) | 0.080–0.330 | +0.06 [+0.00, +0.14] | 100% |

