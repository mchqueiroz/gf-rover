"""
Controlador em camadas v4 (subsuncao, Brooks 1986) -- mesmo codigo no 2D e no ROS 2.

  NAV    planejador BFS sobre o que o rover SABE do mapa (pode ser parcial:
         desconhecido conta como aberto) + pure pursuit (curvas em movimento).
  REFLEXO circuito Giant Fiber real com copia eferente. Ao disparar:
         1. salto: re imediata (padrao motor fixo, nao interrompivel)
         2. FUGA (padrao, v7): re em linha reta pelo padrao motor do circuito,
            prolongada enquanto o GF re-dispara (ameaca persistente). As passagens
            a frente viram zona de perigo.
            smart_escape=True (v6, "fuga planejada"): re pela rota ate a ramificacao
            lateral mais proxima. PERDEU no benchmark (17,5% x 4,7% de colisoes): girar
            para entrar na lateral custa tempo com o intruso a <1 m (diagnose_flee.py).
            Tambem testado e descartado: re reta e desvio lateral SO quando encurralado
            (parede atras) -- piorou de 4% para 31% (3 m). Girar sob ataque sempre perde.
         3. ESPERA: deixa a ameaca passar e replaneja evitando o corredor

Copia eferente: preve a expansao causada pelo proprio movimento (v/d) e a
desconta; so o residuo chega ao circuito. Usa velocidade/giro MEDIDOS
quando disponiveis. Estimulo suprimido durante giros.
"""

import math

try:
    from connectome_sim import GiantFiberSimulator, looming_stimulus_from_rel
    from population_sim import PopulationCircuit
except ImportError:  # dentro do pacote ROS 2
    from .connectome_sim import GiantFiberSimulator, looming_stimulus_from_rel
    from .population_sim import PopulationCircuit

# Sensor / camera
OBJ_W_M, FOCAL_PX, MIN_D = 0.5, 600.0, 0.05

# Navegacao (pure pursuit)
V_MAX = 0.5
W_MAX = 2.0
K_BRAKE = 1.0          # v <= K_BRAKE * (d_frente - D_STOP)
D_STOP = 0.25
LOOKAHEAD = 0.6        # m (0.45 oscilava ao sair das curvas com inercia)
ROTATE_IN_PLACE = 1.2  # rad: acima disso gira parado
GOAL_TOL = 0.2

# Reflexo / fuga
JUMP_V = -0.9
FLEE_V = 0.9
DANGER_CELLS = 3
DANGER_S = 8.0
FLEE_MAX_S = 5.0
FLEE_DEPTH = 6
WAIT_S = 1.5
LOOM_HALF_DEG = 5.0   # cone do looming (graus)
EFFERENCE_W = 0.6    # rad/s: acima disso suprime o looming (com o cone estreito, giros leves nao enganam)
JUMP_M = 0.15
REL_WINDOW = 4

MODES = ("nav", "flee", "wait")


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def cardinal(th):
    k = int(round(th / (math.pi / 2))) % 4
    return [(1, 0), (0, 1), (-1, 0), (0, -1)][k]


