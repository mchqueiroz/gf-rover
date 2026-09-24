"""Gera o mundo SDF do Gazebo a partir do MESMO cenario do simulador 2D (mesmo seed = mesmo mapa)."""
import math

WALL_H, WALL_T = 0.5, 0.05
PARK = (-3.0, -3.0)   # onde o intruso fica "estacionado" fora do labirinto


def world_sdf(sc):
    m = sc["maze"]
    links = []
    for k, (a, b) in enumerate(m.wall_segments()):
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        length = math.hypot(b[0] - a[0], b[1] - a[1]) + WALL_T
        yaw = 0.0 if abs(a[1] - b[1]) < 1e-9 else math.pi / 2
        geo = f"<geometry><box><size>{length:.3f} {WALL_T} {WALL_H}</size></box></geometry>"
        links.append(
            f'<link name="wall_{k}"><pose>{cx:.3f} {cy:.3f} {WALL_H / 2} 0 0 {yaw:.4f}</pose>'
            f'<collision name="c">{geo}</collision>'
            f'<visual name="v">{geo}<material><ambient>0.04 0.13 0.22 1</ambient>'
            f'<diffuse>0.04 0.13 0.22 1</diffuse></material></visual></link>')
    gx, gy = m.center(sc["goal"])
    return f"""<?xml version="1.0"?>
<sdf version="1.6">
  <world name="gf_maze_seed_{m.seed}">
    <include><uri>model://sun</uri></include>
    <include><uri>model://ground_plane</uri></include>
    <plugin name="gazebo_ros_state" filename="libgazebo_ros_state.so">
      <ros><namespace>/gazebo</namespace></ros>
      <update_rate>30.0</update_rate>
    </plugin>
    <model name="maze"><static>true</static>
      {''.join(links)}
    </model>
    <model name="goal_marker"><static>true</static><pose>{gx:.3f} {gy:.3f} 0.005 0 0 0</pose>
      <link name="l"><visual name="v"><geometry><cylinder><radius>0.3</radius><length>0.01</length></cylinder></geometry>
        <material><ambient>1 0.48 0.18 1</ambient><diffuse>1 0.48 0.18 1</diffuse></material></visual></link>
    </model>
    <model name="intruder"><pose>{PARK[0]} {PARK[1]} 0.2 0 0 0</pose>
      <link name="l"><kinematic>true</kinematic><gravity>false</gravity>
        <collision name="c"><geometry><cylinder><radius>0.15</radius><length>0.4</length></cylinder></geometry></collision>
        <visual name="v"><geometry><cylinder><radius>0.15</radius><length>0.4</length></cylinder></geometry>
          <material><ambient>0.85 0.15 0.1 1</ambient><diffuse>0.85 0.15 0.1 1</diffuse></material></visual>
      </link>
    </model>
    <physics type="ode"><real_time_update_rate>1000</real_time_update_rate></physics>
  </world>
</sdf>
"""
