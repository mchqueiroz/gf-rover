# gf_rover_sim — ROS 2 + Gazebo

Roda o mesmo circuito Giant Fiber (`connectome_sim.py`) dentro de uma
simulação física completa no Gazebo, antes de testar no rover de verdade.
Desenvolvido e rodado num distrobox Ubuntu 22.04 (ROS 2 Humble + Gazebo Classic 11).

## Pré-requisitos
- Ubuntu 22.04 + **ROS 2 Humble** + **Gazebo Classic 11** (é a combinação
  mais estável/documentada; se você usa ROS 2 Jazzy + Gazebo Sim/Ignition,
  os conceitos são os mesmos mas os pacotes mudam de `gazebo_ros` para
  `ros_gz`, que este pacote ainda não suporta).
- `sudo apt install ros-humble-gazebo-ros-pkgs ros-humble-robot-state-publisher ros-humble-xacro`

## Build
```bash
cd ros2_ws
colcon build --packages-select gf_rover_sim
source install/setup.zsh   # ou setup.bash fora do zsh
```

## Rodar
```bash
ros2 launch gf_rover_sim gf_rover_gazebo.launch.py
```

Isso sobe o Gazebo com um obstáculo (caixa) a 3m do rover, o rover spawnado
com um sensor de distância frontal, e o nó `giant_fiber_node` já rodando o
circuito real. O rover deve avançar em direção ao obstáculo, o circuito
disparar quando a distância cruzar o limiar de looming, e o rover recuar
em rajadas (padrão motor fixo, igual à simulação 2D).

## Labirinto procedural (v3)
```bash
colcon build --packages-select gf_rover_sim && source install/setup.zsh
ros2 launch gf_rover_sim maze.launch.py seed:=7 reflex:=true charge:=3.0 speed:=0.8
```
Troque `seed` para outro labirinto e `reflex:=false` para comparar.

Opções: `explore:=true` (rover começa sem conhecer o mapa e o descobre com
o laser 360°) e `smart:=true` (fuga planejada da v6: ré pela rota até a ramificação
lateral). O padrão é a ré sustentada pelo próprio circuito, que colidiu bem menos
no benchmark (ver o README da raiz).
Mapa descoberto: `ros2 topic echo /rover/known_map`.

**Cérebro ao vivo**: o launch abre a janela `brain_monitor` (desligue com
`brain:=false`). Precisa de `sudo apt install -y python3-matplotlib python3-tk`.
Estado bruto: `ros2 topic echo /gf_circuit/brain`.

**Cérebro 3D no navegador**: `sudo apt install ros-humble-rosbridge-suite`, rode o
launch com `bridge:=true`, abra `brain3d.html` e clique em "Ao vivo (ROS)".
Labirinto padrão agora é 12×12 com salas (`size:=` muda).

**Circuito neurônio a neurônio**: `population:=true`. Os dados reais por neurônio
(`circuit_population.json`) já vêm em `config/`.
Métricas: `ros2 topic echo /experiment/metrics`. Camadas: `ros2 topic echo /gf_circuit/status`.

Os módulos `connectome_sim.py`, `layered_controller.py`, `maze.py` e
`intruders.py`, `planner.py` são cópias da raiz do projeto (fonte da verdade).

## Acompanhar em tempo real
```bash
ros2 topic echo /gf_circuit/status
```
Mostra `dist=Xm bbox=Ypx cmd=Z` a cada frame.

## Limitação atual (documentada de propósito)
Este nó usa o **LaserScan frontal como proxy do looming visual** — a
distância mínima detectada vira uma "bounding box" sintética pela mesma
projeção pinhole usada em `simulate_2d.py`. Isso testa a lógica de
controle e a integração ROS 2/Gazebo sem precisar montar visão
computacional dentro do simulador ainda.

**Próximo passo natural**: trocar por uma câmera simulada de verdade
(plugin de câmera do Gazebo) + detecção real de objeto (YOLO/OpenCV),
publicando bounding boxes num tópico customizado que substituiria o
`/scan` como entrada do nó.

## Arquivos
| Arquivo | O que é |
|---|---|
| `gf_rover_sim/connectome_sim.py` | Cópia do simulador do circuito (mantida em sincronia manual com a raiz do projeto) |
| `gf_rover_sim/giant_fiber_node.py` | Nó ROS 2: lê `/scan`, roda o circuito, publica `/cmd_vel` |
| `urdf/gf_rover.urdf` | Robô diferencial simples com sensor de distância frontal |
| `worlds/gf_obstacle.world` | Mundo Gazebo com uma caixa-obstáculo a 3m |
| `launch/gf_rover_gazebo.launch.py` | Sobe Gazebo + robô + nó, tudo junto |
| `config/gf_circuit.json` | Dataset do circuito (cópia da raiz do projeto) |
