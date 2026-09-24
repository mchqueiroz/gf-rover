#!/usr/bin/env bash
# Copia os modulos compartilhados da raiz (fonte da verdade) para o pacote ROS 2.
# Depois: cd ros2_ws && colcon build --packages-select gf_rover_sim
set -euo pipefail
cd "$(dirname "$0")"
PKG=ros2_ws/src/gf_rover_sim
for f in connectome_sim layered_controller maze brain_view population_sim planner intruders; do
    cp -v "$f.py" "$PKG/gf_rover_sim/$f.py"
done
cp -v gf_circuit.json circuit_population.json "$PKG/config/"
