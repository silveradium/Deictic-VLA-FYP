"""One-time asset preparation (Isaac Sim, headless): props + extra scans.

  ~/IsaacLab/isaaclab.sh -p data_pipeline/synthetic/prepare_assets.py      (conda env env_isaaclab)

1. Poly Haven glTFs (data/synthetic/_assets/downloads/polyhaven/<id>/) -> USD (_assets/props/ph/<id>/<id>.usd),
   Kit asset converter, UsdPreviewSurface materials.
2. Recoloured variants (props.VARIANTS): recoloured copies of the base-colour textures + a .usda that references
   the base asset and points its texture inputs at the copies.
3. Every prop measured (units, up axis, bounding box) -> _assets/props_catalog.json: how to scale/rotate it to
   metres, Z up, and where its base and footprint are.
4. MP3D 17DRP5sb8fy (Habitat's free MP3D scene, data/habitat) -> _assets/scenes/17DRP5sb8fy/..._raw.usd with
   triangle-mesh colliders, like the HM3D scans.
5. _assets/props_lineup.png: every prop rendered side by side, to check scale and orientation by eye.
"""

from __future__ import annotations

import asyncio
import colorsys
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from props import ASSETS, BASE, CATALOG, COLOURS, LIE_DEG, NOUNS, PH_PARTS_OFF, REPO, SCALE, VARIANTS  # noqa: E402

from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True, "width": 1600, "height": 900})

import numpy as np  # noqa: E402
from isaacsim.core.utils.extensions import enable_extension  # noqa: E402

enable_extension("omni.kit.asset_converter")
app.update()
import omni.kit.asset_converter as ac  # noqa: E402
import omni.usd  # noqa: E402
from PIL import Image  # noqa: E402
from pxr import Gf, Sdf, Usd, Usd
enable_extension("omni.kit.asset_converter")
app.update()
import omni.kit.asset_converter as ac  # noqa: E402
import omni.usd  # noqa: E402
from PIL import Image  # noqGeom, UsdLux, UsdPhysics, UsdShade  # noqa: E402

PH_DL = ASSETS / "downloads" / "polyhaven"
PH_OUT = ASSETS / "props" / "ph"
SCN_OUT = ASSETS / "scenes"


async def _convert(src, dst):
    ctx = ac.AssetConverterContext()
    ctx.ignore_materials, ctx.ignore_animations, ctx.ignore_camera, ctx.ignore_light = False, True, True, True
    ctx.use_meter_as_world_unit = True
    ctx.embed_textures = True
    ctx.export_preview_surface = True
    task = ac.get_instance().create_converter_task(str(src), str(dst), None, ctx)
    ok = await task.wait_until_finished()
    if not ok:
        print("CONVERT FAILED", src, task.get_status(), task.get_error_message(), flush=True)
    return ok


def convert(src, dst) -> bool:
    if Path(dst).exists():
        return True
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    return asyncio.get_event_loop().run_until_complete(_convert(src, dst))


def ph_usd(pid: str) -> Path:
    """The converted model, or a wrapper with some parts switched off (props.PH_PARTS_OFF)."""
    if pid not in PH_PARTS_OFF:
        return PH_OUT / pid / f"{pid}.usd"
    out = PH_OUT / pid / f"{pid}_single.usda"
    if not out.exists():
        base = Usd.Stage.Open(str(PH_OUT / pid / f"{pid}.usd"))
        st = Usd.Stage.CreateNew(str(out))
        UsdGeom.SetStageUpAxis(st, UsdGeom.GetStageUpAxis(base))
        UsdGeom.SetStageMetersPerUnit(st, UsdGeom.GetStageMetersPerUnit(base))
        prim = st.DefinePrim(base.GetDefaultPrim().GetPath(), base.GetDefaultPrim().GetTypeName())
        prim.GetReferences().AddReference(f"./{pid}.usd")
        st.SetDefaultPrim(prim)
        off = [p for p in st.Traverse() if any(k in p.GetName().lower() for k in PH_PARTS_OFF[pid])]
        for p in off:
            if p.IsValid() and p.IsActive():
                p.SetActive(False)
        st.GetRootLayer().Save()
        print(f"[assets] {pid}: {len(off)} part(s) switched off -> {out.name}", flush=True)
    return out


# ---------------------------------------------------------------- 1. Poly Haven -> USD
for pid in sorted({s[2][3:] for s in BASE + VARIANTS if s[2].startswith("ph:")}):
    ok = convert(PH_DL / pid / f"{pid}.gltf", ph_usd(pid))
    print(f"[assets] {pid}: {'ok' if ok else 'FAILED'}", flush=True)


# ---------------------------------------------------------------- 2. recoloured variants
def diffuse_textures(stage):
    """(attribute, resolved path) of every base-colour texture input."""
    out = []
    for p in stage.Traverse():
        if not p.IsA(UsdShade.Shader):
            continue
        sh = UsdShade.Shader(p)
        if sh.GetIdAttr().Get() != "UsdUVTexture":
            continue
        a = sh.GetInput("file")
        v = a.Get() if a else None
        if v and any(k in v.path.lower() for k in ("diff", "basecolor", "albedo", "base_color", "col")):
            out.append((a.GetAttr(), v.resolvedPath or v.path))
    return out


