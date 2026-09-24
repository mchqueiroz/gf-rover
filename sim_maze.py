"""
Simulador 2D do rover em labirintos procedurais, com obstaculos moveis.

Uso:
  python3 sim_maze.py                 # benchmark: N labirintos, reflexo ON vs OFF
  python3 sim_maze.py --seed 7 --plot # um episodio com grafico + GIF

Obstaculos: INTRUSOS. Quando o rover esta num trecho reto, um intruso surge
algumas celulas a frente, avanca na direcao dele por CHARGE_M metros e some
(como alguem que vem pelo corredor e entra numa porta). O planejador nao
sabe que ele existe -- so o reflexo pode reagir.

Metricas: chegou ao objetivo, tempo, colisoes, disparos do GF e disparos
FALSOS (sem intruso ativo -- mede se paredes/giros enganam o reflexo).
"""

import argparse
import json
import math
import random

from layered_controller import LayeredController, LOOM_HALF_DEG
from maze import build_scenario
from intruders import try_spawn
from planner import KnownMaze, DIRS as DIRS4
from population_sim import load_population

DT = 1 / 15
ROVER_R = 0.15           # raio do rover (m)
OBS_R = 0.15             # raio do intruso (m)
OBS_SPEED = 0.8          # m/s
CHARGE_M = 2.0           # distancia que o intruso percorre antes de sumir
INTRUDER_PERIOD = 12.0   # s entre intrusos
MAX_INTRUDERS = 4
FRONT_HALF = math.radians(15)
N_RAYS = 9
MAX_RANGE = 8.0
TIMEOUT_S = 150.0
# Realismo (Gazebo/hardware): inercia dos motores, ruido do sensor, jitter do tempo
ACTUATOR_TAU = 0.0       # s (0 = velocidade instantanea, como antes)
RANGE_NOISE = 0.0        # m (desvio padrao)
DT_JITTER = 0.0          # fracao do dt
CIRCUIT = json.load(open("gf_circuit.json"))
# setores do circuito populacional: iguais ao layered_nav_node (ROS)
SECTOR_DEG = range(-30, 31, 5)
SECTOR_HALF = math.radians(2.5)
_POP_CACHE = {}


def population_data(kind="real"):
    """kind: 'real' (circuit_population.json) ou 'synthetic' (population_sim.synthetic_population)."""
    if kind not in _POP_CACHE:
        if kind == "real":
            _POP_CACHE[kind] = load_population("circuit_population.json")
        else:
            from population_sim import synthetic_population
            _POP_CACHE[kind] = synthetic_population()
    return _POP_CACHE[kind]


# --- geometria ----------------------------------------------------------------
def ray_segment(ox, oy, dx, dy, a, b):
    ex, ey = b[0] - a[0], b[1] - a[1]
    den = dx * ey - dy * ex
    if abs(den) < 1e-12:
        return None
    t = ((a[0] - ox) * ey - (a[1] - oy) * ex) / den
    u = ((a[0] - ox) * dy - (a[1] - oy) * dx) / den
    return t if t > 0 and 0 <= u <= 1 else None


def ray_circle(ox, oy, dx, dy, cx, cy, r):
    fx, fy = ox - cx, oy - cy
    b = fx * dx + fy * dy
    c = fx * fx + fy * fy - r * r
    disc = b * b - c
    if disc < 0:
        return None
    t = -b - math.sqrt(disc)
    return t if t > 0 else None


def point_segment_dist(px, py, a, b):
    ex, ey = b[0] - a[0], b[1] - a[1]
    L2 = ex * ex + ey * ey
    t = max(0.0, min(1.0, ((px - a[0]) * ex + (py - a[1]) * ey) / L2)) if L2 else 0.0
    return math.hypot(px - (a[0] + t * ex), py - (a[1] + t * ey))


# --- episodio -----------------------------------------------------------------
def _cone_min(x, y, th, walls, obs, half=FRONT_HALF):
    best = MAX_RANGE
    for k in range(N_RAYS):
        ang = th - half + 2 * half * k / (N_RAYS - 1)
        dx, dy = math.cos(ang), math.sin(ang)
        for a, b in walls:
            d = ray_segment(x, y, dx, dy, a, b)
            if d is not None and d < best:
                best = d
        if obs:
            d = ray_circle(x, y, dx, dy, *obs.pos, OBS_R)
            if d is not None and d < best:
                best = d
    return best


def _cardinal_hits(x, y, walls, obs):
    hits = {}
    for d in DIRS4:
        best = None
        for a, b in walls:
            t = ray_segment(x, y, d[0], d[1], a, b)
            if t is not None and t <= MAX_RANGE and (best is None or t < best):
                best = t
        if obs:
            t = ray_circle(x, y, d[0], d[1], *obs.pos, OBS_R)
            if t is not None and (best is None or t < best):
                best = t
        hits[d] = None if best is None else (x + d[0] * best, y + d[1] * best)
    return hits


def _straight_truth(m, a, b):
    """a e b na mesma linha/coluna e conectados de verdade (intruso nao atravessa parede)."""
    if a[0] != b[0] and a[1] != b[1]:
        return False
    step = ((b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1]))
    c = a
    while c != b:
        n = (c[0] + step[0], c[1] + step[1])
        if not m.connected(c, n):
            return False
        c = n
    return True


