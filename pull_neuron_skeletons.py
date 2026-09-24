"""
Roda no host (fora do container ROS). Baixa do neuPrint (hemibrain v1.2.1):
  - esqueletos 3D REAIS de todos os neuronios GF, LC4 e LPLC2
  - malhas das regioes do cerebro onde eles vivem (lobula, PVLP...) e o
    contorno do hemibrain
Tudo nas mesmas coordenadas (voxels de 8 nm), entao encaixa sem conversao.

  pip install neuprint-python numpy pandas
  export NEUPRINT_APPLICATION_CREDENTIALS=<seu token em neuprint.janelia.org>
  python3 pull_neuron_skeletons.py

Gera neurons_3d.json (~5-10 MB). Depois:
  python3 brain3d_build.py --neurons neurons_3d.json
"""
import json
import os
import re
import sys

import numpy as np
from neuprint import Client, NeuronCriteria as NC, fetch_neurons

TOKEN = os.environ.get("NEUPRINT_APPLICATION_CREDENTIALS", "")   # nunca escrever o token aqui
DATASET = "hemibrain:v1.2.1"
TYPES = {"GF": ["Giant Fiber", "GF"], "LC4": ["LC4"], "LPLC2": ["LPLC2"]}
ROIS = ["LO(R)", "LOP(R)", "ME(R)", "PVLP(R)", "AVLP(R)", "PLP(R)", "GNG", "SPS(R)", "IPS(R)"]
KEEP_EVERY = 6      # decimacao dos esqueletos (maior = arquivo menor)
MESH_CELL = 700     # decimacao das malhas, em voxels


def skeleton_to_neuron(df):
    """df: rowId, x, y, z, radius, link (link = pai, -1 na raiz)."""
    xyz = {int(r.rowId): (int(r.x), int(r.y), int(r.z)) for r in df.itertuples()}
    parent = {int(r.rowId): int(r.link) for r in df.itertuples()}
    children = {}
    for c, p in parent.items():
        children.setdefault(p, []).append(c)
    root = next(n for n, p in parent.items() if p == -1)
    # mantem raiz, pontas, ramificacoes e 1 a cada KEEP_EVERY nos
    order, depth, stack = [], {root: 0}, [root]
    while stack:
        n = stack.pop()
        order.append(n)
        for c in children.get(n, []):
            depth[c] = depth[n] + 1
            stack.append(c)
    keep = {n for n in order if n == root or len(children.get(n, [])) != 1 or depth[n] % KEEP_EVERY == 0}
    seg = []
    for n in keep:
        if n == root:
            continue
        p = parent[n]
        while p not in keep:
            p = parent[p]
        seg += [*xyz[p], *xyz[n]]
    # caminho principal: raiz -> no mais distante (pulsos de disparo andam por ele)
    far = max(depth, key=depth.get)
    path, n = [], far
    while n != -1:
        if n in keep:
            path.append(xyz[n])
        n = parent[n]
    path = path[::-1]
    return {"seg": seg, "path": [c for p in path for c in p]}


def parse_obj(txt):
    V, F = [], []
    for line in txt.splitlines():
        if line.startswith("v "):
            V.append([float(a) for a in line.split()[1:4]])
        elif line.startswith("f "):
            F.append([int(re.split("/", a)[0]) - 1 for a in line.split()[1:4]])
    return np.array(V), np.array(F, dtype=np.int64)


def decimate(V, F, cell):
    q = np.floor((V - V.min(0)) / cell).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel()
    n = inv.max() + 1
    V2 = np.zeros((n, 3)); np.add.at(V2, inv, V)
    V2 /= np.bincount(inv, minlength=n)[:, None]
    F2 = inv[F]
    ok = (F2[:, 0] != F2[:, 1]) & (F2[:, 1] != F2[:, 2]) & (F2[:, 0] != F2[:, 2])
    F2 = np.unique(np.sort(F2[ok], axis=1), axis=0)
    E = np.unique(np.sort(np.concatenate([F2[:, [0, 1]], F2[:, [1, 2]], F2[:, [0, 2]]]), axis=1), axis=0)
    return V2, E


def main():
    c = Client("https://neuprint.janelia.org", dataset=DATASET, token=TOKEN)
    out = {"space": "hemibrain raw (voxels 8 nm)", "schematic": False, "types": {}, "meshes": []}
    for key, names in TYPES.items():
        ids = []
        for nm in names:
            df, _ = fetch_neurons(NC(type=nm))
            if len(df):
                ids = df["bodyId"].tolist()
                break
        print(f"{key}: {len(ids)} neuronios")
        out["types"][key] = []
        for k, bid in enumerate(ids):
            try:
                sk = c.fetch_skeleton(bid, format="pandas", heal=True)
                out["types"][key].append({"id": int(bid), **skeleton_to_neuron(sk)})
            except Exception as e:
                print(f"  aviso: esqueleto {bid} falhou ({e})")
            if (k + 1) % 10 == 0:
                print(f"  {k + 1}/{len(ids)}")
    for roi in ROIS:
        try:
            obj = c.fetch_roi_mesh(roi)
            V, F = parse_obj(obj.decode() if isinstance(obj, bytes) else obj)
            V2, E = decimate(V, F, MESH_CELL)
            out["meshes"].append({"name": roi, "v": V2.round().astype(int).ravel().tolist(),
                                  "e": E.ravel().tolist()})
            print(f"malha {roi}: {len(V2)} vertices")
        except Exception as e:
            print(f"  aviso: malha {roi} indisponivel ({e})")
    with open("neurons_3d.json", "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print("salvo neurons_3d.json")


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("Defina o token do neuPrint: export NEUPRINT_APPLICATION_CREDENTIALS=...")
    main()
