"""No ROS 2: move o intruso no Gazebo (mesma logica do 2D) e conta colisoes em /experiment/metrics."""
import json
import math

import rclpy
from rclpy.node import Node
from gazebo_msgs.srv import SetEntityState
from nav_msgs.msg import Odometry
from std_msgs.msg import String

from gf_rover_sim.intruders import try_spawn
from gf_rover_sim.maze import Maze
from gf_rover_sim.maze_world import PARK
from gf_rover_sim.pose_utils import OdomToWorld

DT = 1 / 30
HIT_R = 0.30


class IntruderNode(Node):
    def __init__(self):
        super().__init__("intruder_node")
        for name, default in (("scenario_path", ""), ("spawn_x", 0.5), ("spawn_y", 0.5), ("spawn_yaw", 0.0),
                              ("speed", 0.8), ("charge", 3.0), ("period", 12.0), ("max_intruders", 4),
                              ("start_delay", 8.0)):
            self.declare_parameter(name, default)
        g = lambda n: self.get_parameter(n).value
        sc = json.load(open(g("scenario_path")))
        self.wps = [tuple(w) for w in sc["waypoints"]]
        self.path = [tuple(c) for c in sc["path"]]
        self.cell = sc["maze"]["cell"]
        self.truth = Maze.from_dict(sc["maze"])
        self.speed, self.charge, self.period = g("speed"), g("charge"), g("period")
        self.max_intruders = g("max_intruders")
        self.to_world = OdomToWorld(g("spawn_x"), g("spawn_y"), g("spawn_yaw"))
        self.pose, self.obs, self.spawned, self.collisions, self.contact = None, None, 0, 0, False
        self.t, self.next_spawn = 0.0, g("start_delay")
        self.cli = self.create_client(SetEntityState, "/gazebo/set_entity_state")
        self.metrics_pub = self.create_publisher(String, "/experiment/metrics", 10)
        self.create_subscription(Odometry, "/odom", lambda m: setattr(self, "pose", self.to_world(m)), 10)
        self.create_timer(DT, self.tick)

    def _straight(self, a, b):
        """a e b na mesma linha/coluna, conectados de verdade (intruso nao atravessa parede)."""
        if a[0] != b[0] and a[1] != b[1]:
            return False
        step = ((b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1]))
        c = a
        while c != b:
            n = (c[0] + step[0], c[1] + step[1])
            if not self.truth.connected(c, n):
                return False
            c = n
        return True

    def move(self, x, y):
        if not self.cli.service_is_ready():
            return
        req = SetEntityState.Request()
        req.state.name = "intruder"
        req.state.pose.position.x, req.state.pose.position.y, req.state.pose.position.z = float(x), float(y), 0.2
        req.state.pose.orientation.w = 1.0
        req.state.reference_frame = "world"
        self.cli.call_async(req)

    def tick(self):
        self.t += DT
        if self.pose is None:
            return
        x, y, th = self.pose
        if self.obs is None and self.spawned < self.max_intruders and self.t >= self.next_spawn:
            cell = (int(x // self.cell), int(y // self.cell))
            if cell in self.path:
                cand = try_spawn(self.wps, self.path.index(cell) + 1, x, y, th, self.speed, self.charge)
                sc = (int(cand.x // self.cell), int(cand.y // self.cell)) if cand else None
                if cand and self._straight(cell, sc):
                    self.obs = cand
                    self.spawned += 1
                    self.get_logger().info(f"Intruso {self.spawned} surgiu em {self.obs.pos}")
        if self.obs:
            self.obs.step(DT)
            self.move(*self.obs.pos)
            hit = math.hypot(x - self.obs.x, y - self.obs.y) < HIT_R
            if hit and not self.contact:
                self.collisions += 1
                self.get_logger().warn(f"COLISAO ({self.collisions})")
            self.contact = hit
            if not self.obs.active:
                self.obs, self.contact, self.next_spawn = None, False, self.t + self.period
                self.move(*PARK)
        self.metrics_pub.publish(String(data=json.dumps(
            {"t": round(self.t, 1), "intruders": self.spawned, "collisions": self.collisions,
             "obs": [round(self.obs.x, 3), round(self.obs.y, 3)] if self.obs else None})))


def main(args=None):
    rclpy.init(args=args)
    n = IntruderNode()
    try:
        rclpy.spin(n)
    except KeyboardInterrupt:
        pass
    finally:
        n.destroy_node()
        rclpy.shutdown()