class PurePursuit:
    def __init__(self, pts):
        self.pts = list(pts)
        self.seg = 0

    def done(self, x, y):
        gx, gy = self.pts[-1]
        return math.hypot(gx - x, gy - y) < GOAL_TOL

    def carrot(self, x, y):
        best, best_d = self.seg, float("inf")
        for i in range(self.seg, min(self.seg + 4, len(self.pts) - 1)):
            (ax, ay), (bx, by) = self.pts[i], self.pts[i + 1]
            ex, ey = bx - ax, by - ay
            L2 = ex * ex + ey * ey or 1e-9
            u = max(0.0, min(1.0, ((x - ax) * ex + (y - ay) * ey) / L2))
            d = math.hypot(ax + u * ex - x, ay + u * ey - y)
            if d < best_d:
                best, best_d, best_u = i, d, u
        self.seg = best
        if len(self.pts) == 1:
            return self.pts[0]
        # anda LOOKAHEAD ao longo da polilinha a partir do ponto mais proximo
        i, u, rem = best, best_u, LOOKAHEAD
        while True:
            (ax, ay), (bx, by) = self.pts[i], self.pts[i + 1]
            seg_len = math.hypot(bx - ax, by - ay)
            left = (1 - u) * seg_len
            if rem <= left or i + 1 == len(self.pts) - 1:
                f = min(1.0, u + rem / seg_len) if seg_len else 1.0
                return (ax + f * (bx - ax), ay + f * (by - ay))
            rem -= left
            i, u = i + 1, 0.0

    def command(self, x, y, heading, clearance, v_max):
        cx, cy = self.carrot(x, y)
        alpha = wrap(math.atan2(cy - y, cx - x) - heading)
        if abs(alpha) > ROTATE_IN_PLACE:
            return 0.0, math.copysign(W_MAX * 0.8, alpha)
        k = 2 * math.sin(alpha) / LOOKAHEAD
        gx, gy = self.pts[-1]
        v = min(v_max, max(0.0, K_BRAKE * (clearance - D_STOP)), math.hypot(gx - x, gy - y) + 0.05,
                W_MAX / max(abs(k), 1e-6))
        if v < 0.05:
            return 0.0, max(-W_MAX, min(W_MAX, 2.5 * alpha))
        return v, max(-W_MAX, min(W_MAX, v * k))


