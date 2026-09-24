"""
Cenarios FISICOS de aproximacao (camera pinhole): largura da bbox = W*f/d.
Rotulo: deveria escapar se o tempo-ate-colisao (tau = d/v) cai abaixo de
TAU_ESCAPE dentro da janela. Substitui os cenarios antigos com bbox linear.
"""
FPS = 15
DT = 1 / FPS
OBJ_W_M = 0.5
FOCAL_PX = 600.0
TAU_ESCAPE = 1.0     # s: abaixo disso, ameaca iminente
MIN_D = 0.05


def bbox(d):
    return OBJ_W_M * FOCAL_PX / max(d, MIN_D)


def sequencia(d0, v, dur_s):
    """v > 0 aproxima, v < 0 afasta, v = 0 parado. Retorna (larguras, taus)."""
    ws, taus = [], []
    for i in range(int(dur_s * FPS)):
        d = max(d0 - v * i * DT, MIN_D)
        ws.append(bbox(d))
        taus.append(d / v if v > 0 else float("inf"))
        if d <= MIN_D:
            break
    return ws, taus


CENARIOS = [
    # nome,                     d0,  v,    dur, deveria_escapar
    ("colisao_rapida",          3.0, 1.5,  2.5, True),
    ("aproximacao_cruzeiro",    3.0, 0.6,  5.0, True),
    ("objeto_proximo_rapido",   1.0, 1.0,  1.0, True),
    ("parado_perto",            0.6, 0.0,  3.0, False),
    ("parado_longe",            3.0, 0.0,  3.0, False),
    ("afastando",               1.0, -0.8, 3.0, False),
    ("lento_e_longe",           5.0, 0.2,  3.0, False),
]


def deve_escapar(taus):
    return min(taus) < TAU_ESCAPE
