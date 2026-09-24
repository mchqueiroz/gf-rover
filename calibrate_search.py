"""
Busca de parametros contra os cenarios fisicos (scenarios.py).
Criterios, em ordem: (1) acertar todos os cenarios, (2) um canal sozinho
nao pode disparar o GF (restricao biologica), (3) maximizar a menor margem
de seguranca = tempo-ate-colisao (tau) no momento em que o GF dispara.
"""
import itertools, json
from connectome_sim import GiantFiberSimulator, looming_stimulus_from_bbox
from scenarios import CENARIOS, sequencia, DT

DATA = json.load(open("gf_circuit.json"))
W_MAX = max(e["weight"] for e in DATA["edges"] if e["target"] == "GF")


def avaliar(g, th):
    acertos, margens = 0, []
    for nome, d0, v, dur, esperado in CENARIOS:
        ws, taus = sequencia(d0, v, dur)
        s = GiantFiberSimulator(data=DATA, sensory_gain=g, threshold=th)
        prev = ws[0]
        for t, w in enumerate(ws):
            s.step(t, looming_stimulus_from_bbox(w, prev, DT)); prev = w
        tk = s.spike_tick["GF"]
        acertos += int((tk is not None) == esperado)
        if esperado and tk is not None:
            margens.append(taus[tk])
    return acertos, (min(margens) if margens else 0.0)


if __name__ == "__main__":
    res = []
    for g, th in itertools.product([1/8000, 1/6000, 1/5000, 1/4000, 1/3500], [0.5, 0.6, 0.7, 0.8, 0.9]):
        bio_ok = W_MAX * g < th
        a, m = avaliar(g, th)
        res.append((a, bio_ok, m, g, th))
    res.sort(key=lambda r: (r[0], r[1], r[2]), reverse=True)
    print(f"{'gain':>10} {'thr':>5} {'acertos':>8} {'bio_ok':>7} {'margem_min(s)':>14}")
    for a, b, m, g, th in res[:8]:
        print(f"{g:10.6f} {th:5.2f} {a:4d}/{len(CENARIOS)} {str(b):>7} {m:14.2f}")
    a, b, m, g, th = res[0]
    print(f"\nMelhor: SENSORY_GAIN=1/{1/g:.0f}  THRESHOLD={th}  margem minima={m:.2f}s")
