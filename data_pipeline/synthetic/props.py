"""Props placed in the scans: the real sessions' targets (dustbin, chair, shoes, standing fan, broom; doors come
from the scans) plus more household objects sim can add. Pure Python (no Isaac).

Sources: NVIDIA's Isaac 5.1 asset server (referenced by URL, cached by Kit) and Poly Haven (CC0 glTF, converted
to USD by prepare_assets.py, with recoloured variants). prepare_assets.py measures every entry (units, up axis,
size) into data/synthetic/_assets/props_catalog.json, which the sampler and the simulator use.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ASSETS = Path(os.environ.get("SYNTH_ASSETS", REPO / "data" / "synthetic" / "_assets"))
CATALOG = ASSETS / "props_catalog.json"
S3 = "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets"
ENV = f"{S3}/Isaac/5.1/Isaac/Environments"
WH = f"{S3}/DigitalTwin/Assets/Warehouse"

# category: noun as said in the instruction ("Go to that <noun>"), plural nouns use "those"
NOUNS = {"dustbin": "dustbin", "chair": "chair", "shoes": "shoes", "fan": "fan", "broom": "broom",
         "basket": "basket", "bucket": "bucket", "stool": "stool", "plant": "plant", "box": "box",
         "sign": "sign", "vase": "vase", "door": "door"}
PLURAL = {"shoes"}
REAL_TAXONOMY = ("dustbin", "chair", "shoes", "fan", "broom", "door")   # T1..T6 of the real sessions

# (name, category, source, colour). source "ph:<id>" = Poly Haven model, "url:<...>" = NVIDIA USD.
# Recoloured Poly Haven variants: (name, category, "ph:<id>", colour, recolour mode) with mode hue|tint.
BASE = [
    ("ph_metal_trash_can", "dustbin", "ph:metal_trash_can", "grey"),
    ("nv_office_trashcan", "dustbin", f"url:{ENV}/Office/Props/SM_TrashCan.usd", "grey"),
    ("nv_office_trashcan_01", "dustbin", f"url:{ENV}/Office/Props/SM_TrashCan_01.usd", "black"),
    ("nv_office_trashcan_02", "dustbin", f"url:{ENV}/Office/Props/SM_TrashCan_02.usd", "grey"),
    ("nv_hospital_trashcan", "dustbin", f"url:{ENV}/Hospital/Props/SM_TrashCan.usd", "grey"),
    ("nv_domed_bin_blue", "dustbin", f"url:{WH}/Facilities/Trash_Cans/DomedWasteTrashCan_B/DomedWasteTrashCan_B01_Blue_01.usd", "blue"),
    ("nv_domed_bin_gray", "dustbin", f"url:{WH}/Facilities/Trash_Cans/DomedWasteTrashCan_B/DomedWasteTrashCan_B01_Gray_01.usd", "grey"),
    ("ph_monobloc_chair", "chair", "ph:plastic_monobloc_chair_01", "white"),
    ("ph_school_chair", "chair", "ph:SchoolChair_01", "blue"),
    ("ph_painted_chair", "chair", "ph:painted_wooden_chair_01", "green"),
    ("ph_dining_chair", "chair", "ph:dining_chair_02", "black"),
    ("nv_office_chair", "chair", f"url:{ENV}/Office/Props/SM_Chair.usd", "black"),
    ("ph_rubber_boots", "shoes", "ph:rubber_boots", "green"),
    ("nv_pedestal_fan_a01", "fan", f"url:{WH}/Equipment/Fans/Pedestal_A/PedestalFan_A01_01.usd", "black"),
    ("nv_pedestal_fan_a02", "fan", f"url:{WH}/Equipment/Fans/Pedestal_A/PedestalFan_A02_01.usd", "white"),
    ("ph_plastic_broom", "broom", "ph:plastic_broom", "red"),
    ("ph_wooden_broom", "broom", "ph:wooden_broom", "brown"),
    ("ph_wicker_basket_01", "basket", "ph:wicker_basket_01", "brown"),
    ("ph_wicker_basket_02", "basket", "ph:wicker_basket_02", "brown"),
    ("ph_wooden_bucket", "bucket", "ph:wooden_bucket_01", "brown"),
    ("ph_painted_stool", "stool", "ph:painted_wooden_stool", "green"),
    ("nv_shop_stool", "stool", f"url:{WH}/Furnishing/Seating/Stools/Shop_A/ShopStool_A01_01.usd", "black"),
    ("nv_metal_stool_red", "stool", f"url:{WH}/Furnishing/Seating/Stools/IndustrialMetal_A/IndustrialMetalStool_A01_Red_01.usd", "red"),
    ("nv_office_plant_01", "plant", f"url:{ENV}/Office/Props/SM_Plant01.usd", "green"),
    ("nv_office_plant_02", "plant", f"url:{ENV}/Office/Props/SM_Plant02.usd", "green"),
    ("nv_office_plant_03", "plant", f"url:{ENV}/Office/Props/SM_Plant03.usd", "green"),
    ("ph_plastic_crate", "box", "ph:plastic_crate_02", "blue"),
    ("ph_plastic_container", "box", "ph:plastic_container", "grey"),
    ("ph_wet_floor_sign", "sign", "ph:WetFloorSign_01", "yellow"),
    ("ph_ceramic_vase", "vase", "ph:ceramic_vase_01", "white"),
]
VARIANTS = [   # same shapes, other colours: the multi-colour brooms of T5, the real green dustbin, ...
    ("ph_plastic_broom_blue", "broom", "ph:plastic_broom", "blue", "hue"),
    ("ph_plastic_broom_green", "broom", "ph:plastic_broom", "green", "hue"),
    ("ph_plastic_broom_yellow", "broom", "ph:plastic_broom", "yellow", "hue"),
    ("ph_metal_trash_can_green", "dustbin", "ph:metal_trash_can", "green", "tint"),
    ("ph_metal_trash_can_blue", "dustbin", "ph:metal_trash_can", "blue", "tint"),
    ("ph_monobloc_chair_green", "chair", "ph:plastic_monobloc_chair_01", "green", "tint"),
    ("ph_monobloc_chair_blue", "chair", "ph:plastic_monobloc_chair_01", "blue", "tint"),
    ("ph_rubber_boots_black", "shoes", "ph:rubber_boots", "black", "tint"),
    ("ph_rubber_boots_red", "shoes", "ph:rubber_boots", "red", "hue"),
    ("ph_rubber_boots_blue", "shoes", "ph:rubber_boots", "blue", "hue"),
]
# Per-asset fixes applied by prepare_assets.py:
#   ph_parts: prims (name contains) switched off in a Poly Haven model (metal_trash_can holds two cans + lids)
#   scale: extra uniform scale (the pedestal fans are 1.8 m industrial ones; home standing fans are ~1.3 m)
#   lie_deg: rotation about x after making it Z-up: brooms lie on the floor instead of balancing on their heads
PH_PARTS_OFF = {"metal_trash_can": ("rust", "lid")}
SCALE = {"fan": 0.72}
LIE_DEG = {"broom": 90.0}

COLOURS = {"red": (0.80, 0.10, 0.10), "blue": (0.15, 0.30, 0.85), "green": (0.15, 0.60, 0.20),
           "yellow": (0.95, 0.80, 0.10), "black": (0.08, 0.08, 0.08), "white": (0.9, 0.9, 0.9),
           "grey": (0.5, 0.5, 0.5), "brown": (0.45, 0.30, 0.15)}


def load_catalog() -> dict:
    """name -> entry (category, noun, colour, usd, scale, rot_x_deg, footprint (dx, dy), height, ...)."""
    return json.loads(CATALOG.read_text())["props"]


def by_category(catalog: dict) -> dict:
    out: dict = {}
    for name, e in catalog.items():
        if e.get("ok", True):
            out.setdefault(e["category"], []).append(name)
    return out
