"""
Simulador do Giant Fiber System (GFS) da Drosophila -- circuito de escape
visual (Card & Dickinson 2008; von Reyn et al. 2014; Ache et al. 2019).

Pipeline:
    bbox do YOLO -> estimulo (LC4, LPLC2) -> LIF sobre o grafo real -> comando

Mudancas v2 (auditoria):
  - Estimulo usa expansao RELATIVA (dw/dt)/w, que e 1/tempo-ate-colisao
    (tau), invariante a escala/distancia focal. Antes usava px/s absolutos.
  - LPLC2 so responde enquanto o objeto se EXPANDE (e seletivo a looming,
    nao a tamanho estatico). Antes, objeto parado perto disparava escape.
  - Ganho sensorial escolhido para que um unico spike de UM canal nao
    dispare o GF: e preciso somar LC4+LPLC2 (ou somacao temporal), que e o
    achado central de Ache et al. 2019.
  - Escape e um padrao motor fixo: salto (N ticks) SEGUIDO de voo (M ticks),
    com refratario -- nao e sobrescrito nem re-disparado no meio.
"""

import json

# --- Camada sensorial -------------------------------------------------------
REL_EXPANSION_MAX = 2.0     # 1/s  -> tau = 0.5 s satura o LC4
LPLC2_SIZE_REF_PX = 400.0   # tamanho angular de referencia (px)
EXPANSION_GATE = 0.05       # 1/s  abaixo disso o objeto nao esta "se aproximando"


def looming_stimulus_from_rel(rel, bbox_width):
    """rel = expansao relativa (1/s), ja descontada do movimento proprio se for o caso."""
    if rel <= EXPANSION_GATE:
        return {"LC4": 0.0, "LPLC2": 0.0}
    return {"LC4": min(rel / REL_EXPANSION_MAX, 1.0),
            "LPLC2": min(bbox_width / LPLC2_SIZE_REF_PX, 1.0)}


def looming_stimulus_from_bbox(bbox_width_now, bbox_width_prev, frame_dt=1 / 15):
    """
    Converte larguras consecutivas da bbox em estimulo para os dois canais.
      LC4   ~ velocidade de expansao relativa (dw/dt)/w = 1/tau
      LPLC2 ~ tamanho angular, mas so enquanto o objeto se expande
    """
    w = max(bbox_width_now, 1e-6)
    rel = (bbox_width_now - bbox_width_prev) / frame_dt / w
    return looming_stimulus_from_rel(rel, bbox_width_now)


# --- Circuito ---------------------------------------------------------------
# contagens sensoriais usam o ganho sensorial; as motoras (manc_count_relay) sao reles 1:1
REAL_SYNAPSE_COUNT_QUALITIES = {"em_synapse_count", "neuprint_live_query"}


