"""
Painel do cerebro da mosca em tempo real (matplotlib). Usado pelo replay 2D
(live_2d.py) e pela janela ao vivo do Gazebo (no brain_monitor do ROS 2).

  - Grafo: neuronios reais do circuito Giant Fiber. Preenchimento = potencial
    de membrana (ate o limiar); flash = disparo; sinapse acesa = transmitiu
    um disparo neste passo. Espessura = numero de sinapses (neuPrint).
  - Raster: historico de disparos de cada neuronio.
  - Tracos: potencial do GF contra o limiar e o estimulo de LC4/LPLC2.

Entrada por passo: dict de LayeredController.brain_state().
"""

import math
from collections import deque

import matplotlib.patches as mpatches
from matplotlib.colors import LinearSegmentedColormap

INK, NAVY, AMBER, SLATE, MIST, FOG, RED = "#081726", "#0B2138", "#FF7A2F", "#5A6B7A", "#AEBAC4", "#EDF1F4", "#E5484D"
NEURONS = ["LC4", "LPLC2", "GF", "TTMn", "PSI", "DLMn"]
OX = 7.5   # grafo a direita; coluna de status a esquerda
POS = {k: (x + OX, y) for k, (x, y) in {
    "Laser": (5, 9.4), "Eferente": (5, 8.1), "LC4": (1.3, 6.1), "LPLC2": (8.7, 6.1),
    "GF": (5, 4.2), "TTMn": (1.3, 2.2), "PSI": (8.7, 2.6), "DLMn": (8.7, 0.7)}.items()}
ROLE = {"LC4": "velocidade", "LPLC2": "tamanho", "GF": "giant fiber", "TTMn": "salto", "PSI": "relé", "DLMn": "voo"}
SYNAPSES = {("LC4", "GF"): 2283, ("LPLC2", "GF"): 1471, ("GF", "TTMn"): 285, ("GF", "PSI"): 156, ("PSI", "DLMn"): None}
MODE_LABEL = {"nav": "NAVEGAÇÃO", "flee": "FUGA (reflexo)", "wait": "ESPERA"}
R = 0.78


def _blend(c1, c2, f):
    f = max(0.0, min(1.0, f))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(a[k] + (b[k] - a[k]) * f):02x}" for k in range(3))


def style_axes(ax):
    ax.set_facecolor(INK)
    for sp in ax.spines.values():
        sp.set_color(SLATE)
    ax.tick_params(colors=MIST, labelsize=8)


