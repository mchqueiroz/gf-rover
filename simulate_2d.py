"""
Simulacao cinemática 2D (sem motor de física rígida completo -- roda
instantaneamente em qualquer maquina, so numpy/matplotlib) do rover se
aproximando de um obstaculo, com a camera projetando o obstaculo como uma
bounding box cuja largura cresce por perspectiva de camera pinhole -- o
mesmo "looming" que dispara o circuito real do Giant Fiber.

Isso testa a MESMA logica de controle (GiantFiberSimulator) que vai rodar
no rover de verdade, sem precisar do hardware nem de um motor de fisica
pesado (PyBullet/Gazebo). Para fisica rigida completa + sensores realistas,
ver o pacote ROS 2 + Gazebo em ros2_ws/ (roda na sua maquina).
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation

from connectome_sim import GiantFiberSimulator, looming_stimulus_from_bbox

# --- Parametros do "mundo" ---
FPS = 15
DT = 1 / FPS
OBSTACLE_REAL_WIDTH_M = 0.5      # largura real do obstaculo (ex.: uma caixa, uma perna de mesa)
FOCAL_LENGTH_PX = 600             # aproximacao da camera do ESP32-CAM (calibrar depois com fotos reais)
CRUISE_SPEED_MPS = 0.6            # velocidade de cruzeiro do rover se aproximando
EVADE_SPEED_MPS = -0.9            # velocidade durante evade_sharp (re rapida)
RETREAT_SPEED_MPS = -0.5          # velocidade durante retreat_sustained (re sustentada)
MIN_DISTANCE_M = 0.05             # distancia minima (evita divisao por zero / colisao)


def bbox_width_from_distance(distance_m):
    distance_m = max(distance_m, MIN_DISTANCE_M)
    return (OBSTACLE_REAL_WIDTH_M * FOCAL_LENGTH_PX) / distance_m


def rodar_simulacao(distancia_inicial_m=3.0, n_frames=120):
    sim = GiantFiberSimulator("gf_circuit.json")
    sim.reset()

    distancias = [distancia_inicial_m]
    bboxes = []
    comandos = []
    velocidades = []

    distancia = distancia_inicial_m
    prev_bbox = bbox_width_from_distance(distancia)

    for t in range(n_frames):
        bbox = bbox_width_from_distance(distancia)
        stim = looming_stimulus_from_bbox(bbox, prev_bbox, frame_dt=DT)
        sim.step(t, stim)
        cmd = sim.motor_command()

        velocidade = {
            "evade_sharp": EVADE_SPEED_MPS,
            "retreat_sustained": RETREAT_SPEED_MPS,
            "hold": CRUISE_SPEED_MPS,
        }[cmd]

        distancia = max(distancia - velocidade * DT, MIN_DISTANCE_M)

        bboxes.append(bbox)
        comandos.append(cmd)
        velocidades.append(velocidade)
        distancias.append(distancia)
        prev_bbox = bbox

    return {
        "distancias": np.array(distancias[:-1]),
        "bboxes": np.array(bboxes),
        "comandos": comandos,
        "velocidades": np.array(velocidades),
        "gf_spike_tick": sim.spike_tick["GF"],
        "ttmn_spike_tick": sim.spike_tick["TTMn"],
        "dlmn_spike_tick": sim.spike_tick["DLMn"],
    }


def plotar_resultado(resultado, caminho_saida="simulacao_2d.png"):
    t = np.arange(len(resultado["distancias"])) * DT
    cmd_num = {"hold": 0, "evade_sharp": 1, "retreat_sustained": 0.5}
    cmds_y = [cmd_num[c] for c in resultado["comandos"]]

    fig, axs = plt.subplots(3, 1, figsize=(9, 7), sharex=True)

    axs[0].plot(t, resultado["distancias"], color="#0B2138")
    axs[0].set_ylabel("distância (m)")
    axs[0].axhline(0, color="red", ls="--", lw=0.7)
    axs[0].set_title("Simulação cinemática: rover se aproximando do obstáculo")

    axs[1].plot(t, resultado["bboxes"], color="#FF7A2F")
    axs[1].set_ylabel("bbox (px)")

    axs[2].step(t, cmds_y, where="post", color="#5A6B7A")
    axs[2].set_yticks([0, 0.5, 1])
    axs[2].set_yticklabels(["hold", "retreat", "evade"])
    axs[2].set_ylabel("comando")
    axs[2].set_xlabel("tempo (s)")

    if resultado["gf_spike_tick"] is not None:
        t_spike = resultado["gf_spike_tick"] * DT
        for ax in axs:
            ax.axvline(t_spike, color="red", ls=":", lw=1)
        axs[0].annotate(f"GF dispara ({t_spike*1000:.0f}ms)", xy=(t_spike, axs[0].get_ylim()[1]*0.9),
                         color="red", fontsize=8)

    plt.tight_layout()
    plt.savefig(caminho_saida, dpi=130)
    print(f"Gráfico salvo em {caminho_saida}")


def animar_resultado(resultado, caminho_saida="simulacao_2d.gif"):
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.set_xlim(-0.5, max(resultado["distancias"]) + 0.5)
    ax.set_ylim(-1, 1)
    ax.axis("off")

    obstaculo = plt.Circle((0, 0), 0.15, color="#5A6B7A")
    ax.add_patch(obstaculo)
    rover_patch, = ax.plot([], [], marker=">", markersize=20, color="#0B2138")
    texto = ax.text(0.02, 0.85, "", transform=ax.transAxes, fontsize=10, family="monospace")

    def init():
        rover_patch.set_data([resultado["distancias"][0]], [0])
        return rover_patch, texto

    def update(frame):
        d = resultado["distancias"][frame]
        cmd = resultado["comandos"][frame]
        cor = {"hold": "#0B2138", "evade_sharp": "#FF7A2F", "retreat_sustained": "#FF7A2F"}[cmd]
        rover_patch.set_data([d], [0])
        rover_patch.set_color(cor)
        texto.set_text(f"t={frame*DT:.2f}s  dist={d:.2f}m  cmd={cmd}")
        return rover_patch, texto

    ani = animation.FuncAnimation(fig, update, frames=len(resultado["distancias"]),
                                   init_func=init, blit=True, interval=1000 / FPS)
    ani.save(caminho_saida, writer="pillow", fps=FPS)
    plt.close(fig)
    print(f"Animação salva em {caminho_saida}")


if __name__ == "__main__":
    print("=== Simulação: obstáculo a 3m, rover cruzeiro 0.6 m/s ===")
    resultado = rodar_simulacao(distancia_inicial_m=3.0, n_frames=120)
    print(f"GF disparou no frame {resultado['gf_spike_tick']} "
          f"(distância nesse ponto: {resultado['distancias'][resultado['gf_spike_tick']]:.2f}m)"
          if resultado["gf_spike_tick"] is not None else "GF não disparou")
    plotar_resultado(resultado, "simulacao_2d.png")
    animar_resultado(resultado, "simulacao_2d.gif")
