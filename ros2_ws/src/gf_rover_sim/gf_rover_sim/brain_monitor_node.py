"""
Janela ao vivo: labirinto + rover + intruso a esquerda, cerebro da mosca a direita
(neuronios, sinapses transmitindo, raster de disparos, potencial do GF).
Assina /gf_circuit/brain (no de navegacao) e /experiment/metrics (intruso).
Requer: sudo apt install -y python3-matplotlib python3-tk
"""
import json
import math

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

import matplotlib
try:
    matplotlib.use("TkAgg")
except Exception:
    pass
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec

from gf_rover_sim.brain_view import BrainView, INK, AMBER, SLATE, MIST, FOG, RED, style_axes
from gf_rover_sim.maze import Maze


class BrainMonitor(Node):
    def __init__(self):
        super().__init__("brain_monitor")
        self.declare_parameter("scenario_path", "")
        sc = json.load(open(self.get_parameter("scenario_path").value))
        self.maze, self.goal = Maze.from_dict(sc["maze"]), tuple(sc["goal"])
        self.pending, self.obs, self.metrics = [], None, {}
        self.create_subscription(String, "/gf_circuit/brain", lambda m: self.pending.append(json.loads(m.data)), 100)
        self.create_subscription(String, "/experiment/metrics", self.on_metrics, 10)

    def on_metrics(self, msg):
        self.metrics = json.loads(msg.data)
        self.obs = self.metrics.get("obs")


def main(args=None):
    rclpy.init(args=args)
    node = BrainMonitor()
    m = node.maze
    plt.ion()
    fig = plt.figure(figsize=(14, 8), facecolor=INK)
    fig.canvas.manager.set_window_title("Cerebro da mosca - ao vivo")
    gs = GridSpec(3, 2, figure=fig, width_ratios=[1, 1.15], height_ratios=[3.3, 0.85, 0.75],
                  left=0.03, right=0.98, top=0.93, bottom=0.07, wspace=0.08, hspace=0.35)
    fig.suptitle("Circuito Giant Fiber da mosca controlando o rover no Gazebo (ao vivo)",
                 color=FOG, fontsize=11, x=0.03, ha="left")
    axm = fig.add_subplot(gs[:, 0])
    style_axes(axm); axm.set_aspect("equal"); axm.set_xticks([]); axm.set_yticks([])
    axm.set_xlim(-0.2, m.w * m.cell + 0.2); axm.set_ylim(-0.2, m.h * m.cell + 0.2)
    for a, b in m.wall_segments():
        axm.plot([a[0], b[0]], [a[1], b[1]], color=MIST, lw=2)
    gx, gy = m.center(node.goal)
    axm.add_patch(plt.Circle((gx, gy), 0.25, color=AMBER, alpha=0.35))
    trail_x, trail_y = [], []
    trail, = axm.plot([], [], color=SLATE, lw=1.2)
    rover, = axm.plot([], [], marker=(3, 0, 0), ms=14, color=FOG, ls="none")
    cone, = axm.plot([], [], color=AMBER, lw=0.8, alpha=0.6)
    obs = axm.add_patch(plt.Circle((0, 0), 0.15, color=RED, visible=False))
    label = axm.text(0.0, 1.012, "", transform=axm.transAxes, color=FOG, fontsize=9.5, va="bottom",
                     family="monospace")
    brain = BrainView(fig, gs[0, 1], gs[1, 1], gs[2, 1])
    plt.show(block=False)

    try:
        while rclpy.ok() and plt.fignum_exists(fig.number):
            rclpy.spin_once(node, timeout_sec=0.0)
            if node.pending:
                batch, node.pending = node.pending, []
                for st in batch:
                    brain.update(st)
                    if st.get("pose"):
                        trail_x.append(st["pose"][0]); trail_y.append(st["pose"][1])
                st = batch[-1]
                if st.get("pose"):
                    x, y, th = st["pose"]
                    trail.set_data(trail_x[-400:], trail_y[-400:])
                    rover.set_data([x], [y])
                    rover.set_marker((3, 0, math.degrees(th) - 90))
                    rover.set_color(AMBER if st["mode"] != "nav" else FOG)
                    d, a = st["loom"], math.radians(5)
                    cone.set_data([x + d * math.cos(th + a), x, x + d * math.cos(th - a)],
                                  [y + d * math.sin(th + a), y, y + d * math.sin(th - a)])
                obs.set_visible(bool(node.obs))
                if node.obs:
                    obs.center = tuple(node.obs)
                mt = node.metrics
                label.set_text(f"intrusos {mt.get('intruders', 0)} · colisoes {mt.get('collisions', 0)} · "
                               f"modo {st['mode']}")
                fig.canvas.draw_idle()
            plt.pause(0.03)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
