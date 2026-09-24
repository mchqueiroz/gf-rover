import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, ExecuteProcess
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    pkg_share = get_package_share_directory("gf_rover_sim")
    gazebo_ros_share = get_package_share_directory("gazebo_ros")

    world_path = os.path.join(pkg_share, "worlds", "gf_obstacle.world")
    urdf_path = os.path.join(pkg_share, "urdf", "gf_rover.urdf")
    with open(urdf_path) as f:
        robot_description = f.read()

    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(gazebo_ros_share, "launch", "gazebo.launch.py")
        ),
        launch_arguments={"world": world_path}.items(),
    )

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description}],
    )

    spawn_entity = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        arguments=["-topic", "robot_description", "-entity", "gf_rover",
                   "-x", "0", "-y", "0", "-z", "0.1"],
        output="screen",
    )

    giant_fiber_node = Node(
        package="gf_rover_sim",
        executable="giant_fiber_node",
        output="screen",
    )

    return LaunchDescription([
        gazebo,
        robot_state_publisher,
        spawn_entity,
        giant_fiber_node,
    ])
