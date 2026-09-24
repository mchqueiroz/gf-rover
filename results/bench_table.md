# Benchmark fase 2 -- 100 labirintos 12x12, fisica realista

IC 95% por bootstrap sobre labirintos (5000 reamostragens). Diferencas (Δ) pareadas vs `pop_real`
na MESMA distancia de intruso (as linhas de 2 m e 4 m comparam com `pop_real_2m`/`pop_real_4m`).
Falsos = disparos do GF por episodio SEM intrusos. Em `sem_reflexo*` o GF roda mas nao atua
(sanidade). Chegou = fracao dos episodios com intrusos em que o rover chegou ao objetivo.

| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |
|---|---|---|---|---|---|---|---|---|
| `sem_reflexo` | so o planejador | 100.0% (231/231) | 100.0%–100.0% | +82.5% [+78.1%, +86.6%] | 0.400 (40) | 0.280–0.520 | +0.21 [+0.03, +0.38] | 100% |
| `agregado` | LIF agregado (1 LC4, 1 LPLC2) | 16.4% (62/378) | 12.6%–20.3% | -1.1% [-5.2%, +3.1%] | 0.580 (58) | 0.380–0.820 | +0.39 [+0.14, +0.65] | 99% |
| `pop_real` | neuronio a neuronio, pesos reais | 17.5% (65/372) | 13.4%–21.9% | — | 0.190 (19) | 0.080–0.330 | — | 99% |
| `pop_sintetico` | neuronio a neuronio, pesos SINTETICOS | 21.8% (81/372) | 16.9%–26.7% | +4.3% [+1.5%, +7.3%] | 0.100 (10) | 0.020–0.200 | -0.09 [-0.20, +0.01] | 99% |
| `pop_sem_eferente` | ablacao: sem copia eferente | 37.6% (74/197) | 25.4%–50.0% | +20.1% [+7.5%, +32.9%] | 67.440 (6744) | 64.850–70.170 | +67.25 [+64.67, +69.98] | 0% |
| `pop_sem_sustento` | ablacao: sem fuga sustentada | 17.4% (64/368) | 13.4%–21.6% | -0.1% [-3.2%, +3.0%] | 0.190 (19) | 0.080–0.330 | +0.00 [+0.00, +0.00] | 99% |
| `agregado_sem_eferente` | ablacao: agregado sem copia eferente | 3.8% (13/344) | 1.7%–6.2% | -13.7% [-18.4%, -9.0%] | 24.600 (2460) | 22.650–26.550 | +24.41 [+22.45, +26.37] | 31% |
| `pop_re_cega` | re cega (sem fuga inteligente) | 4.7% (18/382) | 2.4%–7.2% | -12.8% [-16.8%, -9.1%] | 0.130 (13) | 0.060–0.220 | -0.06 [-0.14, +0.00] | 99% |
| `pop_re_cega_sem_sustento` | ablacao: re cega e sem fuga sustentada | 18.0% (67/373) | 13.5%–22.8% | +0.5% [-5.5%, +6.5%] | 0.130 (13) | 0.060–0.220 | -0.06 [-0.14, +0.00] | 99% |
| `sem_reflexo_2m` | so o planejador, intruso 2 m | 100.0% (238/238) | 100.0%–100.0% | +97.6% [+95.8%, +99.2%] | 0.400 (40) | 0.280–0.520 | +0.21 [+0.03, +0.38] | 100% |
| `agregado_2m` | agregado, intruso 2 m | 0.3% (1/377) | 0.0%–0.8% | -2.1% [-3.9%, -0.8%] | 0.580 (58) | 0.380–0.820 | +0.39 [+0.14, +0.65] | 99% |
| `pop_real_2m` | pesos reais, intruso 2 m | 2.4% (9/376) | 0.8%–4.2% | — | 0.190 (19) | 0.080–0.330 | — | 100% |
| `sem_reflexo_4m` | so o planejador, intruso 4 m | 100.0% (222/222) | 100.0%–100.0% | +79.6% [+75.3%, +83.6%] | 0.400 (40) | 0.280–0.520 | +0.21 [+0.03, +0.38] | 100% |
| `agregado_4m` | agregado, intruso 4 m | 16.7% (61/366) | 12.6%–20.9% | -3.8% [-7.9%, +0.2%] | 0.580 (58) | 0.380–0.820 | +0.39 [+0.14, +0.65] | 99% |
| `pop_real_4m` | pesos reais, intruso 4 m | 20.4% (74/362) | 16.4%–24.7% | — | 0.190 (19) | 0.080–0.330 | — | 100% |
