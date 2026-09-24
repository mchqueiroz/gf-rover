"""Leitura de PLY binario (malhas do pacote flybrains) e decimacao por agrupamento em grade."""
import re
import numpy as np


def load_ply(path):
    data = open(path, "rb").read()
    end = data.index(b"end_header\n") + len(b"end_header\n")
    hdr = data[:end].decode()
    nv = int(re.search(r"element vertex (\d+)", hdr).group(1))
    nf = int(re.search(r"element face (\d+)", hdr).group(1))
    V = np.frombuffer(data, dtype="<f4", count=nv * 3, offset=end).reshape(-1, 3).astype(np.float64)
    rec = np.dtype([("n", "u1"), ("i", "<i4", (3,))])
    F = np.frombuffer(data, dtype=rec, count=nf, offset=end + nv * 12)
    assert (F["n"] == 3).all(), "so triangulos"
    return V, F["i"].astype(np.int64)


def decimate(V, F, cell):
    q = np.floor((V - V.min(0)) / cell).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel()
    n = inv.max() + 1
    V2 = np.zeros((n, 3)); np.add.at(V2, inv, V)
    V2 /= np.bincount(inv, minlength=n)[:, None]
    F2 = inv[F]
    ok = (F2[:, 0] != F2[:, 1]) & (F2[:, 1] != F2[:, 2]) & (F2[:, 0] != F2[:, 2])
    return V2, np.unique(np.sort(F2[ok], axis=1), axis=0)


def edges(F):
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [0, 2]]])
    return np.unique(np.sort(E, axis=1), axis=0)
