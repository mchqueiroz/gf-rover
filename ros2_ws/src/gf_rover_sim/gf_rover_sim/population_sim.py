"""
Circuito Giant Fiber NEURONIO A NEURONIO.

Cada LC4 e cada LPLC2 e um neuronio LIF proprio, com:
  - peso sinaptico individual ate o GF (contagem real do neuPrint);
  - campo receptivo: uma faixa gaussiana do campo visual (azimute), centrada
    onde o dendrito do neuronio fica na lobula (retinotopia).
O GF soma as sinapses dos neuronios que dispararam no passo anterior; do GF em
diante, o circuito e o mesmo de connectome_sim (TTMn, PSI, DLMn, padrao motor).

O sensor entrega SETORES: [(angulo_rad, estimulo_LC4, estimulo_LPLC2), ...].
Direcao da ameaca: vetor populacional dos neuronios ativos, ponderado pelo peso.

Retinotopia a partir dos dados reais (aproximacao, documentada): a coordenada
antero-posterior do centroide dendritico na lobula e mapeada linearmente no
azimute do campo visual da camera. A lobula real e retinotopica em 2D
(azimute e elevacao); a camera do rover so tem uma dimensao horizontal util.
"""

import json
import math
import os
import random

try:
    from connectome_sim import GiantFiberSimulator
except ImportError:  # dentro do pacote ROS 2
    from .connectome_sim import GiantFiberSimulator

FOV_DEG = 30.0          # meio campo visual coberto pela populacao
RF_SIGMA_DEG = 8.0      # largura do campo receptivo de cada neuronio
POP_GAIN = 1.1e-4       # calibrado com os pesos REAIS em 8 labirintos (script perdido); ver results/bench_table.md
TOTALS = {"LC4": (71, 2283), "LPLC2": (85, 1471)}


def synthetic_population(seed=0):
    """SO PARA DESENVOLVIMENTO: pesos log-normais com os totais reais, azimutes uniformes."""
    rng = random.Random(seed)
    out = {"synthetic": True, "source": "sintetico (totais reais, distribuicao inventada)"}
    for typ, (n, total) in TOTALS.items():
        raw = [rng.lognormvariate(0, 0.6) for _ in range(n)]
        s = sum(raw)
        ws = [max(1, round(r / s * total)) for r in raw]
        az = [rng.uniform(-FOV_DEG, FOV_DEG) for _ in range(n)]
        out[typ] = [{"id": k, "w_gf": w, "az_deg": a} for k, (w, a) in enumerate(zip(ws, az))]
    return out


def load_population(path="circuit_population.json", seed=0):
    if not path or not os.path.exists(path):
        return synthetic_population(seed)
    d = json.load(open(path))
    zs = [r["dend_lo"][2] for t in ("LC4", "LPLC2") for r in d[t] if r.get("dend_lo")]
    zmin, zmax = min(zs), max(zs)
    for t in ("LC4", "LPLC2"):
        for r in d[t]:
            if r.get("dend_lo"):
                r["az_deg"] = FOV_DEG * (2 * (r["dend_lo"][2] - zmin) / max(zmax - zmin, 1) - 1)
            else:
                r["az_deg"] = 0.0
    d["synthetic"] = False
    return d


class _Cell:
    __slots__ = ("id", "w", "az", "v", "vpre", "spk")

    def __init__(self, r):
        self.id, self.w, self.az = r["id"], r["w_gf"], math.radians(r["az_deg"])
        self.v = self.vpre = 0.0
        self.spk = False


class PopulationCircuit:
    def __init__(self, circuit_data, population, sustain_flight=True, gain=POP_GAIN):
        down = {"nodes": circuit_data["nodes"], "edges": [e for e in circuit_data["edges"] if e["target"] != "GF"]}
        self.core = GiantFiberSimulator(data=down, sustain_flight=sustain_flight)
        self.nodes = self.core.nodes
        self.threshold, self.decay = self.core.threshold, self.core.decay
        self.gain = gain
        self.synthetic = population.get("synthetic", True)
        self.cells = {t: [_Cell(r) for r in population[t]] for t in ("LC4", "LPLC2")}
        self._g_cache = {}
        self.reset()

    # --- interface compativel com GiantFiberSimulator ------------------------
    def reset(self):
        self.core.reset()
        for cs in self.cells.values():
            for c in cs:
                c.v = c.vpre = 0.0
                c.spk = False
        self.spiked = dict(self.core.spiked)
        self.v_pre = dict(self.core.v_pre)
        self.active_edges = []
        self.last_az = None

    @property
    def spike_tick(self):
        return self.core.spike_tick

    @property
    def busy(self):
        return self.core.busy

    def motor_command(self):
        return self.core.motor_command()

    # --- dinamica --------------------------------------------------------------
    def _weights(self, angles):
        key = tuple(round(a, 4) for a in angles)
        if key not in self._g_cache:
            s2 = 2 * math.radians(RF_SIGMA_DEG) ** 2
            self._g_cache[key] = {t: [[math.exp(-(a - c.az) ** 2 / s2) for a in angles] for c in cs]
                                  for t, cs in self.cells.items()}
        return self._g_cache[key]

    def step(self, tick, sectors):
        """sectors: [(angulo_rad, estimulo_LC4, estimulo_LPLC2), ...] (angulo + = esquerda)."""
        prev = {t: [c for c in cs if c.spk] for t, cs in self.cells.items()}
        gf_in = self.gain * sum(c.w for t in prev for c in prev[t])
        angles = [s[0] for s in sectors]
        G = self._weights(angles) if sectors else None
        for t, key in (("LC4", 1), ("LPLC2", 2)):
            for c, g in zip(self.cells[t], G[t] if G else [None] * len(self.cells[t])):
                # SOMA ponderada com teto. Na populacao sintetica: media -> 86% colisoes
                # (diluia objetos pequenos ~3.5x); maximo -> 39% sem falsos ou 17% com 29
                # falsos; soma foi o melhor compromisso. Ganho refeito com os pesos reais.
                inp = min(1.0, sum(gi * s[key] for gi, s in zip(g, sectors))) if g else 0.0
                c.v = c.v * self.decay + inp
                c.vpre = c.v
                c.spk = c.v >= self.threshold
                if c.spk:
                    c.v = 0.0
        self.core.step(tick, {"GF": gf_in})

        # vetor populacional (so atualiza quando ha neuronios ativos)
        act = [c for cs in self.cells.values() for c in cs if c.spk]
        if act:
            sx = sum(c.w * math.cos(c.az) for c in act)
            sy = sum(c.w * math.sin(c.az) for c in act)
            self.last_az = math.atan2(sy, sx)

        # resumo para visualizacao (mesmo formato do modelo agregado)
        self.spiked = dict(self.core.spiked)
        self.v_pre = dict(self.core.v_pre)
        self.active_edges = list(self.core.active_edges)
        for t in ("LC4", "LPLC2"):
            cs = self.cells[t]
            self.spiked[t] = any(c.spk for c in cs)
            self.v_pre[t] = max(c.vpre for c in cs) if cs else 0.0
            if prev[t]:
                self.active_edges.append((t, "GF"))
        return dict(self.spiked)

    def spiking_ids(self):
        return {t: [c.id for c in cs if c.spk] for t, cs in self.cells.items()}

    def threat_azimuth_deg(self):
        return None if self.last_az is None else math.degrees(self.last_az)
