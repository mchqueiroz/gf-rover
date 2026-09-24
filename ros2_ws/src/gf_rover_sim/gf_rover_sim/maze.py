"""
Gerador procedural de labirintos para testar o rover.

- Recursive backtracker (DFS) gera um labirinto "perfeito" (um unico caminho).
- `loops` remove paredes extras ao acaso -> caminhos alternativos, mais
  parecido com um ambiente real (corredores, salas, atalhos).
- Tudo e deterministico dado o `seed`: o mesmo seed gera o mesmo mapa no
  simulador 2D e no Gazebo.

Coordenadas: a celula (x, y) ocupa [x*c, (x+1)*c] x [y*c, (y+1)*c] metros.
"""

import json
import random
from collections import deque

DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


def _edge(a, b):
    return (a, b) if a <= b else (b, a)


class Maze:
    def __init__(self, w, h, cell=1.0, passages=None, seed=None):
        self.w, self.h, self.cell = w, h, cell
        self.passages = passages or set()
        self.seed = seed

    # --- consultas --------------------------------------------------------
    def inside(self, c):
        return 0 <= c[0] < self.w and 0 <= c[1] < self.h

    def connected(self, a, b):
        return _edge(a, b) in self.passages

    def neighbors(self, c):
        for dx, dy in DIRS:
            n = (c[0] + dx, c[1] + dy)
            if self.inside(n) and self.connected(c, n):
                yield n

    def center(self, c):
        return ((c[0] + 0.5) * self.cell, (c[1] + 0.5) * self.cell)

    # --- paredes como segmentos (metros), colineares ja fundidos -----------
    def wall_segments(self):
        c, segs = self.cell, []
        # paredes horizontais: linha y = j*c, entre celula (i, j-1) e (i, j)
        for j in range(self.h + 1):
            run = None
            for i in range(self.w + 1):
                wall = i < self.w and (j == 0 or j == self.h or not self.connected((i, j - 1), (i, j)))
                if wall and run is None:
                    run = i
                elif not wall and run is not None:
                    segs.append(((run * c, j * c), (i * c, j * c)))
                    run = None
        # paredes verticais: linha x = i*c, entre celula (i-1, j) e (i, j)
        for i in range(self.w + 1):
            run = None
            for j in range(self.h + 1):
                wall = j < self.h and (i == 0 or i == self.w or not self.connected((i - 1, j), (i, j)))
                if wall and run is None:
                    run = j
                elif not wall and run is not None:
                    segs.append(((i * c, run * c), (i * c, j * c)))
                    run = None
        return segs

    # --- serializacao (compartilhada entre 2D e Gazebo) ---------------------
    def to_dict(self):
        return {"w": self.w, "h": self.h, "cell": self.cell, "seed": self.seed,
                "passages": [list(map(list, e)) for e in sorted(self.passages)]}

    @classmethod
    def from_dict(cls, d):
        p = {(tuple(a), tuple(b)) for a, b in d["passages"]}
        return cls(d["w"], d["h"], d["cell"], p, d.get("seed"))


def generate(w=12, h=12, cell=1.0, seed=0, loops=0.12, rooms=3, room_size=(2, 3)):
    """
    Recursive backtracker + lacos + SALAS: retangulos de 2x2 a 3x3 celulas sem
    paredes internas (como saguoes e cruzamentos num predio). Salas criam
    espacos abertos, rotas alternativas e cantos onde o rover pode se esconder.
    """
    rng = random.Random(seed)
    m = Maze(w, h, cell, seed=seed)
    visited, stack = {(0, 0)}, [(0, 0)]
    while stack:
        cur = stack[-1]
        opts = [(cur[0] + dx, cur[1] + dy) for dx, dy in DIRS]
        opts = [n for n in opts if m.inside(n) and n not in visited]
        if not opts:
            stack.pop()
            continue
        nxt = rng.choice(opts)
        m.passages.add(_edge(cur, nxt))
        visited.add(nxt)
        stack.append(nxt)
    for x in range(w):
        for y in range(h):
            for n in ((x + 1, y), (x, y + 1)):
                if m.inside(n) and not m.connected((x, y), n) and rng.random() < loops:
                    m.passages.add(_edge((x, y), n))
    for _ in range(rooms):
        rw, rh = rng.randint(*room_size), rng.randint(*room_size)
        if rw >= w - 2 or rh >= h - 2:
            continue
        x0, y0 = rng.randint(1, w - rw - 1), rng.randint(1, h - rh - 1)
        for x in range(x0, x0 + rw):
            for y in range(y0, y0 + rh):
                if x + 1 < x0 + rw:
                    m.passages.add(_edge((x, y), (x + 1, y)))
                if y + 1 < y0 + rh:
                    m.passages.add(_edge((x, y), (x, y + 1)))
    return m


