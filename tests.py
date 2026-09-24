"""Testes de regressao. Rode: python3 tests.py"""
import json
from connectome_sim import (GiantFiberSimulator, looming_stimulus_from_bbox,
                            motor_command_to_tcp_payload)
from scenarios import CENARIOS, sequencia, deve_escapar, DT

DATA = json.load(open("gf_circuit.json"))


def rodar(ws):
    s = GiantFiberSimulator(data=DATA)
    prev = ws[0]
    for t, w in enumerate(ws):
        s.step(t, looming_stimulus_from_bbox(w, prev, DT))
        prev = w
    return s


def test_um_canal_sozinho_nao_dispara_gf():
    for canal in ["LC4", "LPLC2"]:
        s = GiantFiberSimulator(data=DATA)
        s.step(0, {canal: 1.0}); s.step(1, {}); s.step(2, {})
        assert s.spike_tick["GF"] is None, f"{canal} sozinho disparou o GF"


def test_os_dois_canais_juntos_disparam_gf():
    s = GiantFiberSimulator(data=DATA)
    s.step(0, {"LC4": 1.0, "LPLC2": 1.0}); s.step(1, {})
    assert s.spike_tick["GF"] == 1


def test_objeto_parado_nao_gera_estimulo():
    assert looming_stimulus_from_bbox(300, 300) == {"LC4": 0.0, "LPLC2": 0.0}


def test_salto_dura_jump_ticks_e_depois_voo():
    s = GiantFiberSimulator(data=DATA, jump_ticks=3, flight_ticks=4)
    cmds = []
    for t in range(12):
        s.step(t, {"LC4": 1.0, "LPLC2": 1.0} if t == 0 else {})
        cmds.append(s.motor_command())
    i = cmds.index("evade_sharp")
    assert cmds[i:i + 3] == ["evade_sharp"] * 3
    assert cmds[i + 3:i + 7] == ["retreat_sustained"] * 4
    assert cmds[i + 7] == "hold"


def test_payload_usa_id_de_comando_102():
    p = motor_command_to_tcp_payload("evade_sharp", seq=6)
    assert p["N"] == 102, "N deve ser o ID do comando, nao o contador"
    assert 30 <= p["D2"] <= 80


def test_payload_hold_para_o_rover():
    assert motor_command_to_tcp_payload("hold")["D2"] == 0


def test_cenarios_fisicos():
    for nome, d0, v, dur, esperado in CENARIOS:
        ws, taus = sequencia(d0, v, dur)
        assert deve_escapar(taus) == esperado, f"rotulo inconsistente em {nome}"
        s = rodar(ws)
        assert (s.spike_tick["GF"] is not None) == esperado, f"cenario {nome} falhou"



def test_labirintos_tem_solucao():
    from maze import build_scenario
    for seed in range(15):
        assert build_scenario(seed=seed)["path"] is not None


def test_copia_eferente_paredes_nao_disparam_reflexo():
    from sim_maze import run_episode
    for seed in (3, 7):
        r = run_episode(seed, True, intruders=False)
        assert r["reached"], f"seed {seed} nao chegou"
        assert r["gf_triggers"] == 0, f"seed {seed}: {r['gf_triggers']} disparos contra paredes"


def test_reflexo_evita_intruso_curto():
    import sim_maze
    sim_maze.CHARGE_M, sim_maze.OBS_SPEED = 2.0, 0.8
    on, off = sim_maze.run_episode(7, True), sim_maze.run_episode(7, False)
    assert off["collisions"] > 0 and on["collisions"] < off["collisions"]



def test_mapeamento_descobre_paredes_certas():
    """Tudo que o rover marcou ao explorar tem que bater com o labirinto real."""
    from sim_maze import run_episode
    r = run_episode(7, True, intruders=False, explore=True, record=True)
    assert r["reached"]
    m, k = r["scenario"]["maze"], r["known_map"]
    for (a, b), st in k.edges.items():
        assert (st == 1) == m.connected(a, b), f"passagem {a}-{b} mapeada errado"


