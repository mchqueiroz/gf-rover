"""
Gera sequencias sinteticas de bounding box (como se fossem saida do YOLO)
para validar looming_stimulus_from_bbox() e o GiantFiberSimulator ANTES de
ter o rover em maos. Quando o rover estiver disponivel, troque a fonte dos
bbox por leitura real do stream da ESP32-CAM + YOLO (ver rover_bridge.py).
"""

from connectome_sim import GiantFiberSimulator, looming_stimulus_from_bbox


def gerar_sequencia_looming(largura_inicial, largura_final, n_frames, fps=15):
    """Objeto se aproximando de forma constante -- largura da bbox cresce
    linearmente de largura_inicial ate largura_final ao longo de n_frames."""
    passo = (largura_final - largura_inicial) / max(n_frames - 1, 1)
    return [largura_inicial + passo * i for i in range(n_frames)], 1 / fps


def rodar_cenario(nome, larguras, dt, sim):
    print(f"\n=== {nome} ===")
    sim.reset()
    prev_w = larguras[0]
    for t, w in enumerate(larguras):
        estimulo = looming_stimulus_from_bbox(w, prev_w, frame_dt=dt)
        spikes = sim.step(t, estimulo)
        ativos = [n for n, s in spikes.items() if s]
        cmd = sim.motor_command()
        print(f"t={t:2d}  bbox_w={w:6.1f}px  LC4={estimulo['LC4']:.2f} "
              f"LPLC2={estimulo['LPLC2']:.2f}  ativos={ativos}  comando={cmd}")
        prev_w = w
    if sim.spike_tick["GF"] is not None:
        print(f"--> GF disparou no frame {sim.spike_tick['GF']} "
              f"(latencia = {sim.spike_tick['GF'] * dt * 1000:.0f} ms)")
    else:
        print("--> GF nao disparou (sem escape) neste cenario")


if __name__ == "__main__":
    sim = GiantFiberSimulator("gf_circuit.json")

    # Cenario 1: objeto grande se aproximando rapido (colisao iminente)
    larguras, dt = gerar_sequencia_looming(50, 380, n_frames=10, fps=15)
    rodar_cenario("Colisao rapida (objeto grande, se aproxima rapido)", larguras, dt, sim)

    # Cenario 2: objeto pequeno, longe, quase parado -- nao deveria disparar
    larguras, dt = gerar_sequencia_looming(20, 40, n_frames=10, fps=15)
    rodar_cenario("Objeto distante e lento (nao deveria disparar escape)", larguras, dt, sim)

    # Cenario 3: objeto medio se aproximando em ritmo moderado -- caso limite
    larguras, dt = gerar_sequencia_looming(60, 200, n_frames=10, fps=15)
    rodar_cenario("Aproximacao moderada (caso limite -- ajuste fino de calibracao aqui)", larguras, dt, sim)

    print(
        "\nSe o Cenario 3 disparar tarde demais ou nao disparar, ajuste os "
        "divisores 400.0 (LPLC2) e 800.0 (LC4) em looming_stimulus_from_bbox() "
        "-- valores mais baixos = mais sensivel."
    )
