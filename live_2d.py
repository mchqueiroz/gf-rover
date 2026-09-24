"""
Replay do rover no labirinto 2D com o cerebro da mosca ao vivo ao lado.

  python3 live_2d.py                          # janela animada (tempo real)
  python3 live_2d.py --save cerebro.gif       # grava o trecho do 1o disparo do GF
  python3 live_2d.py --seed 3 --charge 4 --explore --save out.gif --start 10 --dur 12
"""
import argparse
import math

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.gridspec import GridSpec

import sim_maze as S
from brain_view import BrainView, INK, NAVY, AMBER, SLATE, MIST, FOG, RED, style_axes


def build(r):
    fig = plt.figure(figsize=(14, 8), facecolor=INK)
    gs = GridSpec(3, 2, figure=fig, width_ratios=[1, 1.15], height_ratios=[3.3, 0.85, 0.75],
                  left=0.03, right=0.98, top=0.93, bottom=0.07, wspace=0.08, hspace=0.35)
    fig.suptitle("Circuito Giant Fiber da mosca controlando o rover · neurônios e sinapses reais (neuPrint)",
                 color=FOG, fontsize=11, x=0.03, ha="left")
    axm = fig.add_subplot(gs[:, 0])
    style_axes(axm); axm.set_aspect("equal"); axm.set_xticks([]); axm.set_yticks([])
    m = r["scenario"]["maze"]
    for a, b in m.wall_segments():
        axm.plot([a[0], b[0]], [a[1], b[1]], color=MIST, lw=2)
    axm.set_xlim(-0.2, m.w * m.cell + 0.2); axm.set_ylim(-0.2, m.h * m.cell + 0.2)
    gx, gy = m.center(r["scenario"]["goal"])
    axm.add_patch(plt.Circle((gx, gy), 0.25, color=AMBER, alpha=0.35))
    parts = {
        "trail": axm.plot([], [], color=SLATE, lw=1.2)[0],
        "rover": axm.plot([], [], marker=(3, 0, 0), ms=14, color=FOG, ls="none")[0],
        "cone": axm.plot([], [], color=AMBER, lw=0.8, alpha=0.6)[0],
        "obs": axm.add_patch(plt.Circle((0, 0), 0.15, color=RED, visible=False)),
        "label": axm.text(0.0, 1.012, "", transform=axm.transAxes, color=FOG, fontsize=9.5, va="bottom",
                          family="monospace"),
    }
    parts["title"] = f"labirinto seed {r['seed']}"
    brain = BrainView(fig, gs[0, 1], gs[1, 1], gs[2, 1])
    return fig, parts, brain


def draw(i, log, parts, brain):
    e = log[i]
    x, y, th = e["x"], e["y"], e["th"]
    lo = max(0, i - 120)
    parts["trail"].set_data([p["x"] for p in log[lo:i + 1]], [p["y"] for p in log[lo:i + 1]])
    parts["rover"].set_data([x], [y])
    parts["rover"].set_marker((3, 0, math.degrees(th) - 90))
    parts["rover"].set_color(AMBER if e["layer"] == "reflex" else FOG)
    d = e["brain"]["loom"]
    ang = math.radians(5)
    parts["cone"].set_data([x + d * math.cos(th + ang), x, x + d * math.cos(th - ang)],
                           [y + d * math.sin(th + ang), y, y + d * math.sin(th - ang)])
    parts["obs"].set_visible(bool(e["obs"]))
    if e["obs"]:
        parts["obs"].center = e["obs"]
    parts["label"].set_text(f"{parts['title']} · rover {'no REFLEXO' if e['layer'] == 'reflex' else 'navegando'}")
    brain.update(e["brain"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--charge", type=float, default=3.0)
    ap.add_argument("--explore", action="store_true")
    ap.add_argument("--save")
    ap.add_argument("--start", type=float)
    ap.add_argument("--dur", type=float, default=9.0)
    ap.add_argument("--frame", type=float, help="salva so o quadro deste instante (png)")
    a = ap.parse_args()
    if a.save or a.frame is not None:
        matplotlib.use("Agg")
    S.ACTUATOR_TAU, S.RANGE_NOISE, S.DT_JITTER = 0.3, 0.01, 0.2
    S.CHARGE_M, S.OBS_SPEED = a.charge, 0.8
    r = S.run_episode(a.seed, True, record=True, explore=a.explore)
    log = r["log"]
    first_gf = next((k for k, e in enumerate(log) if "GF" in e["brain"]["spk"]), 0)
    if a.start is None:
        i0 = max(0, first_gf - int(3 / S.DT))
    else:
        i0 = next(k for k, e in enumerate(log) if e["t"] >= a.start)
    i1 = min(len(log), i0 + int(a.dur / S.DT)) if (a.save or a.start is not None) else len(log)

    fig, parts, brain = build(r)
    if a.frame is not None:
        k = next(k for k, e in enumerate(log) if e["t"] >= a.frame) if a.frame >= 0 else first_gf + 2
        for j in range(max(0, k - 90), k + 1):
            draw(j, log, parts, brain)
        fig.savefig(a.save or "frame.png", dpi=90, facecolor=INK)
        return
    anim = FuncAnimation(fig, lambda k: draw(k, log, parts, brain), frames=range(i0, i1),
                         interval=1000 * S.DT, blit=False, repeat=False)
    if a.save:
        anim.save(a.save, writer="pillow", fps=int(1 / S.DT), dpi=70, savefig_kwargs={"facecolor": INK})
        print(f"salvo {a.save} ({i1 - i0} quadros)")
    else:
        plt.show()


if __name__ == "__main__":
    main()