def run_episode(seed, reflex_enabled=True, size=12, intruders=True, record=False, sustain=True,
                smart=False, explore=False, population=None, efference=True):
    """population: None (circuito agregado), 'real' ou 'synthetic' (neuronio a neuronio).
    efference=False: ablacao da copia eferente."""
    sc = build_scenario(size, size, 1.0, seed, n_obstacles=0)
    m = sc["maze"]
    walls = m.wall_segments()
    known = KnownMaze(m.w, m.h, m.cell, truth=None if explore else m)
    ctrl = LayeredController(known, sc["start"], sc["goal"], CIRCUIT, reflex_enabled, DT,
                             sustain_flight=sustain, smart_escape=smart,
                             population=None if population is None else population_data(population),
                             efference=efference)

    x, y = m.center(sc["start"])
    nxt = m.center(sc["path"][1])
    th = math.atan2(nxt[1] - y, nxt[0] - x)
    rng = random.Random(seed + 99)
    v_act = w_act = 0.0
    obs, spawned, next_spawn = None, 0, 5.0
    collisions, false_triggers, in_contact, t = 0, 0, False, 0.0
    log = []

    timeout = TIMEOUT_S * max(1.0, size / 8.0) ** 1.5
    while t < timeout and not ctrl.done:
        if intruders and obs is None and spawned < MAX_INTRUDERS and t >= next_spawn and ctrl.mode == "nav":
            pts, i = ctrl.upcoming_waypoints()
            cand = try_spawn(pts, i, x, y, th, OBS_SPEED, CHARGE_M) if pts else None
            if cand and _straight_truth(m, m.cell_of(x, y) if hasattr(m, "cell_of") else known.cell_of(x, y),
                                        known.cell_of(*cand.pos)):
                obs = cand
                spawned += 1

        if explore:
            cc = known.center(known.cell_of(x, y))
            if math.hypot(x - cc[0], y - cc[1]) < 0.25:
                known.observe(known.cell_of(x, y), _cardinal_hits(x, y, walls, obs), MAX_RANGE)

        front = _cone_min(x, y, th, walls, obs)
        loom = _cone_min(x, y, th, walls, obs, half=math.radians(LOOM_HALF_DEG))
        back = _cone_min(x, y, th + math.pi, walls, obs)
        if RANGE_NOISE:
            front = max(0.05, front + rng.gauss(0, RANGE_NOISE))
            loom = max(0.05, loom + rng.gauss(0, RANGE_NOISE))
        sectors = None
        if population is not None:
            sectors = []
            for a_deg in SECTOR_DEG:
                dk = _cone_min(x, y, th + math.radians(a_deg), walls, obs, half=SECTOR_HALF)
                if RANGE_NOISE:
                    dk = max(0.05, dk + rng.gauss(0, RANGE_NOISE))
                sectors.append((math.radians(a_deg), dk))
        step = DT * (1 + rng.uniform(-DT_JITTER, DT_JITTER))
        before = ctrl.gf_triggers
        v, w, info = ctrl.update(x, y, th, front, v_meas=v_act, dt=step, w_meas=w_act, back_dist=back,
                                 loom_dist=loom, sectors=sectors)
        if ctrl.gf_triggers > before and obs is None:
            false_triggers += 1

        a = min(1.0, step / ACTUATOR_TAU) if ACTUATOR_TAU else 1.0
        v_act += (v - v_act) * a
        w_act += (w - w_act) * a
        nx, ny = x + v_act * math.cos(th) * step, y + v_act * math.sin(th) * step
        if all(point_segment_dist(nx, ny, a_, b_) > ROVER_R for a_, b_ in walls):
            x, y = nx, ny
        else:
            v_act = 0.0
        th += w_act * step

        if obs:
            obs.step(step)
            hit = math.hypot(x - obs.x, y - obs.y) < ROVER_R + OBS_R
            if hit and not in_contact:
                collisions += 1
            in_contact = hit
            if not obs.active:
                obs, in_contact, next_spawn = None, False, t + INTRUDER_PERIOD

        if record:
            log.append({"t": t, "x": x, "y": y, "th": th, "layer": info["layer"], "mode": info["mode"],
                        "obs": obs.pos if obs else None, "front": front, "brain": ctrl.brain_state(x, y, th)})
        t += step

    res = {"seed": seed, "reflex": reflex_enabled, "reached": ctrl.done, "time": round(t, 2),
           "intruders": spawned, "collisions": collisions, "gf_triggers": ctrl.gf_triggers,
           "false_triggers": false_triggers, "smart_flees": ctrl.stats["smart_flees"],
           "replans": ctrl.stats["replans"], "known": round(known.known_fraction(), 2)}
    if record:
        res.update(log=log, scenario=sc, known_map=known)
    return res


def benchmark(n=30, size=12):
    rows = []
    for s in range(n):
        for rf in (False, True):
            rows.append(run_episode(s, rf, size))
    summary = {}
    for rf in (False, True):
        g = [r for r in rows if r["reflex"] == rf]
        ok = [r for r in g if r["reached"]]
        tot_int = sum(r["intruders"] for r in g)
        summary["ON" if rf else "OFF"] = d = {
            "intrusos": tot_int,
            "colisoes": sum(r["collisions"] for r in g),
            "taxa_colisao": round(sum(r["collisions"] for r in g) / max(tot_int, 1), 3),
            "chegou": f"{len(ok)}/{n}",
            "tempo_medio_s": round(sum(r["time"] for r in ok) / max(len(ok), 1), 1),
            "disparos_GF": sum(r["gf_triggers"] for r in g),
            "disparos_falsos": sum(r["false_triggers"] for r in g),
        }
        print(f"reflexo {'ON ' if rf else 'OFF'}: {d}")
    return rows, summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--plot", action="store_true")
    a = ap.parse_args()
    if a.seed is not None:
        for rf in (False, True):
            print(run_episode(a.seed, rf))
    else:
        benchmark(a.n)
