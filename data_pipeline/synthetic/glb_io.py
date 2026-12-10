"""(Copied from ~/unitree_pointing_research/scripts/glb_io.py.) Minimal numpy GLB reader (positions, COLOR_0, indices) -- enough for HM3D GLBs.
HM3D v0.2 GLBs place meshes on flat nodes without transforms; we still honour node.matrix /
translation/rotation/scale if present."""
import json
import struct

import numpy as np

_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _read(path):
    with open(path, "rb") as f:
        data = f.read()
    off = 12
    js, binbuf = None, None
    while off < len(data):
        ln, typ = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + ln]
        if typ == 0x4E4F534A:
            js = json.loads(chunk)
        elif typ == 0x004E4942:
            binbuf = chunk
        off += 8 + ln
    return js, binbuf


def _accessor(js, buf, idx):
    a = js["accessors"][idx]
    bv = js["bufferViews"][a["bufferView"]]
    dt = np.dtype(_CT[a["componentType"]])
    nc = _NC[a["type"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride", 0)
    if stride and stride != dt.itemsize * nc:
        raw = np.frombuffer(buf, dtype=np.uint8, count=stride * a["count"], offset=start).reshape(a["count"], stride)
        arr = raw[:, : dt.itemsize * nc].copy().view(dt).reshape(a["count"], nc)
    else:
        arr = np.frombuffer(buf, dtype=dt, count=a["count"] * nc, offset=start).reshape(a["count"], nc)
    if a.get("normalized") and dt.kind in "ui":
        arr = arr.astype(np.float32) / np.iinfo(dt).max
    return arr


def _node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=float).reshape(4, 4).T
    M = np.eye(4)
    if "scale" in n:
        M = np.diag(list(n["scale"]) + [1.0]) @ M
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        Rm = np.eye(4)
        Rm[:3, :3] = R
        M = Rm @ M
    if "translation" in n:
        T = np.eye(4)
        T[:3, 3] = n["translation"]
        M = T @ M
    return M


def load_glb(path, want_color=False):
    """Returns (V Nx3 float64, F Mx3 int64, C Nx3 uint8 or None) concatenated over all mesh nodes."""
    js, buf = _read(path)
    Vs, Fs, Cs = [], [], []
    nv = 0

    def visit(ni, parent):
        nonlocal nv
        n = js["nodes"][ni]
        M = parent @ _node_matrix(n)
        if "mesh" in n:
            for prim in js["meshes"][n["mesh"]]["primitives"]:
                if prim.get("mode", 4) != 4:
                    continue
                P = _accessor(js, buf, prim["attributes"]["POSITION"]).astype(np.float64)
                P = P @ M[:3, :3].T + M[:3, 3]
                if "indices" in prim:
                    I = _accessor(js, buf, prim["indices"]).reshape(-1, 3).astype(np.int64)
                else:
                    I = np.arange(len(P)).reshape(-1, 3)
                Vs.append(P)
                Fs.append(I + nv)
                nv += len(P)
                if want_color:
                    if "COLOR_0" in prim["attributes"]:
                        c = _accessor(js, buf, prim["attributes"]["COLOR_0"])[:, :3]
                        if c.dtype.kind == "f":
                            c = np.round(c * 255)
                        Cs.append(c.astype(np.uint8))
                    else:
                        Cs.append(np.zeros((len(P), 3), np.uint8))
        for c in n.get("children", []):
            visit(c, M)

    scene = js["scenes"][js.get("scene", 0)]
    for r in scene["nodes"]:
        visit(r, np.eye(4))
    V = np.concatenate(Vs)
    F = np.concatenate(Fs)
    C = np.concatenate(Cs) if want_color else None
    return V, F, C
