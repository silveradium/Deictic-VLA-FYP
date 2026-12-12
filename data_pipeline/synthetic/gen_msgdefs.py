"""Build msgdefs.json: the full ROS 2 message definitions the synthetic bags are written with.

rosbag2's mcap storage stores, per topic type, the .msg text followed by every type it depends on
("====...\nMSG: pkg/Type\n<text>"). The bag writer (bag.py) needs those texts but should not need a ROS
install, so they are generated once here and committed:

  python3 data_pipeline/synthetic/gen_msgdefs.py      # needs /opt/ros/humble and go2_sdk/src/go2_interfaces

Re-run only when a new message type is added to TYPES.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SEARCH = [Path("/opt/ros/humble/share"), REPO / "go2_sdk" / "src"]
TYPES = [
    "std_msgs/msg/String", "nav_msgs/msg/Odometry", "tf2_msgs/msg/TFMessage", "sensor_msgs/msg/CompressedImage",
    "sensor_msgs/msg/Image", "sensor_msgs/msg/CameraInfo", "sensor_msgs/msg/LaserScan", "sensor_msgs/msg/JointState",
    "geometry_msgs/msg/Twist", "go2_interfaces/msg/Go2State", "go2_interfaces/msg/IMU",
]
PRIMITIVES = {"bool", "byte", "char", "float32", "float64", "int8", "uint8", "int16", "uint16", "int32", "uint32",
              "int64", "uint64", "string", "wstring", "time", "duration"}


def msg_text(pkg: str, name: str) -> str:
    for root in SEARCH:
        p = root / pkg / "msg" / f"{name}.msg"
        if p.exists():
            return p.read_text()
    raise FileNotFoundError(f"{pkg}/msg/{name}.msg not found in {SEARCH}")


def deps(pkg: str, text: str) -> list[tuple[str, str]]:
    out = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        typ = re.sub(r"(<=\d+)?(\[.*\])?$", "", line.split()[0])   # drop array / bounded-string suffixes
        typ = re.sub(r"<=\d+$", "", typ)
        if typ in PRIMITIVES:                                      # (constants are always primitives)
            continue
        if "/" in typ:
            p, n = typ.split("/")[0], typ.split("/")[-1]
        elif typ == "Header":
            p, n = "std_msgs", "Header"
        else:
            p, n = pkg, typ
        out.append((p, n))
    return out


def full_definition(datatype: str) -> str:
    pkg, _, name = datatype.split("/")
    main = msg_text(pkg, name)
    seen, order, stack = set(), [], deps(pkg, main)
    while stack:
        p, n = stack.pop(0)
        if (p, n) in seen:
            continue
        seen.add((p, n))
        t = msg_text(p, n)
        order.append((p, n, t))
        stack.extend(deps(p, t))
    parts = [main.rstrip("\n")]
    for p, n, t in order:
        parts.append("=" * 80 + f"\nMSG: {p}/{n}\n" + t.rstrip("\n"))
    return "\n".join(parts) + "\n"


def main() -> None:
    defs = {t: full_definition(t) for t in TYPES}
    out = HERE / "msgdefs.json"
    out.write_text(json.dumps(defs, indent=1) + "\n")
    print(f"wrote {out}: {', '.join(defs)}")


if __name__ == "__main__":
    main()
