"""
Fase 2 -- benchmark estatistico com ablacoes.

Cada configuracao roda nos MESMOS labirintos (seeds 0..N-1), com fisica realista
(ACTUATOR_TAU=0.3, RANGE_NOISE=0.01, DT_JITTER=0.2). Por labirinto sao 2 episodios:
  - com intrusos: colisoes / intrusos  -> taxa de colisao
  - sem intrusos: disparos do GF       -> disparos falsos (paredes, giros, ruido)

Intervalos de confianca: bootstrap por LABIRINTO (reamostra seeds, nao intrusos --
intrusos do mesmo labirinto nao sao independentes). Comparacoes com a referencia sao
PAREADAS: o mesmo conjunto reamostrado de seeds entra nos dois lados da diferenca.

Uso:
  python3 run_benchmark.py --n 100 --jobs 14      # roda (retomavel) e analisa
  python3 run_benchmark.py --analyze              # so refaz tabelas e graficos
Saidas em results/: bench_raw.csv, bench_table.md, bench_*.png
"""

import argparse
import csv
import os
import random
import time
from multiprocessing import Pool

OUT = "results"
RAW = os.path.join(OUT, "bench_raw.csv")
REF = "pop_real"
PHYS = dict(ACTUATOR_TAU=0.3, RANGE_NOISE=0.01, DT_JITTER=0.2)

# nome -> (kwargs de run_episode, CHARGE_M do intruso, descricao)
CONFIGS = {
    "sem_reflexo":      (dict(reflex_enabled=False), 3.0, "so o planejador"),
    "agregado":         (dict(), 3.0, "LIF agregado (1 LC4, 1 LPLC2)"),
    "pop_real":         (dict(population="real"), 3.0, "neuronio a neuronio, pesos reais"),
    "pop_sintetico":    (dict(population="synthetic"), 3.0, "neuronio a neuronio, pesos SINTETICOS"),
    "pop_sem_eferente": (dict(population="real", efference=False), 3.0, "ablacao: sem copia eferente"),
    "pop_sem_sustento": (dict(population="real", sustain=False), 3.0, "ablacao: sem fuga sustentada"),
    "agregado_sem_eferente": (dict(efference=False), 3.0, "ablacao: agregado sem copia eferente"),
    # com fuga inteligente o sustento nao age (a rota de fuga ignora retreat_sustained);
    # so com re cega a ablacao do sustento mede alguma coisa
    "pop_re_cega":      (dict(population="real", smart=False), 3.0, "re cega (sem fuga inteligente)"),
    "pop_re_cega_sem_sustento": (dict(population="real", smart=False, sustain=False), 3.0,
                                 "ablacao: re cega e sem fuga sustentada"),
}
for m in (2.0, 4.0):
    CONFIGS[f"sem_reflexo_{m:.0f}m"] = (dict(reflex_enabled=False), m, f"so o planejador, intruso {m:.0f} m")
    CONFIGS[f"agregado_{m:.0f}m"] = (dict(), m, f"agregado, intruso {m:.0f} m")
    CONFIGS[f"pop_real_{m:.0f}m"] = (dict(population="real"), m, f"pesos reais, intruso {m:.0f} m")

FIELDS = ["config", "seed", "intruders_on", "reached", "time", "intruders", "collisions",
          "gf_triggers", "false_triggers", "smart_flees"]


def _init():
    import sim_maze
    for k, v in PHYS.items():
        setattr(sim_maze, k, v)


def _job(task):
    import sim_maze
    cfg, seed, with_int = task
    kw, charge, _ = CONFIGS[cfg]
    sim_maze.CHARGE_M = charge
    r = sim_maze.run_episode(seed, intruders=with_int, **kw)
    return {"config": cfg, "seed": seed, "intruders_on": int(with_int), **{k: r[k] for k in FIELDS[3:]}}


def _done():
    if not os.path.exists(RAW):
        return set()
    with open(RAW) as f:
        return {(r["config"], int(r["seed"]), bool(int(r["intruders_on"]))) for r in csv.DictReader(f)}