class LayeredController:
    def __init__(self, known, start, goal, circuit_data, reflex_enabled=True, dt=1 / 15,
                 sustain_flight=True, smart_escape=False, population=None, efference=True):
        """population: dados de population_sim.load_population() -> circuito neuronio a neuronio.
        efference=False desliga a copia eferente (ablacao)."""
        self.known, self.goal = known, goal
        self.pop = population is not None
        self.efference = efference
        self.gf = (PopulationCircuit(circuit_data, population, sustain_flight) if self.pop
                   else GiantFiberSimulator(data=circuit_data, sustain_flight=sustain_flight))
        self._sec_prev, self._sec_hist = {}, {}
        self.reflex_enabled, self.smart_escape = reflex_enabled, smart_escape
        self.dt = dt
        self.t = 0.0
        self.tick = 0
        self.mode, self.mode_t = "nav", 0.0
        self.path_cells, self.pursuit, self.plan_version = None, None, -1
        self.flee = None
        self.prev_front = None
        self._rel_hist = []
        self.last_stim, self.last_rel, self.last_loom, self.last_vself = {}, 0.0, 8.0, 0.0
        self.last_v = self.last_w = 0.0
        self._was_busy = False
        self.stats = {"gf_triggers": 0, "flees": 0, "smart_flees": 0, "replans": 0}
        self.reached = False

    def brain_state(self, x=None, y=None, th=None):
        """Estado interno do circuito neste passo (para visualizacao ao vivo)."""
        g = self.gf
        return {"t": round(self.t, 3), "mode": self.mode, "gf_cmd": g.motor_command(),
                "rel": round(self.last_rel, 4), "loom": round(self.last_loom, 3),
                "v_self": round(self.last_vself, 3),
                "stim": {k: round(v, 3) for k, v in self.last_stim.items()},
                "v": {n: round(g.v_pre.get(n, 0.0) / g.threshold, 3) for n in g.nodes},
                "spk": [n for n in g.nodes if g.spiked[n]],
                "tx": [list(e) for e in g.active_edges],
                "pose": None if x is None else [round(x, 3), round(y, 3), round(th, 3)],
                "stats": dict(self.stats),
                "pop": g.spiking_ids() if self.pop else None,
                "az": (None if not self.pop or g.threat_azimuth_deg() is None
                       else round(g.threat_azimuth_deg(), 1))}

    # --- propriedades usadas pelos simuladores -----------------------------
    @property
    def gf_triggers(self):
        return self.stats["gf_triggers"]

    @property
    def done(self):
        return self.reached

    def upcoming_waypoints(self):
        """(pontos, indice do proximo) do plano atual -- usado para posicionar intrusos."""
        if not self.pursuit:
            return [], 0
        return self.pursuit.pts, self.pursuit.seg + 1

    # --- planejamento -------------------------------------------------------
    def _replan(self, x, y):
        cur = self.known.cell_of(x, y)
        path = self.known.bfs(cur, lambda c: c == self.goal, self.t)
        if path is None:   # tudo bloqueado por perigo: ignora perigo
            path = self.known.bfs(cur, lambda c: c == self.goal, self.t, avoid_danger=False)
        self.path_cells = path
        self.plan_version = self.known.version
        self.stats["replans"] += 1
        if path:
            pts = [self.known.center(c) for c in path]
            if len(pts) == 1 or math.hypot(pts[0][0] - x, pts[0][1] - y) > 0.05:
                pts = [(x, y)] + pts[1:] if len(pts) > 1 else [(x, y), pts[0]]
            self.pursuit = PurePursuit(pts)
        else:
            self.pursuit = None

    def _start_flee(self, x, y, th):
        self.stats["flees"] += 1
        cur = self.known.cell_of(x, y)
        d = cardinal(th)
        self.known.mark_danger(cur, d, DANGER_CELLS, self.t + DANGER_S)
        self.flee = None
        if self.smart_escape:
            # 1o passo SEMPRE para tras (girar no lugar sob ataque e a pior opcao);
            # dali, a celula conhecida mais proxima fora da linha de ataque.
            behind = (cur[0] - d[0], cur[1] - d[1])
            off_line = (lambda c: c[1] != cur[1]) if d[0] else (lambda c: c[0] != cur[0])
            if self.known.state(cur, behind) == 1:
                path = None
                az = self.gf.threat_azimuth_deg() if self.pop else None
                if az is not None and abs(az) > 5:
                    left = (-d[1], d[0])                      # + = esquerda do rover
                    away = -1 if az > 0 else 1                # ameaca a esquerda -> foge para a direita
                    side = lambda c: off_line(c) and away * ((c[0] - cur[0]) * left[0] + (c[1] - cur[1]) * left[1]) > 0
                    path = self.known.bfs(behind, side, self.t, optimistic=False, max_depth=FLEE_DEPTH)
                    if path:
                        self.stats["directed_flees"] = self.stats.get("directed_flees", 0) + 1
                if path is None:
                    path = self.known.bfs(behind, off_line, self.t, optimistic=False, max_depth=FLEE_DEPTH)
                if path:
                    self.flee = PurePursuit([(x, y)] + [self.known.center(c) for c in path])
                    self.stats["smart_flees"] += 1
        self.mode, self.mode_t = "flee", self.t

    # --- laco principal ------------------------------------------------------
    def update(self, x, y, th, front_dist, v_meas=None, dt=None, w_meas=None, back_dist=None,
               loom_dist=None, sectors=None):
        """front_dist: cone largo (+-15 graus, frenagem). loom_dist: cone estreito (+-5 graus,
        looming) -- o cone largo bate nas paredes laterais do corredor e esconde o intruso."""
        dt = self.dt if dt is None else dt
        self.t += dt
        v_self = self.last_v if v_meas is None else v_meas
        w_self = self.last_w if w_meas is None else w_meas
        back = 8.0 if back_dist is None else back_dist

        # 1. percepcao de looming com copia eferente
        rotating = abs(w_self) > EFFERENCE_W or abs(self.last_w) > EFFERENCE_W
        eff_v = v_self if self.efference else 0.0
        if self.pop and sectors:
            stims, best = [], (0.0, 0.0, 0.0)
            for phi, dk in sectors:
                dk = max(dk, MIN_D)
                pk = self._sec_prev.get(phi)
                h = self._sec_hist.setdefault(phi, [])
                if pk is None or abs(dk - pk) > JUMP_M:
                    h.clear()
                elif not rotating:
                    h.append((pk - dk) / dt / pk - eff_v * math.cos(phi) / pk)
                    del h[:-REL_WINDOW]
                self._sec_prev[phi] = dk
                r = sum(h) / len(h) if h and not rotating else 0.0
                st = looming_stimulus_from_rel(r, OBJ_W_M * FOCAL_PX / dk)
                stims.append((phi, st["LC4"], st["LPLC2"]))
                if st["LC4"] + st["LPLC2"] >= best[1] + best[2]:
                    best = (r, st["LC4"], st["LPLC2"])
            center = min(sectors, key=lambda s_: abs(s_[0]))[1]
            self.last_stim = {"LC4": max(s_[1] for s_ in stims), "LPLC2": max(s_[2] for s_ in stims)}
            self.last_rel, self.last_loom, self.last_vself = best[0], center, v_self
            self.prev_front = center
            self.gf.step(self.tick, stims)
            rel = best[0]
        else:
            d = max(front_dist if loom_dist is None else loom_dist, MIN_D)
            jumped = self.prev_front is None or abs(d - self.prev_front) > JUMP_M
            if jumped:
                self._rel_hist.clear()
            elif not rotating:
                raw = (self.prev_front - d) / dt / self.prev_front - eff_v / self.prev_front
                self._rel_hist.append(raw)
                del self._rel_hist[:-REL_WINDOW]
            rel = sum(self._rel_hist) / len(self._rel_hist) if self._rel_hist and not rotating else 0.0
            self.prev_front = d
            self.last_stim = looming_stimulus_from_rel(rel, OBJ_W_M * FOCAL_PX / d)
            self.last_rel, self.last_loom, self.last_vself = rel, d, v_self
            self.gf.step(self.tick, self.last_stim)
        self.tick += 1
        gf_cmd = self.gf.motor_command()
        started = self.gf.busy and not self._was_busy
        self._was_busy = self.gf.busy
        if started:
            self.stats["gf_triggers"] += 1

        # 2. arbitragem das camadas
        if self.reflex_enabled and started and self.mode != "flee":
            self._start_flee(x, y, th)

        if self.mode == "flee":
            if gf_cmd == "evade_sharp":
                v, w = JUMP_V, 0.0                               # salto: re imediata
            elif self.flee is not None:
                v, w = self.flee.command(x, y, th + math.pi, back, FLEE_V)
                v = -v                                           # segue a rota de re
                if self.flee.done(x, y):
                    self.mode, self.mode_t = "wait", self.t
            else:
                v, w = (JUMP_V if gf_cmd != "hold" else 0.0), 0.0   # re sustentada (sem rota)
                if gf_cmd == "hold":
                    self.mode, self.mode_t = "wait", self.t
            if self.mode == "flee" and self.t - self.mode_t > FLEE_MAX_S and not self.gf.busy:
                self.mode, self.mode_t = "wait", self.t
        elif self.mode == "wait":
            v, w = 0.0, 0.0
            if self.t - self.mode_t > WAIT_S and not self.gf.busy:
                self.mode, self.mode_t = "nav", self.t
                self._replan(x, y)
        else:
            if self.pursuit is None or self.plan_version != self.known.version:
                self._replan(x, y)
            if self.pursuit is None:
                v, w = 0.0, 0.0
            elif self.pursuit.done(x, y) and self.path_cells[-1] == self.goal:
                self.reached, v, w = True, 0.0, 0.0
            else:
                v, w = self.pursuit.command(x, y, th, front_dist, V_MAX)

        self.last_v, self.last_w = v, w
        layer = "nav" if self.mode == "nav" else "reflex"
        return v, w, {"rel": rel, "layer": layer, "mode": self.mode, "gf_cmd": gf_cmd, "done": self.reached}