def solve(m, start, goal):
    """BFS -> lista de celulas do start ao goal (caminho mais curto)."""
    prev, q = {start: None}, deque([start])
    while q:
        c = q.popleft()
        if c == goal:
            break
        for n in m.neighbors(c):
            if n not in prev:
                prev[n] = c
                q.append(n)
    if goal not in prev:
        return None
    path, c = [], goal
    while c is not None:
        path.append(c)
        c = prev[c]
    return path[::-1]


def straight_runs(m, min_len=3):
    """Corredores retos (sequencias de celulas conectadas numa linha/coluna)."""
    runs = []
    for horizontal in (True, False):
        outer, inner = (m.h, m.w) if horizontal else (m.w, m.h)
        for o in range(outer):
            cur = []
            for k in range(inner):
                c = (k, o) if horizontal else (o, k)
                if cur and m.connected(cur[-1], c):
                    cur.append(c)
                else:
                    if len(cur) >= min_len:
                        runs.append(cur)
                    cur = [c]
            if len(cur) >= min_len:
                runs.append(cur)
    return runs


def place_patrols(m, path, n=2, seed=0, min_len=3):
    """
    Escolhe corredores retos que cruzam o caminho do rover (senao o
    obstaculo nunca encontraria o robo) e longe da largada.
    """
    if n <= 0:
        return []
    rng = random.Random(seed + 1000)
    on_path = set(path)
    safe = set(path[:3])  # nao comeca em cima da largada
    cands = [r for r in straight_runs(m, min_len)
             if len(on_path.intersection(r)) >= 2 and not safe.intersection(r)]
    rng.shuffle(cands)
    chosen, used = [], set()
    for r in cands:
        if used.intersection(r):
            continue
        chosen.append(r)
        used.update(r)
        if len(chosen) == n:
            break
    return [{"a": m.center(r[0]), "b": m.center(r[-1]), "cells": r} for r in chosen]


def build_scenario(w=12, h=12, cell=1.0, seed=0, loops=0.12, n_obstacles=2, rooms=3):
    """Tudo que um episodio precisa: mapa, caminho, obstaculos."""
    m = generate(w, h, cell, seed, loops, rooms)
    start, goal = (0, 0), (w - 1, h - 1)
    path = solve(m, start, goal)
    patrols = place_patrols(m, path, n_obstacles, seed)
    return {"maze": m, "start": start, "goal": goal, "path": path, "patrols": patrols}


def scenario_to_json(sc, fp):
    d = {"maze": sc["maze"].to_dict(), "start": sc["start"], "goal": sc["goal"],
         "path": sc["path"], "waypoints": [sc["maze"].center(c) for c in sc["path"]],
         "patrols": [{"a": p["a"], "b": p["b"]} for p in sc["patrols"]]}
    json.dump(d, fp, indent=1)


if __name__ == "__main__":
    sc = build_scenario(seed=7)
    m = sc["maze"]
    print(f"labirinto {m.w}x{m.h}, {len(m.wall_segments())} segmentos de parede, "
          f"caminho de {len(sc['path'])} celulas, {len(sc['patrols'])} obstaculos moveis")
