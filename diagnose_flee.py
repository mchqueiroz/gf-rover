"""
Diagnostico quadro a quadro: por que uma estrategia de fuga colide?

Para cada colisao, olha o que o controlador fazia no momento do contato e desde o
disparo do GF que a precedeu: modo (nav/flee/wait), comando motor do GF, velocidade
real do rover, quantos quadros ele passou parado girando, distancia ate o intruso.

Uso:
  python3 diagnose_flee.py --n 40                    # fuga planejada x re sustentada
  python3 diagnose_flee.py --n 40 --verbose 3        # imprime a linha do tempo das 3 primeiras
  python3 diagnose_flee.py --n 40 --charge 4 --so-re # por que o intruso de 4 m ainda pega?
"""
import argparse
import collections
import math
from multiprocessing import Pool

import sim_maze
from run_benchmark import PHYS

for k, v in PHYS.items():
    setattr(sim_maze, k, v)
sim_maze.CHARGE_M = 3.0


def collisions_of(res):
    """Quadros onde comeca um contato rover-intruso, com a janela desde o ultimo disparo."""
    log, out, in_contact, last_trig, trig = res["log"], [], False, None, 0
    R = sim_maze.ROVER_R + sim_maze.OBS_R
    for i, f in enumerate(log):
        n = f["brain"]["stats"]["gf_triggers"]
        if n > trig:
            trig, last_trig = n, i
        hit = f["obs"] is not None and math.hypot(f["x"] - f["obs"][0], f["y"] - f["obs"][1]) < R
        if hit and not in_contact:
            out.append((i, last_trig))
        in_contact = hit
    return out


def speed(log, i):
    if i == 0:
        return 0.0
    a, b = log[i - 1], log[i]
    s = math.hypot(b["x"] - a["x"], b["y"] - a["y"]) / max(b["t"] - a["t"], 1e-6)
    # sinal: para frente (+) ou de re (-)
    fwd = (b["x"] - a["x"]) * math.cos(a["th"]) + (b["y"] - a["y"]) * math.sin(a["th"])
    return math.copysign(s, fwd)


def _one(task):
    """Roda um episodio e devolve (tipos, linhas, texto da linha do tempo)."""
    seed, smart, verbose, charge = task
    sim_maze.CHARGE_M = charge
    kinds, rows, txt = collections.Counter(), [], []
    res = sim_maze.run_episode(seed, population="real", smart=smart, record=True)
    log = res["log"]
    for hit, trig in collisions_of(res):
        f = log[hit]
        if trig is None or hit - trig > 5 * 15:
            kinds["sem disparo antes (reflexo nao viu)"] += 1
            continue
        win = log[trig:hit + 1]
        modes = collections.Counter(w["mode"] for w in win)
        spd = [speed(log, j) for j in range(trig, hit + 1)]
        parado = sum(abs(s) < 0.05 for s in spd)
        ox, oy = log[trig]["obs"] or (float("nan"),) * 2
        d_trig = math.hypot(log[trig]["x"] - ox, log[trig]["y"] - oy)
        rows.append(dict(seed=seed, dt=(hit - trig) / 15, mode=f["mode"], gf=f["brain"]["gf_cmd"],
                         v_med=sum(spd) / len(spd), parado=parado / len(spd), d_trig=d_trig,
                         flee_frac=modes["flee"] / len(win)))
        kinds[f"colidiu em modo {f['mode']}"] += 1
        if verbose:
            txt.append(f"\n--- seed {seed}, disparo t={log[trig]['t']:.2f}s, colisao t={f['t']:.2f}s ---")
            for j in range(trig, hit + 1, 2):
                w = log[j]
                do = math.hypot(w["x"] - w["obs"][0], w["y"] - w["obs"][1]) if w["obs"] else float("nan")
                txt.append(f"  t={w['t']:6.2f} modo={w['mode']:4s} gf={w['brain']['gf_cmd']:17s} "
                           f"v={speed(log, j):+.2f} d_intruso={do:.2f}")
    return kinds, rows, txt


def analyze(smart, n, verbose, jobs, charge=3.0):
    kinds, rows, shown = collections.Counter(), [], 0
    with Pool(jobs) as pool:
        for k, r, txt in pool.map(_one, [(s, smart, verbose, charge) for s in range(n)]):
            kinds.update(k)
            rows += r
            if txt and shown < verbose:
                print("\n".join(txt))
                shown += 1
    return kinds, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--verbose", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=14)
    ap.add_argument("--charge", type=float, default=3.0, help="metros que o intruso avanca")
    ap.add_argument("--so-re", action="store_true", help="so a re sustentada (padrao)")
    a = ap.parse_args()
    for smart in ((False,) if a.so_re else (True, False)):
        kinds, rows = analyze(smart, a.n, a.verbose, a.jobs, a.charge)
        name = "FUGA PLANEJADA (smart=True)" if smart else "RE SUSTENTADA (padrao)"
        print(f"\n===== {name}: {sum(kinds.values())} colisoes em {a.n} labirintos =====")
        for k, c in kinds.most_common():
            print(f"  {c:3d}  {k}")
        if rows:
            m = lambda k: sum(r[k] for r in rows) / len(rows)
            print(f"  medias (colisoes apos disparo): tempo disparo->colisao {m('dt'):.2f}s, "
                  f"velocidade {m('v_med'):+.2f} m/s, fracao parado {m('parado'):.0%}, "
                  f"dist. no disparo {m('d_trig'):.2f} m")


if __name__ == "__main__":
    main()