class BrainView:
    def __init__(self, fig, spec_graph, spec_raster, spec_trace, window_s=6.0, rate_hz=15):
        self.n_hist = int(window_s * rate_hz)
        self.window_s = window_s
        self.hist = deque(maxlen=self.n_hist)
        self.flash = {n: 0 for n in NEURONS}

        # --- grafo ---
        ax = self.ax = fig.add_subplot(spec_graph)
        ax.set_facecolor(INK); ax.set_xlim(0, 18); ax.set_ylim(-0.3, 10); ax.axis("off"); ax.set_aspect("equal")
        self.status = ax.text(0.1, 9.9, "", color=FOG, fontsize=10.5, va="top", family="monospace", linespacing=1.6)
        self.status2 = ax.text(0.1, 6.3, "", color=MIST, fontsize=9, va="top", family="monospace", linespacing=1.7)
        ax.text(0.1, 0.0, "preenchimento = potencial de membrana\nanel = disparo\n"
                "sinapse laranja = transmitindo agora\nespessura = nº de sinapses (neuPrint)",
                color=SLATE, fontsize=7.5, va="bottom", linespacing=1.6)

        def edge(a, b, **kw):
            (x1, y1), (x2, y2) = POS[a], POS[b]
            d = math.hypot(x2 - x1, y2 - y1)
            ux, uy = (x2 - x1) / d, (y2 - y1) / d
            return ax.annotate("", xy=(x2 - ux * R, y2 - uy * R), xytext=(x1 + ux * R, y1 + uy * R),
                               arrowprops=dict(arrowstyle="-|>", mutation_scale=12, **kw))

        for name, label in (("Laser", "laser (cone ±5°)"), ("Eferente", "cópia eferente")):
            x, y = POS[name]
            ax.add_patch(mpatches.FancyBboxPatch((x - 1.35, y - 0.38), 2.7, 0.76, boxstyle="round,pad=0.02",
                                                 fc=NAVY, ec=SLATE, lw=1))
            ax.text(x, y, label, color=MIST, ha="center", va="center", fontsize=8)
        edge("Laser", "Eferente", color=SLATE, lw=1)
        self.stim_edges = {n: edge("Eferente", n, color=SLATE, lw=1, linestyle="--") for n in ("LC4", "LPLC2")}

        self.syn = {}
        wmax = math.log10(2283)
        for (a, b), w in SYNAPSES.items():
            lw = 1.2 + 3.0 * math.log10(w) / wmax if w else 1.2
            art = edge(a, b, color=SLATE, lw=lw, linestyle="-" if w else (0, (3, 2)))
            self.syn[(a, b)] = (art, lw)
        ax.text(OX + 2.7, 4.75, "2.283 sinapses", color=MIST, fontsize=7.5, ha="right", va="top")
        ax.text(OX + 7.3, 4.75, "1.471 sinapses", color=MIST, fontsize=7.5, ha="left", va="top")
        ax.text(OX + 5.0, 2.75, "tracejado: conexão\nsem contagem", color=SLATE, fontsize=6.5, ha="center", va="center")

        self.circ, self.vtxt, self.ring = {}, {}, {}
        for n in NEURONS:
            x, y = POS[n]
            self.ring[n] = ax.add_patch(mpatches.Circle((x, y), R + 0.22, fc="none", ec=AMBER, lw=2, alpha=0))
            self.circ[n] = ax.add_patch(mpatches.Circle((x, y), R, fc=NAVY, ec=MIST, lw=1.2))
            ax.text(x, y + 0.2, n, color=FOG, ha="center", va="center", fontsize=9, weight="bold", zorder=5)
            ax.text(x, y - 0.25, ROLE[n], color=MIST, ha="center", va="center", fontsize=6.5, zorder=5)
            left = x < OX + 5
            self.vtxt[n] = ax.text(x + (-1 if left else 1) * (R + 0.2), y, "", color=MIST, fontsize=8,
                                   ha="right" if left else "left", va="center", family="monospace")
        ax.text(POS["TTMn"][0], POS["TTMn"][1] - 1.25, "→ ré imediata", color=MIST, ha="center", fontsize=7.5)
        ax.text(POS["DLMn"][0] - 1.1, POS["DLMn"][1], "fuga pela →\nrota lateral", color=MIST, ha="right",
                va="center", fontsize=7.5)

        # --- raster ---
        axr = self.axr = fig.add_subplot(spec_raster)
        style_axes(axr)
        axr.set_ylim(-0.6, len(NEURONS) - 0.4)
        axr.set_yticks(range(len(NEURONS)))
        axr.set_yticklabels(NEURONS[::-1], color=FOG, fontsize=8)
        axr.set_xlim(-window_s, 0)
        axr.set_title("disparos (últimos %.0f s) · faixa laranja = reflexo no controle" % window_s,
                      color=MIST, fontsize=8, loc="left")
        cmap = LinearSegmentedColormap.from_list("modo", [INK, AMBER])
        self.mode_spans = axr.imshow([[0] * self.n_hist], extent=(-window_s, 0, -0.6, len(NEURONS) - 0.4),
                                     aspect="auto", cmap=cmap, vmin=0, vmax=3, alpha=0.3, zorder=0)
        self.raster = axr.scatter([], [], marker="|", s=90, c=AMBER, lw=2, zorder=2)

        # --- tracos ---
        axt = self.axt = fig.add_subplot(spec_trace)
        style_axes(axt)
        axt.set_xlim(-window_s, 0); axt.set_ylim(0, 2.05)
        axt.axhline(1.0, color=RED, lw=0.8, ls="--")
        axt.text(-window_s + 0.05, 1.05, "limiar", color=RED, fontsize=7)
        self.l_gf, = axt.plot([], [], color=AMBER, lw=1.8, label="potencial GF")
        self.l_lc4, = axt.plot([], [], color=MIST, lw=1, label="estímulo LC4")
        self.l_lp, = axt.plot([], [], color="#7F93A6", lw=1, label="estímulo LPLC2")
        axt.legend(loc="upper left", fontsize=7, frameon=False, labelcolor=FOG, ncol=3)
        axt.set_xlabel("tempo relativo (s)", color=MIST, fontsize=8)

    def update(self, st):
        self.hist.append(st)
        spk = set(st["spk"])
        tx = {tuple(e) for e in st["tx"]}
        for n in NEURONS:
            v = st["v"].get(n, 0.0)
            if n in spk:
                self.flash[n] = 4
            f = self.flash[n]
            self.circ[n].set_facecolor(AMBER if f == 4 else _blend(NAVY, AMBER, min(v, 1.0) * 0.75))
            self.circ[n].set_edgecolor(FOG if f else MIST)
            self.ring[n].set_alpha(f / 4.0)
            self.vtxt[n].set_text("v ≥ 1" if v >= 1 else f"v {v:.2f}")
            self.flash[n] = max(0, f - 1)
        for (a, b), (art, lw) in self.syn.items():
            on = (a, b) in tx
            art.arrow_patch.set_color(AMBER if on else SLATE)
            art.arrow_patch.set_linewidth(lw * (1.9 if on else 1.0))
        for n, art in self.stim_edges.items():
            s = st["stim"].get(n, 0.0)
            art.arrow_patch.set_color(_blend(SLATE, AMBER, s * 1.5))
            art.arrow_patch.set_linewidth(1 + 3 * s)

        self.status.set_text(f"t = {st['t']:.2f} s\nmodo: {MODE_LABEL.get(st['mode'], st['mode'])}\n"
                             f"motor: {st['gf_cmd']}")
        self.status2.set_text(f"distância à frente  {st['loom']:5.2f} m\n"
                              f"velocidade própria  {st['v_self']:+5.2f} m/s\n"
                              f"expansão residual   {st['rel']:+5.2f} /s\n"
                              f"disparos do GF      {st['stats']['gf_triggers']:5d}\n"
                              f"fugas inteligentes  {st['stats']['smart_flees']:5d}")

        t0 = st["t"]
        xs, ys, modes = [], [], []
        for h in self.hist:
            for n in h["spk"]:
                xs.append(h["t"] - t0)
                ys.append(len(NEURONS) - 1 - NEURONS.index(n))
            modes.append({"nav": 0, "flee": 3, "wait": 1.5}.get(h["mode"], 0))
        self.raster.set_offsets(list(zip(xs, ys)) if xs else [[math.nan, math.nan]])
        self.mode_spans.set_data([[0] * (self.n_hist - len(modes)) + modes])
        ts = [h["t"] - t0 for h in self.hist]
        self.l_gf.set_data(ts, [min(h["v"].get("GF", 0), 2.0) for h in self.hist])
        self.l_lc4.set_data(ts, [h["stim"].get("LC4", 0) for h in self.hist])
        self.l_lp.set_data(ts, [h["stim"].get("LPLC2", 0) for h in self.hist])
