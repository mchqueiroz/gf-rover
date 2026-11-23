import os
from glob import glob
from setuptools import setup

package_name = "gf_rover_sim"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "launch"), glob("launch/*.launch.py")),
        (os.path.join("share", package_name, "worlds"), glob("worlds/*.world")),
        (os.path.join("share", package_name, "urdf"), glob("urdf/*")),
        (os.path.join("share", package_name, "config"), glob("config/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Michael Queiroz Cardoso",
    maintainer_email="78761691+mchqueiroz@users.noreply.github.com",
    description=(
        "Circuito Giant Fiber (escape visual da Drosophila) controlando um "
        "rover simulado no Gazebo."
    ),
    license="MIT",
    entry_points={
        "console_scripts": [
            "giant_fiber_node = gf_rover_sim.giant_fiber_node:main",
            "layered_nav_node = gf_rover_sim.layered_nav_node:main",
            "intruder_node = gf_rover_sim.intruder_node:main",
            "brain_monitor = gf_rover_sim.brain_monitor_node:main",
        ],
    },
)
