"""
No ROS 2 (v4): planejador sobre o mapa CONHECIDO pelo rover (completo ou explorado
pelo laser) + pure pursuit + reflexo Giant Fiber com fuga inteligente.
Mesmo LayeredController do simulador 2D.
"""
import json
import math

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from ament_index_python.packages import get_package_share_directory

from gf_rover_sim.layered_controller import LayeredController, LOOM_HALF_DEG
from gf_rover_sim.maze import Maze
from gf_rover_sim.planner import KnownMaze, DIRS
from gf_rover_sim.pose_utils import OdomToWorld

BRAKE_HALF = math.radians(15)
LOOM_HALF = math.radians(LOOM_HALF_DEG)
LASER_X = 0.15          # laser a frente do centro do rover (URDF)
MAP_TOL_CENTER = 0.25   # so mapeia perto do centro da celula
CARDINAL_TOL = math.radians(2)


class LayeredNavNode(Node):
    def __init__(self):
        super().__init__("layered_nav_node")
        for name, default in (("scenario_path", ""), ("spawn_x", 0.5), ("spawn_y", 0.5), ("spawn_yaw", 0.0),
                              ("reflex_enabled", True), ("smart_escape", False), ("explore", False), ("population", False)):
            self.declare_parameter(name, default)
        g = lambda n: self.get_parameter(n).value
        sc = json.load(open(g("scenario_path")))
        truth = Maze.from_dict(sc["maze"])
        self.explore = g("explore")
        self.known = KnownMaze(truth.w, truth.h, truth.cell, truth=None if self.explore else truth)
        share = get_package_share_directory("gf_rover_sim")
        circuit = json.load(open(share + "/config/gf_circuit.json"))
        self.population = None
        if g("population"):
            from gf_rover_sim.population_sim import load_population
            self.population = load_population(share + "/config/circuit_population.json")
            self.get_logger().info("circuito neuronio a neuronio: "
                                   + ("SINTETICO (rode pull_circuit_details.py)" if self.population["synthetic"] else "dados reais"))
        self.ctrl = LayeredController(self.known, tuple(sc["start"]), tuple(sc["goal"]), circuit,
                                      g("reflex_enabled"), 1 / 15, True, g("smart_escape"),
                                      population=self.population)
        self.to_world = OdomToWorld(g("spawn_x"), g("spawn_y"), g("spawn_yaw"))
        self.pose, self.v_meas, self.w_meas, self.last_stamp, self.finished = None, 0.0, 0.0, None, False
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.status_pub = self.create_publisher(String, "/gf_circuit/status", 10)
        self.map_pub = self.create_publisher(String, "/rover/known_map", 1)
        self.brain_pub = self.create_publisher(String, "/gf_circuit/brain", 50)
        self.create_subscription(Odometry, "/odom", self.on_odom, 10)
        self.create_subscription(LaserScan, "/scan", self.on_scan, 10)
        self.get_logger().info(f"reflexo={'ON' if g('reflex_enabled') else 'OFF'} "
                               f"fuga_inteligente={g('smart_escape')} mapa={'DESCONHECIDO' if self.explore else 'conhecido'}")

    def on_odom(self, msg):
        self.pose = self.to_world(msg)
        self.v_meas, self.w_meas = msg.twist.twist.linear.x, msg.twist.twist.angular.z

    @staticmethod
    def cone_min(msg, center, half):
        best = msg.range_max
        for k, r in enumerate(msg.ranges):
            a = math.atan2(math.sin(msg.angle_min + k * msg.angle_increment - center),
                           math.cos(msg.angle_min + k * msg.angle_increment - center))
            if abs(a) <= half and math.isfinite(r) and msg.range_min < r < best:
                best = r
        return best

    def map_from_scan(self, msg, x, y, th):
        cell = self.known.cell_of(x, y)
        c = self.known.center(cell)
        if math.hypot(x - c[0], y - c[1]) > MAP_TOL_CENTER:
            return
        lx, ly = x + LASER_X * math.cos(th), y + LASER_X * math.sin(th)
        hits = {}
        for d in DIRS:
            world_ang = math.atan2(d[1], d[0])
            best = None
            for k, r in enumerate(msg.ranges):
                a = msg.angle_min + k * msg.angle_increment + th
                if abs(math.atan2(math.sin(a - world_ang), math.cos(a - world_ang))) <= CARDINAL_TOL:
                    best = r if math.isfinite(r) and msg.range_min < r < msg.range_max else None
                    break
            hits[d] = None if best is None else (lx + d[0] * best, ly + d[1] * best)
        before = self.known.version
        self.known.observe(cell, hits, msg.range_max)
        if self.known.version != before:
            self.map_pub.publish(String(data=json.dumps(
                {"known": round(self.known.known_fraction(), 2),
                 "edges": [[list(a), list(b), s] for (a, b), s in self.known.edges.items()]})))

    def on_scan(self, msg):
        if self.pose is None or self.finished:
            return
        x, y, th = self.pose
        if self.explore:
            self.map_from_scan(msg, x, y, th)
        front = self.cone_min(msg, 0.0, BRAKE_HALF)
        loom = self.cone_min(msg, 0.0, LOOM_HALF)
        back = self.cone_min(msg, math.pi, BRAKE_HALF)
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        dt = None if self.last_stamp is None else min(max(stamp - self.last_stamp, 0.02), 0.2)
        self.last_stamp = stamp
        sectors = None
        if self.population is not None:
            sectors = [(math.radians(a), self.cone_min(msg, math.radians(a), math.radians(2.5)))
                       for a in range(-30, 31, 5)]
        v, w, info = self.ctrl.update(x, y, th, front, v_meas=self.v_meas, dt=dt, w_meas=self.w_meas,
                                      back_dist=back, loom_dist=loom, sectors=sectors)
        tw = Twist()
        tw.linear.x, tw.angular.z = float(v), float(w)
        self.cmd_pub.publish(tw)
        self.brain_pub.publish(String(data=json.dumps(self.ctrl.brain_state(x, y, th))))
        self.status_pub.publish(String(data=json.dumps(
            {"modo": info["mode"], "gf": info["gf_cmd"], "loom": round(loom, 2), "rel": round(info["rel"], 3),
             "v_meas": round(self.v_meas, 2), **self.ctrl.stats})))
        if info["done"]:
            self.finished = True
            self.cmd_pub.publish(Twist())
            self.get_logger().info(f"Objetivo alcancado! {self.ctrl.stats}")


def main(args=None):
    rclpy.init(args=args)
    n = LayeredNavNode()
    try:
        rclpy.spin(n)
    except KeyboardInterrupt:
        pass
    finally:
        n.cmd_pub.publish(Twist())
        n.destroy_node()
        rclpy.shutdown()