class GiantFiberSimulator:
    # Ver calibrate_search.py. Restricao: max(peso_canal) * SENSORY_GAIN < THRESHOLD
    SENSORY_GAIN = 1.0 / 6000.0
    RELAY_GAIN = 2.0
    THRESHOLD = 0.5
    DECAY = 0.5

    def __init__(self, json_path="gf_circuit.json", data=None,
                 sensory_gain=None, relay_gain=None, threshold=None, decay=None,
                 jump_ticks=3, flight_ticks=10, refractory_ticks=5,
                 sustain_flight=False, max_flight_ticks=90):
        if data is None:
            with open(json_path) as f:
                data = json.load(f)
        self.nodes = data["nodes"]
        self.edges = data["edges"]
        self.sensory_gain = self.SENSORY_GAIN if sensory_gain is None else sensory_gain
        self.relay_gain = self.RELAY_GAIN if relay_gain is None else relay_gain
        self.threshold = self.THRESHOLD if threshold is None else threshold
        self.decay = self.DECAY if decay is None else decay
        self.jump_ticks = jump_ticks
        self.flight_ticks = flight_ticks
        self.refractory_ticks = refractory_ticks
        # Extensao de engenharia (nao e biologia): se o TTMn dispara de novo
        # durante o voo, o voo e prolongado -- fuga enquanto a ameaca persiste.
        self.sustain_flight = sustain_flight
        self.max_flight_ticks = max_flight_ticks
        self.reset()

    def reset(self):
        self.potential = {n: 0.0 for n in self.nodes}
        self.spiked = {n: False for n in self.nodes}
        self.spike_tick = {n: None for n in self.nodes}
        self._program = []        # fila do padrao motor fixo
        self.active_edges, self.v_pre = [], {n: 0.0 for n in self.nodes}
        self._refractory = 0
        self._flight_used = 0

    def _gain(self, edge):
        if edge["data_quality"] in REAL_SYNAPSE_COUNT_QUALITIES:
            return self.sensory_gain
        return self.relay_gain

    def step(self, tick, stimulus):
        prev = dict(self.spiked)
        incoming = {n: 0.0 for n in self.nodes}
        for e in self.edges:
            if prev.get(e["source"]):
                incoming[e["target"]] += e["weight"] * self._gain(e)

        # para visualizacao: sinapses que transmitiram neste passo e potencial antes do reset
        self.active_edges = [(e["source"], e["target"]) for e in self.edges if prev.get(e["source"])]
        self.v_pre = {}
        for n in self.nodes:
            self.potential[n] = self.potential[n] * self.decay + incoming[n] + stimulus.get(n, 0.0)
            self.v_pre[n] = self.potential[n]
            self.spiked[n] = self.potential[n] >= self.threshold
            if self.spiked[n]:
                self.potential[n] = 0.0
                if self.spike_tick[n] is None:
                    self.spike_tick[n] = tick

        # Avanca o programa motor em andamento
        if self._program:
            self._program.pop(0)
            if not self._program:
                self._refractory = self.refractory_ticks
        elif self._refractory > 0:
            self._refractory -= 1

        # TTMn inicia o padrao fixo completo (salto -> voo), se nao estiver ocupado
        if self.spiked.get("TTMn") and not self._program and self._refractory == 0:
            self._program = ["evade_sharp"] * self.jump_ticks + ["retreat_sustained"] * self.flight_ticks
            self._flight_used = self.flight_ticks
        elif (self.sustain_flight and self.spiked.get("TTMn") and self._program
              and self._program[0] == "retreat_sustained" and self._flight_used < self.max_flight_ticks):
            extra = min(self.flight_ticks, self.max_flight_ticks - self._flight_used)
            self._program += ["retreat_sustained"] * extra
            self._flight_used += extra

        return dict(self.spiked)

    def motor_command(self):
        return self._program[0] if self._program else "hold"

    @property
    def busy(self):
        return bool(self._program)


# --- Ponte para o protocolo do rover LAFVIN (gear-ai-rover) ------------------
# Frames JSON {"N": id_do_comando, "H": handle, "D1": .., "D2": ..}
# N=102 = Joystick/Manual (D1 = direcao 1-9 estilo numpad, D2 = velocidade)
JOYSTICK_CMD = 102
DIRECTION_MAP = {"evade_sharp": 2, "retreat_sustained": 2, "hold": 5}  # VERIFICAR no firmware
SPEED_MAP = {"evade_sharp": 80, "retreat_sustained": 55, "hold": 0}   # faixa do prototipo: 30-80


def motor_command_to_tcp_payload(command, seq=0):
    """N e SEMPRE o id do comando (102). O contador vai no handle H."""
    return {
        "N": JOYSTICK_CMD,
        "H": str(seq),
        "D1": DIRECTION_MAP.get(command, 5),
        "D2": SPEED_MAP.get(command, 0),
    }


if __name__ == "__main__":
    sim = GiantFiberSimulator("gf_circuit.json")
    print("--- LC4+LPLC2 juntos ---")
    for t in range(6):
        sim.step(t, {"LC4": 1.0, "LPLC2": 1.0} if t == 0 else {})
        print(t, [n for n, s in sim.spiked.items() if s], sim.motor_command())
