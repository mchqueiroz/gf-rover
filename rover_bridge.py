"""
Ponte GiantFiberSimulator -> rover LAFVIN via TCP.

Correcoes v2 (auditoria):
  - N do frame e sempre 102 (Joystick); antes ia o numero do tick, que o
    firmware interpretaria como outro comando (ex.: N=5/6 = servo).
  - Envia STOP ao voltar para "hold" (antes o ultimo comando de re ficava
    ativo indefinidamente).
  - Suaviza a bbox (media movel exponencial) antes de derivar -- jitter do
    YOLO gera falsos picos de expansao.
  - Usa o dt real entre frames, nao 1/15 fixo.
  - Heartbeat periodico (o firmware tem watchdog de 2 s).
  - Com dry_run=False, em qualquer erro/Ctrl+C manda STOP antes de fechar.

ANTES DO HARDWARE: ajuste HOST/PORT, confirme no firmware que D1=2 e re e
D1=5 e parado, e teste com as rodas no ar.
"""
import json, socket, time
from connectome_sim import GiantFiberSimulator, looming_stimulus_from_bbox, motor_command_to_tcp_payload

ROVER_HOST = "192.168.4.1"   # AJUSTAR
ROVER_PORT = 8888            # AJUSTAR
EMA_ALPHA = 0.5              # 1 = sem suavizacao
HEARTBEAT_S = 0.5


class RoverBridge:
    def __init__(self, host=ROVER_HOST, port=ROVER_PORT, dry_run=True):
        self.host, self.port, self.dry_run = host, port, dry_run
        self.sock, self.seq, self.last_sent, self.last_tx = None, 0, None, 0.0

    def connect(self):
        if not self.dry_run:
            self.sock = socket.create_connection((self.host, self.port), timeout=3.0)

    def send(self, command, force=False):
        now = time.monotonic()
        if command == self.last_sent and not force and now - self.last_tx < HEARTBEAT_S:
            return
        payload = motor_command_to_tcp_payload(command, seq=self.seq)
        self.seq += 1
        if self.dry_run:
            if command != self.last_sent:
                print(f"[dry_run] {command:18s} {payload}")
        else:
            self.sock.sendall(json.dumps(payload).encode())
        self.last_sent, self.last_tx = command, now

    def stop_and_close(self):
        try:
            self.send("hold", force=True)
        finally:
            if self.sock:
                self.sock.close()


def run_loop(frames, dry_run=True):
    """frames: iteravel de (largura_bbox_px, timestamp_s) vindos do YOLO."""
    sim, bridge = GiantFiberSimulator("gf_circuit.json"), RoverBridge(dry_run=dry_run)
    bridge.connect()
    w_s = prev_w = prev_t = None
    try:
        for t, (w, ts) in enumerate(frames):
            w_s = w if w_s is None else EMA_ALPHA * w + (1 - EMA_ALPHA) * w_s
            dt = (ts - prev_t) if prev_t is not None else 1 / 15
            stim = looming_stimulus_from_bbox(w_s, prev_w if prev_w is not None else w_s, max(dt, 1e-3))
            sim.step(t, stim)
            bridge.send(sim.motor_command())
            prev_w, prev_t = w_s, ts
    finally:
        bridge.stop_and_close()


if __name__ == "__main__":
    from scenarios import sequencia, DT
    ws, _ = sequencia(3.0, 1.5, 2.5)
    ws += [ws[-1]] * 30   # objeto para: o rover deve voltar a STOP
    run_loop(((w, i * DT) for i, w in enumerate(ws)), dry_run=True)
