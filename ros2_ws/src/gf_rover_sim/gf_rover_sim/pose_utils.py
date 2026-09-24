"""Converte /odom para o referencial do mundo: ancora a primeira leitura na pose de spawn.
Funciona tanto se o diff_drive publica pose do mundo quanto se publica relativa ao spawn."""
import math


def yaw_from_quat(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class OdomToWorld:
    def __init__(self, spawn_x, spawn_y, spawn_yaw):
        self.spawn = (spawn_x, spawn_y, spawn_yaw)
        self.first = None

    def __call__(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        yaw = yaw_from_quat(q)
        if self.first is None:
            self.first = (p.x, p.y, yaw)
        fx, fy, fyaw = self.first
        sx, sy, syaw = self.spawn
        off = syaw - fyaw
        dx, dy = p.x - fx, p.y - fy
        wx = sx + dx * math.cos(off) - dy * math.sin(off)
        wy = sy + dx * math.sin(off) + dy * math.cos(off)
        return wx, wy, yaw + off