def run(n, jobs, configs):
    os.makedirs(OUT, exist_ok=True)
    done = _done()
    tasks = [(c, s, w) for c in configs for s in range(n) for w in (True, False)
             if (c, s, w) not in done]
    # sem intrusos, reflexo desligado nao tem o que medir alem do GF (ainda conta: sanidade)
    print(f"{len(tasks)} episodios a rodar ({len(done)} ja feitos)", flush=True)
    new = not os.path.exists(RAW)
    t0 = time.time()
    with open(RAW, "a", newline="") as f, Pool(jobs, initializer=_init) as pool:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        for i, row in enumerate(pool.imap_unordered(_job, tasks), 1):
            w.writerow(row)
            f.flush()
            if i % 50 == 0 or i == len(tasks):
                el = time.time() - t0
                print(f"  {i}/{len(tasks)}  {el/60:.1f} min  (faltam ~{el/i*(len(tasks)-i)/60:.0f} min)", flush=True)


# --- estatistica ----------------------------------------------------------------
def load():
    data = {}
    with open(RAW) as f:
        for r in csv.DictReader(f):
            d = data.setdefault(r["config"], {})
            e = d.setdefault(int(r["seed"]), {})
            e["on" if int(r["intruders_on"]) else "off"] = {k: float(r[k] == "True" if r[k] in ("True", "False") else r[k]) for k in FIELDS[3:]}
    # so seeds completas (com e sem intrusos)
    return {c: {s: e for s, e in d.items() if len(e) == 2} for c, d in data.items()}


def metrics(d, seeds):
    I = sum(d[s]["on"]["intruders"] for s in seeds)
    C = sum(d[s]["on"]["collisions"] for s in seeds)
    return {"col": C / I if I else float("nan"),
            "false": sum(d[s]["off"]["gf_triggers"] for s in seeds) / len(seeds),
            "reach": sum(d[s]["on"]["reached"] for s in seeds) / len(seeds),
            "I": I, "C": C, "F": sum(d[s]["off"]["gf_triggers"] for s in seeds)}


def pct(xs, q):
    xs = sorted(x for x in xs if x == x)
    return xs[min(len(xs) - 1, max(0, int(round(q * (len(xs) - 1)))))]


def ref_of(c, data):
    """Referencia pareada: pop_real na MESMA distancia de intruso (2/3/4 m)."""
    for m in ("2m", "4m"):
        if c.endswith("_" + m) and f"{REF}_{m}" in data:
            return f"{REF}_{m}"
    return REF


def bootstrap(data, B=5000, seed=0):
    rng = random.Random(seed)
    common = sorted(set.intersection(*(set(d) for d in data.values())))
    n = len(common)
    point = {c: metrics(d, common) for c, d in data.items()}
    boot = {c: {"col": [], "false": [], "dcol": [], "dfalse": []} for c in data}
    for _ in range(B):
        ss = [common[rng.randrange(n)] for _ in range(n)]
        refs = {r: metrics(data[r], ss) for r in {ref_of(c, data) for c in data} if r in data}
        for c, d in data.items():
            m = metrics(d, ss)
            boot[c]["col"].append(m["col"])
            boot[c]["false"].append(m["false"])
            ref = refs.get(ref_of(c, data))
            if ref and c != ref_of(c, data):
                boot[c]["dcol"].append(m["col"] - ref["col"])
                boot[c]["dfalse"].append(m["false"] - ref["false"])
    ci = {c: {k: (pct(v, 0.025), pct(v, 0.975)) for k, v in b.items() if v} for c, b in boot.items()}
    return common, point, ci


