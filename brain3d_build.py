"""
Gera brain3d.html: cerebro 3D da mosca com o circuito Giant Fiber acendendo.

  python3 brain3d_build.py                               # previa: cerebro FlyWire + neuronios ESQUEMATICOS
  python3 brain3d_build.py --neurons neurons_3d.json     # neuronios e regioes REAIS (pull_neuron_skeletons.py)

Modos no navegador: replay de um episodio gravado (embutido) ou AO VIVO via
rosbridge (ws://localhost:9090) lendo /gf_circuit/brain do Gazebo.
"""
import argparse
import json
import math
import random

import numpy as np

from ply_mesh import load_ply, decimate, edges

ROI_COLORS = {"hemibrain": None, "LO(R)": "#3FD0C9", "LOP(R)": "#5DCAA5", "ME(R)": "#378ADD",
              "PVLP(R)": "#FF7A2F", "AVLP(R)": "#ED93B1", "PLP(R)": "#B78CFF", "GNG": "#FAC775",
              "SPS(R)": "#7F77DD", "IPS(R)": "#D4537E"}


def schematic_neurons(lo, hi, seed=3):
    """Morfologia ESQUEMATICA (so para a previa) em posicoes anatomicas aproximadas."""
    rng = random.Random(seed)
    P = lambda fx, fy, fz: lo + np.array([fx, fy, fz]) * (hi - lo)
    span = (hi - lo)[0]

    def bez(a, c, b, n=16):
        return [tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b) for t in np.linspace(0, 1, n)]

    def branch(p, n=3, step=0.012):
        pts, cur = [tuple(p)], np.array(p, float)
        d = np.array([rng.uniform(-1, 1) for _ in range(3)]); d /= np.linalg.norm(d)
        for _ in range(n):
            d = d + 0.6 * np.array([rng.uniform(-1, 1) for _ in range(3)]); d /= np.linalg.norm(d)
            cur = cur + d * step * span
            pts.append(tuple(cur))
        return pts

    def pack(path, branches):
        seg = []
        for line in [path] + branches:
            for a, b in zip(line[:-1], line[1:]):
                seg += [*a, *b]
        return {"seg": [int(v) for v in seg], "path": [int(v) for p in path for v in p]}

    out = {"LC4": [], "LPLC2": [], "GF": []}
    G = {"LC4": P(0.655, 0.60, 0.44), "LPLC2": P(0.668, 0.665, 0.47)}
    for typ, n in (("LC4", 71), ("LPLC2", 85)):
        for _ in range(n):
            d = P(0.80 + rng.uniform(-0.018, 0.018), rng.uniform(0.34, 0.78), rng.uniform(0.40, 0.80))
            g = G[typ] + (hi - lo) * np.array([rng.uniform(-.012, .012) for _ in range(3)])
            c = (d + g) / 2 + (hi - lo) * np.array([0, -0.06, rng.uniform(-0.05, 0.05)])
            path = bez(d, c, g)
            br = [branch(d) for _ in range(rng.randint(3, 5))] + [branch(g, 2, 0.007) for _ in range(2)]
            out[typ].append(pack(path, br))
    g0 = (G["LC4"] + G["LPLC2"]) / 2
    soma = P(0.60, 0.33, 0.50)
    axon = bez(g0, P(0.55, 0.60, 0.50), P(0.505, 0.97, 0.52), 22)
    dend = [branch(G["LC4"] + (hi - lo) * np.array([rng.uniform(-.02, .02) for _ in range(3)]), 4, 0.01)
            for _ in range(10)]
    to_soma = bez(g0, P(0.62, 0.45, 0.47), soma, 10)
    out["GF"].append(pack(axon, dend + [to_soma]))
    return out


