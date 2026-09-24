"""
O que o rover SABE sobre o labirinto (nao necessariamente a verdade).

Cada passagem entre celulas vizinhas e OPEN, WALL ou UNKNOWN.
  - Modo mapa conhecido: comeca com a verdade.
  - Modo exploracao: comeca tudo UNKNOWN (so a borda externa e parede) e o
    laser vai preenchendo. O planejamento e OTIMISTA: desconhecido conta
    como aberto; ao descobrir uma parede no caminho, replaneja.

Zonas de perigo: quando o reflexo dispara, as passagens a frente viram
"perigosas" por alguns segundos e o planejador desvia delas.
"""

from collections import deque

OPEN, WALL, UNKNOWN = 1, 0, -1
DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]


def _edge(a, b):
    return (a, b) if a <= b else (b, a)


class KnownMaze:
    def __init__(self, w, h, cell=1.0, truth=None):
        self.w, self.h, self.cell = w, h, cell
        self.edges = {}
        self.danger = {}      # aresta -> instante em que deixa de ser perigosa
        self.version = 0      # muda quando o conhecimento muda (gatilho de replanejamento)
        if truth is not None:
            for x in range(w):
                for y in range(h):
                    for n in ((x + 1, y), (x, y + 1)):
                        if self.inside(n):
                            self.edges[_edge((x, y), n)] = OPEN if truth.connected((x, y), n) else WALL

    # --- consultas ----------------------------------------------------------
    def inside(self, c):
        return 0 <= c[0] < self.w and 0 <= c[1] < self.h

    def state(self, a, b):
        if not self.inside(a) or not self.inside(b):
            return WALL
        return self.edges.get(_edge(a, b), UNKNOWN)

    def set(self, a, b, st):
        if self.inside(a) and self.inside(b):
            e = _edge(a, b)
            if self.edges.get(e, UNKNOWN) != st:
                self.edges[e] = st
                self.version += 1

    def passable(self, a, b, t, optimistic=True, avoid_danger=True):
        s = self.state(a, b)
        if s == WALL or (s == UNKNOWN and not optimistic):
            return False
        return not (avoid_danger and self.danger.get(_edge(a, b), -1.0) > t)

    def cell_of(self, x, y):
        cx = min(self.w - 1, max(0, int(x // self.cell)))
        cy = min(self.h - 1, max(0, int(y // self.cell)))
        return (cx, cy)

    def center(self, c):
        return ((c[0] + 0.5) * self.cell, (c[1] + 0.5) * self.cell)

    def known_fraction(self):
        total = (self.w - 1) * self.h + self.w * (self.h - 1)
        return len(self.edges) / total if total else 1.0

    # --- planejamento -------------------------------------------------------
    def bfs(self, start, is_goal, t, optimistic=True, avoid_danger=True, max_depth=None):
        prev, depth, q = {start: None}, {start: 0}, deque([start])
        while q:
            c = q.popleft()
            if is_goal(c):
                path = []
                while c is not None:
                    path.append(c)
                    c = prev[c]
                return path[::-1]
            if max_depth is not None and depth[c] >= max_depth:
                continue
            for dx, dy in DIRS:
                n = (c[0] + dx, c[1] + dy)
                if n not in prev and self.inside(n) and self.passable(c, n, t, optimistic, avoid_danger):
                    prev[n], depth[n] = c, depth[c] + 1
                    q.append(n)
        return None

    def mark_danger(self, cell, direction, n_cells, until):
        c = cell
        for _ in range(n_cells):
            n = (c[0] + direction[0], c[1] + direction[1])
            if not self.inside(n):
                break
            self.danger[_edge(c, n)] = until
            c = n
        self.version += 1

    # --- mapeamento a partir do laser ----------------------------------------
    def observe(self, cell, hits, max_range, tol=0.12, max_cells=5):
        """
        cell: celula atual (o rover deve estar perto do centro).
        hits: {direcao: (hx, hy) ou None}. None = nada ate max_range.
        Para cada direcao cardinal, percorre as fronteiras entre celulas:
        se o raio passou da fronteira -> OPEN; se bateu nela -> WALL; se
        bateu antes (ex.: um intruso no meio da celula) -> inconclusivo, para.
        """
        cx, cy = self.center(cell)
        for d in DIRS:
            hp = hits.get(d)
            if hp is None:
                dist = max_range
            else:
                dist = abs(hp[0] - cx) if d[0] else abs(hp[1] - cy)
            c = cell
            for k in range(1, max_cells + 1):
                n = (c[0] + d[0], c[1] + d[1])
                if not self.inside(n):
                    break
                boundary = (k - 0.5) * self.cell
                if hp is not None and abs(dist - boundary) <= tol:
                    self.set(c, n, WALL)
                    break
                if dist < boundary - tol:
                    break
                if dist > boundary + tol:
                    self.set(c, n, OPEN)
                    c = n
                else:
                    break
