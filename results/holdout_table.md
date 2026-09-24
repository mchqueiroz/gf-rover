# Validacao em labirintos NOVOS (seeds 100-199) -- 100 labirintos 12x12, fisica realista

IC 95% por bootstrap sobre labirintos (5000 reamostragens). Δ = diferenca PAREADA (mesmos
labirintos reamostrados) contra `pop_real` com a mesma distancia de intruso e a mesma estrategia
de fuga. Falsos = disparos do GF por episodio SEM intrusos; em `sem_reflexo*` o GF roda mas
nao atua (sanidade). Chegou = fracao dos episodios com intrusos que chegaram ao objetivo.

## Configuracao padrao (v7: re sustentada) e ablacoes

| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |
|---|---|---|---|---|---|---|---|---|
| `agregado` | LIF agregado (1 LC4, 1 LPLC2) | 6.1% (23/377) | 3.2%–9.3% | +0.2% [-1.3%, +1.8%] | 0.590 (59) | 0.410–0.790 | +0.49 [+0.29, +0.71] | 99% |
| `pop_real` | neuronio a neuronio, pesos reais | 5.9% (22/374) | 2.7%–9.4% | — | 0.100 (10) | 0.030–0.180 | — | 100% |
| `pop_sem_sustento` | ablacao: sem fuga sustentada | 12.6% (46/366) | 9.3%–16.0% | +6.7% [+2.9%, +10.5%] | 0.100 (10) | 0.030–0.180 | +0.00 [+0.00, +0.00] | 97% |

## Fuga planejada (v6, `smart=True`) -- Δ contra `pop_real_fp`; a linha `pop_real_fp` compara com `pop_real`

| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |
|---|---|---|---|---|---|---|---|---|
| `pop_real_fp` | pesos reais, fuga planejada | 13.6% (49/360) | 9.9%–17.6% | +7.7% [+4.1%, +11.4%] | 0.160 (16) | 0.060–0.290 | +0.06 [+0.00, +0.15] | 100% |