def analyze():
    data = load()
    common, point, ci = bootstrap(data)
    order = [c for c in CONFIGS if c in data]
    L = [f"# Benchmark fase 2 -- {len(common)} labirintos 12x12, fisica realista\n",
         f"IC 95% por bootstrap sobre labirintos (5000 reamostragens). Diferencas (Δ) pareadas vs `{REF}`",
         "na MESMA distancia de intruso (as linhas de 2 m e 4 m comparam com `pop_real_2m`/`pop_real_4m`).",
         "Falsos = disparos do GF por episodio SEM intrusos. Em `sem_reflexo*` o GF roda mas nao atua",
         "(sanidade). Chegou = fracao dos episodios com intrusos em que o rover chegou ao objetivo.\n",
         "| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |",
         "|---|---|---|---|---|---|---|---|---|"]
    for c in order:
        p, k = point[c], ci[c]
        r = ref_of(c, point)
        dc = (f"{p['col'] - point[r]['col']:+.1%} [{k['dcol'][0]:+.1%}, {k['dcol'][1]:+.1%}]"
              if c != r and r in point else "—")
        df = (f"{p['false'] - point[r]['false']:+.2f} [{k['dfalse'][0]:+.2f}, {k['dfalse'][1]:+.2f}]"
              if c != r and r in point else "—")
        L.append(f"| `{c}` | {CONFIGS[c][2]} | {p['col']:.1%} ({p['C']:.0f}/{p['I']:.0f}) | "
                 f"{k['col'][0]:.1%}–{k['col'][1]:.1%} | {dc} | {p['false']:.3f} ({p['F']:.0f}) | "
                 f"{k['false'][0]:.3f}–{k['false'][1]:.3f} | {df} | {p['reach']:.0%} |")
    txt = "\n".join(L) + "\n"
    open(os.path.join(OUT, "bench_table.md"), "w").write(txt)
    print(txt)
    plots(order, point, ci)


def plots(order, point, ci):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib ausente: sem graficos)")
        return
    main = [c for c in order if not c.endswith(("2m", "4m"))]
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, key, lab, fmt in ((axs[0], "col", "taxa de colisao", 100), (axs[1], "false", "disparos falsos / episodio", 1)):
        ys = [point[c][key] * fmt for c in main]
        lo = [(point[c][key] - ci[c][key][0]) * fmt for c in main]
        hi = [(ci[c][key][1] - point[c][key]) * fmt for c in main]
        ax.barh(main, ys, xerr=[lo, hi], color=["#c44" if c == REF else "#678" for c in main], capsize=3)
        ax.invert_yaxis()
        ax.set_xlabel(lab + (" (%)" if fmt == 100 else ""))
        ax.grid(axis="x", alpha=.3)
    axs[1].set_yticklabels([])
    fig.suptitle("Ablacoes (IC 95% bootstrap por labirinto)")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "bench_ablacoes.png"), dpi=130)

    fig, ax = plt.subplots(figsize=(6, 4.5))
    for base, lab in (("sem_reflexo", "sem reflexo"), ("agregado", "agregado"), ("pop_real", "populacional real")):
        xs, ys, lo, hi = [], [], [], []
        for m in (2, 3, 4):
            c = base if m == 3 else f"{base}_{m}m"
            if c in point:
                xs.append(m); ys.append(point[c]["col"] * 100)
                lo.append((point[c]["col"] - ci[c]["col"][0]) * 100); hi.append((ci[c]["col"][1] - point[c]["col"]) * 100)
        if xs:
            ax.errorbar(xs, ys, yerr=[lo, hi], marker="o", capsize=4, label=lab)
    ax.set_xlabel("distancia percorrida pelo intruso (m)")
    ax.set_ylabel("taxa de colisao (%)")
    ax.set_xticks([2, 3, 4]); ax.grid(alpha=.3); ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "bench_distancia.png"), dpi=130)
    print(f"graficos em {OUT}/bench_ablacoes.png e {OUT}/bench_distancia.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--configs", nargs="*", default=list(CONFIGS))
    ap.add_argument("--analyze", action="store_true")
    a = ap.parse_args()
    if not a.analyze:
        run(a.n, a.jobs, a.configs)
    analyze()