def recolour(src: str, dst: Path, colour: str, mode: str) -> None:
    hsv = np.asarray(Image.open(src).convert("RGB").convert("HSV"), np.float32) / 255.0
    th, ts, tv = colorsys.rgb_to_hsv(*COLOURS[colour])
    if mode == "hue":                           # coloured parts take the new hue, neutral parts stay
        m = hsv[..., 1] > 0.2
        hsv[..., 0] = np.where(m, th, hsv[..., 0])
        if colour == "yellow":
            hsv[..., 2] = np.where(m, np.clip(hsv[..., 2] * 1.25, 0, 1), hsv[..., 2])
    else:                                       # tint a grey / white surface
        if colour == "black":
            hsv[..., 2] *= 0.22
            hsv[..., 1] *= 0.3
        else:
            hsv[..., 0] = th
            hsv[..., 1] = np.clip(0.35 + 0.6 * ts, 0, 1)
            hsv[..., 2] = np.clip(hsv[..., 2] * (0.55 + 0.45 * tv), 0, 1)
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(hsv, 0, 1) * 255).astype(np.uint8), "HSV").convert("RGB").save(dst)


def make_variant(name, pid, colour, mode) -> Path:
    out = PH_OUT / pid / f"{name}.usda"
    if out.exists():
        return out
    base_path = ph_usd(pid)
    base = Usd.Stage.Open(str(base_path))
    root = base.GetDefaultPrim().GetPath()
    st = Usd.Stage.CreateNew(str(out))
    UsdGeom.SetStageUpAxis(st, UsdGeom.GetStageUpAxis(base))
    UsdGeom.SetStageMetersPerUnit(st, UsdGeom.GetStageMetersPerUnit(base))
    prim = st.DefinePrim(root, base.GetDefaultPrim().GetTypeName())
    prim.GetReferences().AddReference(f"./{base_path.name}")
    st.SetDefaultPrim(prim)
    n = 0
    for attr, path in diffuse_textures(st):
        dst = PH_OUT / pid / "variants" / f"{name}_{Path(path).stem}.png"
        if not dst.exists():
            recolour(path, dst, colour, mode)
        attr.Set(Sdf.AssetPath(f"./variants/{dst.name}"))
        n += 1
    st.GetRootLayer().Save()
    print(f"[assets] variant {name}: {n} texture(s) recoloured {colour} ({mode})", flush=True)
    return out


# ---------------------------------------------------------------- 3. measure
def measure(usd: str) -> dict:
    st = Usd.Stage.Open(usd)
    up = UsdGeom.GetStageUpAxis(st)
    mpu = UsdGeom.GetStageMetersPerUnit(st) or 1.0
    dp = st.GetDefaultPrim() or next(iter(st.GetPseudoRoot().GetChildren()))
    bb = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render]).ComputeWorldBound(dp)
    r = bb.ComputeAlignedRange()
    lo, hi = np.array(r.GetMin()) * mpu, np.array(r.GetMax()) * mpu
    if up == "Y":                                # Y-up -> Z-up: rotate +90 deg about X: (x, y, z) -> (x, -z, y)
        lo, hi = np.array([lo[0], -hi[2], lo[1]]), np.array([hi[0], -lo[2], hi[1]])
    return {"up_axis": up, "meters_per_unit": mpu, "rot_x_deg": 90.0 if up == "Y" else 0.0,
            "bbox_min": lo.tolist(), "bbox_max": hi.tolist(), "size": (hi - lo).tolist(),
            "default_prim": str(dp.GetPath())}


catalog = {}
for spec in BASE + VARIANTS:
    name, cat, src, colour = spec[:4]
    if len(spec) == 5:
        usd = str(make_variant(name, src[3:], colour, spec[4]))
    else:
        usd = str(ph_usd(src[3:])) if src.startswith("ph:") else src[4:]
    try:
        m = measure(usd)
        sc, lie = SCALE.get(cat, 1.0), LIE_DEG.get(cat, 0.0)
        lo, hi = np.array(m["bbox_min"]), np.array(m["bbox_max"])
        C = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) * sc
        a = np.radians(lie)
        Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        C = C @ Rx.T
        m.update({"scale": sc, "lie_deg": lie, "placed_bbox_min": C.min(0).tolist(), "placed_bbox_max": C.max(0).tolist(),
                  "size": (C.max(0) - C.min(0)).tolist()})
        size = m["size"]
        ok = 0.04 < size[2] < 2.0 and max(size[0], size[1]) < 1.6
        e = {"category": cat, "noun": NOUNS[cat], "colour": colour, "usd": usd, "source": src.split(":")[0],
             **m, "ok": bool(ok)}
        catalog[name] = e
        print(f"[assets] {name:28s} {cat:8s} size {np.round(size, 2)} up {m['up_axis']} mpu {m['meters_per_unit']}"
              f"{'' if ok else '  <-- REJECTED (size)'}", flush=True)
    except Exception as ex:   # noqa: BLE001
        print(f"[assets] {name}: measure failed: {ex!r}", flush=True)
