"""Scene appearance, the simulated 2D lidar and the GUI views. Import only after the SimulationApp exists."""

from __future__ import annotations

import math

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdShade


def bake_scan_lighting(stage, root: str, emissive_gain: float, diffuse_gain: float) -> int:
    """HM3D textures are photos with the house's real lighting baked in. Show them mostly as emission (so the
    scan looks like the photos, as in Habitat's flat shading) and keep a weak diffuse part, so the inserted
    person and robot still cast shadows on the floor and walls. From unitree_pointing_research/isaac_scene.py,
    plus the diffuse gain."""
    n = 0
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if not p.IsA(UsdShade.Shader):
            continue
        sh = UsdShade.Shader(p)
        if sh.GetIdAttr().Get() != "UsdPreviewSurface":
            continue
        dc = sh.GetInput("diffuseColor")
        conns = dc.GetAttr().GetConnections() if dc else []
        if not conns:
            continue
        tex = UsdShade.Shader(stage.GetPrimAtPath(conns[0].GetPrimPath()))
        epath = conns[0].GetPrimPath().GetParentPath().AppendChild("emissiveTex")
        etex = UsdShade.Shader(stage.GetPrimAtPath(epath))
        if not etex:
            etex = UsdShade.Shader.Define(stage, epath)
            etex.CreateIdAttr("UsdUVTexture")
            etex.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(tex.GetInput("file").Get())
            etex.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set("sRGB")
            st_src = tex.GetInput("st").GetAttr().GetConnections()
            st_in = etex.CreateInput("st", Sdf.ValueTypeNames.Float2)
            if st_src:
                st_in.GetAttr().SetConnections(st_src)
            etex.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
            sh.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(etex.ConnectableAPI(), "rgb")
        (etex.GetInput("scale") or etex.CreateInput("scale", Sdf.ValueTypeNames.Float4)).Set(
            Gf.Vec4f(emissive_gain, emissive_gain, emissive_gain, 1.0))
        (tex.GetInput("scale") or tex.CreateInput("scale", Sdf.ValueTypeNames.Float4)).Set(
            Gf.Vec4f(diffuse_gain, diffuse_gain, diffuse_gain, 1.0))
        sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.85)
        n += 1
    return n


def add_lights(stage, dome_intensity: float, color_temp: float, key_pos, key_intensity: float) -> None:
    """Shadowless dome (ambient on everything, like the baked light) + one shadowed sphere light near the
    ceiling between the robot and the person, which gives the person and the robot shape and contact shadows."""
    UsdGeom.Xform.Define(stage, "/World/SynthLights")
    dome = UsdLux.DomeLight.Define(stage, "/World/SynthLights/Dome")
    dome.CreateIntensityAttr(dome_intensity)
    dome.CreateEnableColorTemperatureAttr(True)
    dome.CreateColorTemperatureAttr(color_temp)
    UsdLux.ShadowAPI.Apply(dome.GetPrim()).CreateShadowEnableAttr(False)
    key = UsdLux.SphereLight.Define(stage, "/World/SynthLights/Key")
    key.CreateIntensityAttr(key_intensity)
    key.CreateRadiusAttr(0.25)
    key.CreateEnableColorTemperatureAttr(True)
    key.CreateColorTemperatureAttr(color_temp)
    UsdGeom.XformCommonAPI(key).SetTranslate(Gf.Vec3d(*map(float, key_pos)))


class Lidar2D:
    """/scan like Roxy's (pointcloud_to_laserscan of the Go2's L1): 360 beams, 1 deg, frame base_link, inf where
    nothing is hit. PhysX ray casts against every collider (scan, person's capsule), at three heights above the
    floor (a height band, as pointcloud_to_laserscan keeps), nearest hit per beam. The robot's own colliders are
    skipped (with GPU physics their scene-query poses are not kept up to date)."""

    def __init__(self, robot_prefix: str, heights=(0.15, 0.35, 0.60), max_range: float = 12.0, n: int = 361):
        from omni.physx import get_physx_scene_query_interface

        self.sq = get_physx_scene_query_interface()
        self.prefix, self.heights, self.max_range = robot_prefix, heights, max_range
        self.angles = np.linspace(-math.pi, math.pi, n)

    def scan(self, x: float, y: float, yaw: float) -> list[float]:
        out = []
        for a in self.angles:
            d = (math.cos(yaw + a), math.sin(yaw + a), 0.0)
            best = math.inf
            for h in self.heights:
                hit = [math.inf]

                def report(h_, hit=hit):
                    if not str(h_.collision).startswith(self.prefix) and h_.distance < hit[0]:
                        hit[0] = h_.distance
                    return True

                self.sq.raycast_all((x, y, h), d, self.max_range, report)
                best = min(best, hit[0])
            out.append(best)
        return out


def open_robot_view(camera_prim: str, width: int = 640, height: int = 480):
    """GUI: a second viewport window showing what the robot's Orbbec sees."""
    try:
        from omni.kit.viewport.utility import create_viewport_window

        w = create_viewport_window("Orbbec Gemini 335 (robot camera)", width=width, height=height,
                                   position_x=40, position_y=60)
        w.viewport_api.camera_path = camera_prim
        return w
    except Exception as e:   # noqa: BLE001
        print(f"[synth] could not open the robot camera viewport: {e}")
        return None
