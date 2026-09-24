"""
ros2 launch gf_rover_sim maze.launch.py seed:=7 size:=8 reflex:=true charge:=3.0 speed:=0.8 explore:=false smart:=false
Gera o labirinto do seed, escreve o mundo em /tmp e sobe Gazebo + rover + navegacao + intrusos.
"""
import math
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.actions import LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource, AnyLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def setup(context):
    from gf_rover_sim.maze import build_scenario, scenario_to_json
    from gf_rover_sim.maze_world import world_sdf

    arg = lambda n: LaunchConfiguration(n).perform(context)
    seed, size = int(arg("seed")), int(arg("size"))
    flag = lambda n: arg(n).lower() in ("1", "true", "on")
    reflex = flag("reflex")
    sc = build_scenario(size, size, 1.0, seed, n_obstacles=0)
    world_path, json_path = f"/tmp/gf_maze_{seed}.world", f"/tmp/gf_maze_{seed}.json"
    with open(world_path, "w") as f:
        f.write(world_sdf(sc))
    with open(json_path, "w") as f:
        scenario_to_json(sc, f)

    m = sc["maze"]
    (sx, sy), (nx, ny) = m.center(sc["path"][0]), m.center(sc["path"][1])
    syaw = math.atan2(ny - sy, nx - sx)
    spawn = {"spawn_x": sx, "spawn_y": sy, "spawn_yaw": syaw}

    pkg = get_package_share_directory("gf_rover_sim")
    with open(os.path.join(pkg, "urdf", "gf_rover.urdf")) as f:
        robot_description = f.read()

    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(get_package_share_directory("gazebo_ros"), "launch", "gazebo.launch.py")),
            launch_arguments={"world": world_path}.items()),
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[{"robot_description": robot_description, "use_sim_time": True}]),
        Node(package="gazebo_ros", executable="spawn_entity.py", output="screen",
             arguments=["-topic", "robot_description", "-entity", "gf_rover",
                        "-x", str(sx), "-y", str(sy), "-z", "0.1", "-Y", str(syaw)]),
        Node(package="gf_rover_sim", executable="layered_nav_node", output="screen",
             parameters=[{"scenario_path": json_path, "reflex_enabled": reflex, "use_sim_time": True,
                          "explore": flag("explore"), "smart_escape": flag("smart"),
                          "population": flag("population"), **spawn}]),
        Node(package="gf_rover_sim", executable="intruder_node", output="screen",
             parameters=[{"scenario_path": json_path, "speed": float(arg("speed")),
                          "charge": float(arg("charge")), "use_sim_time": True, **spawn}]),
    ] + ([Node(package="gf_rover_sim", executable="brain_monitor", output="screen",
               parameters=[{"scenario_path": json_path, "use_sim_time": True}])] if flag("brain") else []) + bridge(flag("bridge"))


def bridge(on):
    """rosbridge: expoe /gf_circuit/brain por WebSocket (ws://localhost:9090) para o brain3d.html."""
    if not on:
        return []
    try:
        share = get_package_share_directory("rosbridge_server")
    except Exception:
        return [LogInfo(msg="rosbridge_server nao instalado: sudo apt install ros-humble-rosbridge-suite")]
    return [IncludeLaunchDescription(AnyLaunchDescriptionSource(os.path.join(share, "launch", "rosbridge_websocket_launch.xml")))]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("seed", default_value="7"),
        DeclareLaunchArgument("size", default_value="12"),
        DeclareLaunchArgument("reflex", default_value="true"),
        DeclareLaunchArgument("charge", default_value="3.0"),
        DeclareLaunchArgument("speed", default_value="0.8"),
        DeclareLaunchArgument("explore", default_value="false"),
        DeclareLaunchArgument("smart", default_value="false"),
        DeclareLaunchArgument("brain", default_value="true"),
        DeclareLaunchArgument("bridge", default_value="false"),
        DeclareLaunchArgument("population", default_value="false"),
        OpaqueFunction(function=setup),
    ])
