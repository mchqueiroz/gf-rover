"""
Intrusos: obstaculos que o planejador nao conhece. Quando o rover esta
alinhado num trecho reto, um intruso surge ate 3 celulas a frente, avanca
na direcao dele por `charge` metros e some. Sem dependencias -- usado pelo
simulador 2D e pelo no ROS 2 do Gazebo.
"""
import math


class Intruder:
    def __init__(self, start, direction, speed=0.8, charge=2.0):
        self.x, self.y = start
        self.dx, self.dy = direction
        self.speed, self.charge = speed, charge
        self.travelled = 0.0

    @property
    def active(self):
        return self.travelled < self.charge

    @property
    def pos(self):
        return (self.x, self.y)

    def step(self, dt):
        if self.active:
            self.x += self.dx * self.speed * dt
            self.y += self.dy * self.speed * dt
            self.travelled += self.speed * dt


def try_spawn(wps, i, x, y, th, speed=0.8, charge=2.0, min_dist=1.8):
    """wps: waypoints; i: indice do proximo waypoint; (x, y, th): pose do rover."""
    if i < 1 or i >= len(wps):
        return None
    dx, dy = wps[i][0] - wps[i - 1][0], wps[i][1] - wps[i - 1][1]
    n = math.hypot(dx, dy)
    if n == 0:
        return None
    dx, dy = dx / n, dy / n
    err = th - math.atan2(dy, dx)
    if abs(math.atan2(math.sin(err), math.cos(err))) > 0.3:
        return None
    k = i
    while k + 1 < len(wps) and k - i < 2:
        ex, ey = wps[k + 1][0] - wps[k][0], wps[k + 1][1] - wps[k][1]
        if abs(ex * dy - ey * dx) > 1e-6 or ex * dx + ey * dy <= 0:
            break
        k += 1
    sx, sy = wps[k]
    if math.hypot(sx - x, sy - y) < min_dist:
        return None
    return Intruder((sx, sy), (-dx, -dy), speed, charge)
