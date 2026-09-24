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
TABLE = "bench_table.md"
REF = "pop_real"
PHYS = dict(ACTUATOR_TAU=0.3, RANGE_NOISE=0.01, DT_JITTER=0.2)

# nome -> (kwargs de run_episode, CHARGE_M do intruso, descricao)
# Padrao (v7): fuga = padrao motor do circuito (salto -> re sustentada enquanto o GF re-dispara).
# Sufixo _fp: FUGA PLANEJADA (v6, smart=True: re pela rota ate a ramificacao lateral). Mantida
# para comparacao; perdeu para a re sustentada (ver diagnose_flee.py).
CONFIGS = {
    "sem_reflexo":      (dict(reflex_enabled=False), 3.0, "so o planejador"),
    "agregado":         (dict(smart=False), 3.0, "LIF agregado (1 LC4, 1 LPLC2)"),
    "pop_real":         (dict(population="real", smart=False), 3.0, "neuronio a neuronio, pesos reais"),
    "pop_sintetico":    (dict(population="synthetic", smart=False), 3.0, "neuronio a neuronio, pesos SINTETICOS"),
    "pop_sem_eferente": (dict(population="real", smart=False, efference=False), 3.0, "ablacao: sem copia eferente"),
    "pop_sem_sustento": (dict(population="real", smart=False, sustain=False), 3.0, "ablacao: sem fuga sustentada"),
    "agregado_sem_eferente": (dict(smart=False, efference=False), 3.0, "ablacao: agregado sem copia eferente"),
    "agregado_fp":      (dict(smart=True), 3.0, "agregado, fuga planejada"),
    "pop_real_fp":      (dict(population="real", smart=True), 3.0, "pesos reais, fuga planejada"),
    "pop_sintetico_fp": (dict(population="synthetic", smart=True), 3.0, "pesos sinteticos, fuga planejada"),
    "pop_sem_eferente_fp": (dict(population="real", smart=True, efference=False), 3.0,
                            "fuga planejada, sem copia eferente"),
    # com fuga planejada o sustento nao age: a rota de fuga ignora retreat_sustained
    "pop_sem_sustento_fp": (dict(population="real", smart=True, sustain=False), 3.0,
                            "fuga planejada, sem fuga sustentada"),
    "agregado_sem_eferente_fp": (dict(smart=True, efference=False), 3.0,
                                 "agregado, fuga planejada, sem copia eferente"),
}
for m in (2.0, 4.0):
    CONFIGS[f"sem_reflexo_{m:.0f}m"] = (dict(reflex_enabled=False), m, f"so o planejador, intruso {m:.0f} m")
    CONFIGS[f"agregado_{m:.0f}m"] = (dict(smart=False), m, f"agregado, intruso {m:.0f} m")
    CONFIGS[f"pop_real_{m:.0f}m"] = (dict(population="real", smart=False), m, f"pesos reais, intruso {m:.0f} m")
    CONFIGS[f"agregado_fp_{m:.0f}m"] = (dict(smart=True), m, f"agregado, fuga planejada, intruso {m:.0f} m")
    CONFIGS[f"pop_real_fp_{m:.0f}m"] = (dict(population="real", smart=True), m,
                                        f"pesos reais, fuga planejada, intruso {m:.0f} m")

# renomeacao dos resultados gravados antes da v7 (mesmos kwargs, so o nome mudou)
RENAMED = {"agregado": "agregado_fp", "pop_real": "pop_real_fp", "pop_sintetico": "pop_sintetico_fp",
           "pop_sem_eferente": "pop_sem_eferente_fp", "pop_sem_sustento": "pop_sem_sustento_fp",
           "agregado_sem_eferente": "agregado_sem_eferente_fp", "agregado_2m": "agregado_fp_2m",
           "agregado_4m": "agregado_fp_4m", "pop_real_2m": "pop_real_fp_2m", "pop_real_4m": "pop_real_fp_4m",
           "pop_re_cega": "pop_real", "pop_re_cega_sem_sustento": "pop_sem_sustento"}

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


