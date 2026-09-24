"""
No ROS 2 que roda o circuito Giant Fiber (mesma logica de connectome_sim.py
do projeto principal) dentro do Gazebo.

LIMITACAO ATUAL, documentada de proposito: em vez de usar uma camera +
deteccao YOLO de verdade (como no rover fisico), este no usa o LaserScan
frontal do robo simulado como PROXY do looming visual -- a distancia
minima detectada na frente vira uma "bounding box" sintetica via a mesma
projecao pinhole usada em simulate_2d.py (raiz do projeto). Isso testa a
logica de controle e a integracao com ROS 2/Gazebo sem precisar montar um
pipeline de visao computacional completo dentro do simulador ainda.

Proximo passo natural: trocar a assinatura de entrada por uma deteccao real
de objeto na imagem da camera simulada (plugin de camera do Gazebo +
YOLO/OpenCV), publicando bounding boxes num topico customizado que este no
passaria a consumir no lugar do /scan.
"""

import math

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from geometry_msgs.msg import Twist
from std_msgs.msg import String

from gf_rover_sim.connectome_sim import GiantFiberSimulator, looming_stimulus_from_bbox

FPS = 15.0
DT = 1.0 / FPS

OBSTACLE_REAL_WIDTH_M = 0.5
FOCAL_LENGTH_PX = 600.0
MIN_DISTANCE_M = 0.1

CRUISE_SPEED_MPS = 0.6
EVADE_SPEED_MPS = -0.9
RETREAT_SPEED_MPS = -0.5

FRONTAL_HALF_WINDOW_RAD = math.radians(15)  # cone frontal considerado "a frente do rover"


def bbox_width_from_distance(distance_m):
    distance_m = max(distance_m, MIN_DISTANCE_M)
    return (OBSTACLE_REAL_WIDTH_M * FOCAL_LENGTH_PX) / distance_m


class GiantFiberNode(Node):
    def __init__(self):
        super().__init__("giant_fiber_node")

        self.declare_parameter("gf_circuit_path", "")
        circuit_path = self.get_parameter("gf_circuit_path").get_parameter_value().string_value
        if not circuit_path:
            from ament_index_python.packages import get_package_share_directory
            circuit_path = get_package_share_directory("gf_rover_sim") + "/config/gf_circuit.json"

        self.sim = GiantFiberSimulator(json_path=circuit_path)
        self.tick = 0
        self.prev_bbox = None

        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.status_pub = self.create_publisher(String, "/gf_circuit/status", 10)
        self.scan_sub = self.create_subscription(LaserScan, "/scan", self.on_scan, 10)

        self.get_logger().info(f"Giant Fiber node iniciado. Circuito carregado de: {circuit_path}")

    def on_scan(self, msg: LaserScan):
        n = len(msg.ranges)
        if n == 0:
            return

        # Pega o menor range dentro do cone frontal (proxy de "objeto mais perto na frente")
        center_idx = n // 2
        window = max(1, int(FRONTAL_HALF_WINDOW_RAD / max(msg.angle_increment, 1e-6)))
        lo = max(0, center_idx - window)
        hi = min(n, center_idx + window)
        candidatos = [r for r in msg.ranges[lo:hi] if math.isfinite(r) and r > 0]
        distancia = min(candidatos) if candidatos else msg.range_max

        bbox = bbox_width_from_distance(distancia)
        if self.prev_bbox is None:
            self.prev_bbox = bbox

        stim = looming_stimulus_from_bbox(bbox, self.prev_bbox, frame_dt=DT)
        self.sim.step(self.tick, stim)
        cmd = self.sim.motor_command()
        self.tick += 1
        self.prev_bbox = bbox

        twist = Twist()
        twist.linear.x = {
            "hold": CRUISE_SPEED_MPS,
            "evade_sharp": EVADE_SPEED_MPS,
            "retreat_sustained": RETREAT_SPEED_MPS,
        }[cmd]
        self.cmd_pub.publish(twist)

        status = String()
        status.data = f"dist={distancia:.2f}m bbox={bbox:.0f}px cmd={cmd}"
        self.status_pub.publish(status)


def main(args=None):
    rclpy.init(args=args)
    node = GiantFiberNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