CATALOG.write_text(json.dumps({"props": catalog}, indent=1) + "\n")
print(f"[assets] wrote {CATALOG} ({sum(e['ok'] for e in catalog.values())} usable)", flush=True)

# ---------------------------------------------------------------- 4. MP3D 17DRP5sb8fy scan
glb = REPO / "data" / "habitat" / "scene_datasets" / "mp3d" / "17DRP5sb8fy" / "17DRP5sb8fy.glb"
raw = SCN_OUT / "17DRP5sb8fy" / "17DRP5sb8fy_raw.usd"
if glb.exists():
    fresh = not raw.exists()
    convert(glb, raw)
    if fresh:
        st = Usd.Stage.Open(str(raw))
        n = 0
        for p in st.Traverse():
            if p.IsA(UsdGeom.Mesh):
                UsdPhysics.CollisionAPI.Apply(p)
                UsdPhysics.MeshCollisionAPI.Apply(p).CreateApproximationAttr("none")
                n += 1
        st.GetRootLayer().Save()
        print(f"[assets] 17DRP5sb8fy: {n} meshes with colliders -> {raw}", flush=True)

# ---------------------------------------------------------------- 5. lineup render
ctx = omni.usd.get_context()
ctx.new_stage()
for _ in range(5):
    app.update()
stage = ctx.get_stage()
UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
UsdGeom.SetStageMetersPerUnit(stage, 1.0)
dome = UsdLux.DomeLight.Define(stage, "/World/Dome")
dome.CreateIntensityAttr(1200.0)
sun = UsdLux.DistantLight.Define(stage, "/World/Sun")
sun.CreateIntensityAttr(2500.0)
UsdGeom.XformCommonAPI(sun).SetRotate(Gf.Vec3f(-45, 0, 30))
plane = UsdGeom.Mesh.Define(stage, "/World/Floor")
plane.CreatePointsAttr([(-2, -2, 0), (30, -2, 0), (30, 12, 0), (-2, 12, 0)])
plane.CreateFaceVertexCountsAttr([4])
plane.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
plane.CreateDisplayColorAttr([(0.75, 0.72, 0.68)])
names = [n for n, e in catalog.items() if e["ok"]]
cols = 11
for i, n in enumerate(names):
    e = catalog[n]
    x, y = (i % cols) * 1.3, (i // cols) * 1.6
    p = UsdGeom.Xform.Define(stage, f"/World/P_{i}")
    p.GetPrim().GetReferences().AddReference(e["usd"])
    lo, hi = np.array(e["placed_bbox_min"]), np.array(e["placed_bbox_max"])
    xf = UsdGeom.Xformable(p)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp().Set(Gf.Vec3d(x - 0.5 * (lo[0] + hi[0]), y - 0.5 * (lo[1] + hi[1]), -lo[2]))
    xf.AddRotateXOp(opSuffix="lie").Set(e["lie_deg"])
    xf.AddScaleOp(opSuffix="fix").Set(Gf.Vec3f(e["scale"]))
    xf.AddRotateXOp().Set(e["rot_x_deg"])
    xf.AddScaleOp().Set(Gf.Vec3f(e["meters_per_unit"]))
cam = UsdGeom.Camera.Define(stage, "/World/Cam")
cam.CreateFocalLengthAttr(18.0)
cam.CreateClippingRangeAttr(Gf.Vec2f(0.05, 200))
rows = (len(names) + cols - 1) // cols
cx, cy = (cols - 1) * 1.3 / 2, (rows - 1) * 1.6 / 2
eye = Gf.Vec3d(cx, cy - 13.0, 8.0)
m = Gf.Matrix4d().SetLookAt(eye, Gf.Vec3d(cx, cy, 0.4), Gf.Vec3d(0, 0, 1)).GetInverse()
UsdGeom.Xformable(cam).AddTransformOp().Set(m)
import omni.replicator.core as rep  # noqa: E402

rp = rep.create.render_product("/World/Cam", (1600, 900))
ann = rep.AnnotatorRegistry.get_annotator("rgb")
ann.attach([rp])
for _ in range(120):
    app.update()
rep.orchestrator.step(rt_subframes=8)
img = ann.get_data()
Image.fromarray(np.asarray(img)[..., :3]).save(ASSETS / "props_lineup.png")
with open(ASSETS / "props_lineup.txt", "w") as f:
    for i, n in enumerate(names):
        f.write(f"{i // cols},{i % cols},{n}\n")
print(f"[assets] lineup -> {ASSETS / 'props_lineup.png'}", flush=True)
os._exit(0)