def run(n, jobs, configs, seed0=0):
    os.makedirs(OUT, exist_ok=True)
    done = _done()
    tasks = [(c, s, w) for c in configs for s in range(seed0, seed0 + n) for w in (True, False)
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
    """Referencia pareada: pop_real na MESMA distancia de intruso (2/3/4 m) e com a MESMA
    estrategia de fuga. Excecao: pop_real_fp* compara com pop_real* (fuga planejada x re)."""
    m = next((s for s in ("_2m", "_4m") if c.endswith(s)), "")
    fp = "_fp" in c and not c.startswith("pop_real_fp")
    r = REF + ("_fp" if fp else "") + m
    return r if r in data else REF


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


SECTIONS = [
    ("Configuracao padrao (v7: re sustentada) e ablacoes",
     lambda c: "_fp" not in c and not c.endswith(("_2m", "_4m"))),
    ("Fuga planejada (v6, `smart=True`) -- Δ contra `pop_real_fp`; a linha `pop_real_fp` compara com `pop_real`",
     lambda c: "_fp" in c and not c.endswith(("_2m", "_4m"))),
    ("Distancia percorrida pelo intruso (2 e 4 m; 3 m nas secoes acima)",
     lambda c: c.endswith(("_2m", "_4m"))),
]


def analyze(plot=True):
    data = load()
    common, point, ci = bootstrap(data)
    order = [c for c in CONFIGS if c in data]
    L = [f"# Benchmark fase 2 -- {len(common)} labirintos 12x12, fisica realista\n",
         "IC 95% por bootstrap sobre labirintos (5000 reamostragens). Δ = diferenca PAREADA (mesmos",
         f"labirintos reamostrados) contra `{REF}` com a mesma distancia de intruso e a mesma estrategia",
         "de fuga. Falsos = disparos do GF por episodio SEM intrusos; em `sem_reflexo*` o GF roda mas",
         "nao atua (sanidade). Chegou = fracao dos episodios com intrusos que chegaram ao objetivo.\n"]
    for title, keep in SECTIONS:
        cs = [c for c in order if keep(c)]
        if not cs:
            continue
        L += [f"## {title}\n",
              "| config | descricao | colisao | IC 95% | Δ colisao [IC] | falsos/ep | IC 95% | Δ falsos [IC] | chegou |",
              "|---|---|---|---|---|---|---|---|---|"]
        for c in cs:
            p, k = point[c], ci[c]
            r = ref_of(c, point)
            dc = (f"{p['col'] - point[r]['col']:+.1%} [{k['dcol'][0]:+.1%}, {k['dcol'][1]:+.1%}]"
                  if c != r and r in point else "—")
            df = (f"{p['false'] - point[r]['false']:+.2f} [{k['dfalse'][0]:+.2f}, {k['dfalse'][1]:+.2f}]"
                  if c != r and r in point else "—")
            L.append(f"| `{c}` | {CONFIGS[c][2]} | {p['col']:.1%} ({p['C']:.0f}/{p['I']:.0f}) | "
                     f"{k['col'][0]:.1%}–{k['col'][1]:.1%} | {dc} | {p['false']:.3f} ({p['F']:.0f}) | "
                     f"{k['false'][0]:.3f}–{k['false'][1]:.3f} | {df} | {p['reach']:.0%} |")
        L.append("")
    txt = "\n".join(L) + "\n"
    if TABLE != "bench_table.md":
        txt = txt.replace("# Benchmark fase 2", "# Validacao em labirintos NOVOS (seeds 100-199)", 1)
    open(os.path.join(OUT, TABLE), "w").write(txt)
    print(txt)
    if plot:
        plots(order, point, ci)


def plots(order, point, ci):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib ausente: sem graficos)")
        return
    main = [c for c in order if SECTIONS[0][1](c)] + [c for c in ("pop_real_fp",) if c in point]
    color = {REF: "#c0392b", "pop_real_fp": "#e59866"}
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.8))
    for ax, key, lab, fmt in ((axs[0], "col", "taxa de colisao (%)", 100),
                              (axs[1], "false", "disparos falsos / episodio (escala log)", 1)):
        ys = [point[c][key] * fmt for c in main]
        lo = [(point[c][key] - ci[c][key][0]) * fmt for c in main]
        hi = [(ci[c][key][1] - point[c][key]) * fmt for c in main]
        ax.barh(main, ys, xerr=[lo, hi], color=[color.get(c, "#6c7a89") for c in main], capsize=3)
        ax.invert_yaxis()
        ax.set_xlabel(lab)
        ax.grid(axis="x", alpha=.3)
    axs[1].set_xscale("symlog", linthresh=1)
    axs[1].set_yticklabels([])
    fig.suptitle(f"Ablacoes -- {REF} = padrao (re sustentada), pop_real_fp = fuga planejada (IC 95%)")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "bench_ablacoes.png"), dpi=130)

    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    for base, lab, sty in (("sem_reflexo", "sem reflexo", "-"), ("agregado", "agregado", "-"),
                           ("pop_real", "populacional real", "-"),
                           ("pop_real_fp", "populacional, fuga planejada (v6)", "--")):
        xs, ys, lo, hi = [], [], [], []
        for m in (2, 3, 4):
            c = base if m == 3 else f"{base}_{m}m"
            if c in point:
                xs.append(m); ys.append(point[c]["col"] * 100)
                lo.append((point[c]["col"] - ci[c]["col"][0]) * 100); hi.append((ci[c]["col"][1] - point[c]["col"]) * 100)
        if xs:
            ax.errorbar(xs, ys, yerr=[lo, hi], marker="o", capsize=4, label=lab, linestyle=sty)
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
    ap.add_argument("--holdout", action="store_true",
                    help="validacao em labirintos NOVOS (seeds 100..199), em results/holdout_*")
    a = ap.parse_args()
    if a.holdout:
        RAW = os.path.join(OUT, "holdout_raw.csv")
        TABLE = "holdout_table.md"
        if a.configs == list(CONFIGS):
            a.configs = ["agregado", "pop_real", "pop_real_fp", "pop_sem_sustento"]
    if not a.analyze:
        run(a.n, a.jobs, a.configs, seed0=100 if a.holdout else 0)
    analyze(plot=not a.holdout)