def test_fuga_planejada_comeca_para_tras():
    """Fuga planejada (smart_escape=True): o primeiro movimento e de re, nunca girar parado."""
    import json
    from maze import build_scenario
    from planner import KnownMaze
    from layered_controller import LayeredController
    sc = build_scenario(seed=7)
    m = sc["maze"]
    ctrl = LayeredController(KnownMaze(m.w, m.h, m.cell, truth=m), sc["start"], sc["goal"],
                             json.load(open("gf_circuit.json")), smart_escape=True)
    x, y = m.center(sc["path"][2])
    ctrl._start_flee(x, y, 0.0)
    if ctrl.flee:
        (fx, fy) = ctrl.flee.pts[1]
        assert fx <= x + 1e-6, "fuga nao comecou para tras"


def test_fuga_padrao_e_re_reta_sem_girar():
    """Padrao v7: enquanto o GF comanda a fuga, o rover so da re em linha reta (w = 0)."""
    from maze import build_scenario
    from planner import KnownMaze
    from layered_controller import LayeredController
    sc = build_scenario(seed=7)
    m = sc["maze"]
    ctrl = LayeredController(KnownMaze(m.w, m.h, m.cell, truth=m), sc["start"], sc["goal"], DATA)
    x, y = m.center(sc["path"][2])
    ctrl._start_flee(x, y, 0.0)
    assert ctrl.flee is None, "padrao nao deveria planejar rota de fuga"
    ctrl.gf._program = ["evade_sharp"] * 3 + ["retreat_sustained"] * 10
    for _ in range(12):
        v, w, _ = ctrl.update(x, y, 0.0, front_dist=5.0, back_dist=5.0)
        assert v < 0 and w == 0, f"fuga deveria ser re reta: v={v}, w={w}"


def test_voo_sustentado_dura_enquanto_a_ameaca_persiste():
    """Com a ameaca presente, o voo sustentado mantem a re por mais tempo que o padrao fixo."""
    def primeira_fuga(sustain):
        s = GiantFiberSimulator(data=DATA, sustain_flight=sustain)
        n, comecou = 0, False
        for t in range(120):
            s.step(t, {"LC4": 1.0, "LPLC2": 1.0})
            if s.busy:
                comecou, n = True, n + 1
            elif comecou:
                break
        return n
    com, sem = primeira_fuga(True), primeira_fuga(False)
    assert com > sem, f"sustento nao prolongou a fuga ({com} x {sem} ticks)"


def test_populacao_real_tem_contagens_do_hemibrain():
    from population_sim import load_population, TOTALS
    p = load_population("circuit_population.json")
    assert not p["synthetic"], "circuit_population.json ausente: caiu no sintetico"
    for typ, (n, total) in TOTALS.items():
        assert len(p[typ]) == n, f"{typ}: {len(p[typ])} neuronios, esperado {n}"
        assert sum(r["w_gf"] for r in p[typ]) == total, f"{typ}: soma de sinapses errada"


def test_populacional_paredes_nao_disparam_e_ablacao_dispara():
    """Com copia eferente: 0 disparos contra paredes. Sem ela (ablacao): o reflexo dispara."""
    from sim_maze import run_episode
    on = run_episode(3, True, intruders=False, population="real")
    off = run_episode(3, True, intruders=False, population="real", efference=False)
    assert on["reached"] and on["gf_triggers"] == 0, f"{on['gf_triggers']} disparos contra paredes"
    assert off["gf_triggers"] > 10, "sem copia eferente deveria disparar contra as paredes"


def test_populacional_evita_intruso_curto():
    import sim_maze
    sim_maze.CHARGE_M, sim_maze.OBS_SPEED = 2.0, 0.8
    on, off = sim_maze.run_episode(7, True, population="real"), sim_maze.run_episode(7, False)
    assert off["collisions"] > 0 and on["collisions"] < off["collisions"]


if __name__ == "__main__":
    falhas = 0
    for nome, fn in list(globals().items()):
        if nome.startswith("test_"):
            try:
                fn(); print(f"[OK]   {nome}")
            except AssertionError as e:
                falhas += 1; print(f"[FALHA] {nome}: {e}")
    print(f"\n{'TODOS PASSARAM' if not falhas else f'{falhas} FALHA(S)'}")
    raise SystemExit(1 if falhas else 0)