def replay_states(seed=7, charge=3.0):
    import sim_maze as S
    S.ACTUATOR_TAU, S.RANGE_NOISE, S.DT_JITTER = 0.3, 0.01, 0.2
    S.CHARGE_M, S.OBS_SPEED = charge, 0.8
    r = S.run_episode(seed, True, record=True)
    states = []
    for e in r["log"]:
        b = e["brain"]
        states.append({"t": b["t"], "mode": b["mode"], "spk": b["spk"],
                       "v": {k: round(v, 2) for k, v in b["v"].items()},
                       "stim": {k: round(v, 2) for k, v in b["stim"].items()},
                       "stats": {"gf_triggers": b["stats"]["gf_triggers"]},
                       "pose": [round(e["x"], 2), round(e["y"], 2), round(e["th"], 2)],
                       "obs": [round(e["obs"][0], 2), round(e["obs"][1], 2)] if e["obs"] else None})
    m = r["scenario"]["maze"]
    maze = {"w": m.w, "h": m.h, "walls": [[round(c, 2) for p in seg for c in p] for seg in m.wall_segments()],
            "goal": m.center(r["scenario"]["goal"])}
    return states, maze, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--neurons")
    ap.add_argument("--out", default="brain3d.html")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    meshes = []
    if a.neurons:
        d = json.load(open(a.neurons))
        neurons = d["types"]
        for mm in d["meshes"]:
            meshes.append({"name": mm["name"], "v": mm["v"], "e": mm["e"],
                           "color": ROI_COLORS.get(mm["name"]) or "#3FD0C9",
                           "rainbow": mm["name"] == "hemibrain",
                           "opacity": 0.07 if mm["name"] == "hemibrain" else 0.16})
        if not any(mm["name"] == "hemibrain" for mm in meshes):
            # contorno do hemibrain do pacote flybrains, no MESMO espaco (voxels 8 nm) dos esqueletos
            V, F = load_ply("assets/JRCFIB2018Fraw.ply")
            V2, F2 = decimate(V, F, 1100)
            meshes.insert(0, {"name": "hemibrain", "v": V2.round().astype(int).ravel().tolist(),
                              "e": edges(F2).ravel().tolist(), "rainbow": True, "opacity": 0.08})
            print(f"contorno do hemibrain (flybrains): {len(V2)} vertices")
        allv = np.array([v for mm in meshes for v in mm["v"]]).reshape(-1, 3)
        schematic = False
        subtitle = ("Morfologia real do hemibrain (neuPrint): cada linha é um neurônio reconstruído "
                    "por microscopia eletrônica. Acende conforme o circuito dispara.")
    else:
        V, F = load_ply("assets/FLYWIRE_whole_brain.ply")
        V2, F2 = decimate(V, F, 9000)
        E = edges(F2)
        meshes.append({"name": "cérebro inteiro (FlyWire)", "v": V2.round().astype(int).ravel().tolist(),
                       "e": E.ravel().tolist(), "rainbow": True, "opacity": 0.13})
        allv = V2
        neurons = schematic_neurons(V.min(0), V.max(0))
        schematic = True
        subtitle = ("Contorno real do cérebro (FlyWire). Neurônios em posição ESQUEMÁTICA: "
                    "rode pull_neuron_skeletons.py para a morfologia real.")
    lo, hi = allv.min(0), allv.max(0)
    center = ((lo + hi) / 2).tolist()
    scale = 100.0 / float((hi - lo).max())
    counts = {k: f"{len(v)} neurônio{'s' if len(v) != 1 else ''}" for k, v in neurons.items()}

    states, maze, r = replay_states(a.seed)
    data = {"meshes": meshes, "neurons": neurons, "center": center, "scale": scale, "counts": counts,
            "schematic": schematic, "subtitle": subtitle, "replay": states, "maze": maze,
            "note": "TTMn, PSI e DLMn ficam no cordão nervoso ventral, fora deste volume: "
                    "aparecem só no painel. Em LC4/LPLC2, a fração acesa ilustra o recrutamento "
                    "(o modelo simula cada tipo como um grupo)."}
    html = open("brain3d_template.html").read().replace("__DATA__", json.dumps(data, separators=(",", ":")))
    open(a.out, "w").write(html)
    print(f"{a.out}: {len(html) / 1e6:.1f} MB, {sum(len(v) for v in neurons.values())} neurônios, "
          f"{len(states)} passos de replay, esquemático={schematic}")


if __name__ == "__main__":
    main()
