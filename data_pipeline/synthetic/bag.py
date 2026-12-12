"""Write a synthetic episode as a rosbag2 bag (mcap storage), shaped like `make collect`'s real ones.

Same topic names, types and frames as the real recorder, so the real pipeline reads both alike
(`make preview`, `make export`, Foxglove, `ros2 bag info`). Needs no ROS install: messages are plain
dicts encoded with mcap_ros2 against the definitions in msgdefs.json (gen_msgdefs.py).

    bag = BagWriter(ep_dir / "ep_001")          # -> ep_dir/ep_001/ep_001_0.mcap + metadata.yaml
    bag.write("/odom", "nav_msgs/msg/Odometry", {...}, t_ns)
    bag.close()
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from mcap.writer import CompressionType
from mcap_ros2.writer import Writer

MSGDEFS = json.loads((Path(__file__).resolve().parent / "msgdefs.json").read_text())


def stamp(t_ns: int) -> dict:
    return {"sec": int(t_ns // 1_000_000_000), "nanosec": int(t_ns % 1_000_000_000)}


def header(t_ns: int, frame_id: str) -> dict:
    return {"stamp": stamp(t_ns), "frame_id": frame_id}


def quat_xyzw(q_wxyz) -> dict:
    w, x, y, z = (float(v) for v in q_wxyz)
    return {"x": x, "y": y, "z": z, "w": w}


def vec3(v) -> dict:
    return {"x": float(v[0]), "y": float(v[1]), "z": float(v[2])}


def transform(t_ns: int, parent: str, child: str, pos, q_wxyz) -> dict:
    return {"header": header(t_ns, parent), "child_frame_id": child,
            "transform": {"translation": vec3(pos), "rotation": quat_xyzw(q_wxyz)}}


def yaw_quat(yaw: float):
    return (math.cos(yaw / 2), 0.0, 0.0, math.sin(yaw / 2))


class BagWriter:
    def __init__(self, ep_dir: Path):
        self.dir = Path(ep_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.file = self.dir / f"{self.dir.name}_0.mcap"
        self._fh = open(self.file, "wb")
        # zstd chunks: depth frames compress ~4x. rosbag2's mcap plugin reads compressed chunks.
        self._w = Writer(self._fh, chunk_size=4 * 1024 * 1024, compression=CompressionType.ZSTD)
        self._schemas: dict[str, object] = {}
        self._types: dict[str, str] = {}
        self.counts: dict[str, int] = {}
        self.t_first: int | None = None
        self.t_last: int | None = None

    def write(self, topic: str, datatype: str, msg: dict, t_ns: int) -> None:
        if datatype not in self._schemas:
            self._schemas[datatype] = self._w.register_msgdef(datatype, MSGDEFS[datatype])
        if self._types.setdefault(topic, datatype) != datatype:
            raise ValueError(f"{topic}: {datatype} but earlier {self._types[topic]}")
        self._w.write_message(topic, self._schemas[datatype], msg, log_time=t_ns, publish_time=t_ns,
                              sequence=self.counts.get(topic, 0))
        self.counts[topic] = self.counts.get(topic, 0) + 1
        self.t_first = t_ns if self.t_first is None else min(self.t_first, t_ns)
        self.t_last = t_ns if self.t_last is None else max(self.t_last, t_ns)

    def close(self) -> None:
        self._w.finish()
        self._fh.close()
        self._write_metadata()

    def _write_metadata(self) -> None:
        """rosbag2 metadata.yaml, the same layout `ros2 bag record` wrote for the real episodes."""
        n = sum(self.counts.values())
        dur = (self.t_last or 0) - (self.t_first or 0)
        lines = ["rosbag2_bagfile_information:", "  version: 5", "  storage_identifier: mcap",
                 "  duration:", f"    nanoseconds: {dur}", "  starting_time:",
                 f"    nanoseconds_since_epoch: {self.t_first or 0}", f"  message_count: {n}",
                 "  topics_with_message_count:"]
        for topic, cnt in self.counts.items():
            lines += ["    - topic_metadata:", f"        name: {topic}", f"        type: {self._types[topic]}",
                      "        serialization_format: cdr", '        offered_qos_profiles: ""',
                      f"      message_count: {cnt}"]
        lines += ['  compression_format: ""', '  compression_mode: ""', "  relative_file_paths:",
                  f"    - {self.file.name}", "  files:", f"    - path: {self.file.name}", "      starting_time:",
                  f"        nanoseconds_since_epoch: {self.t_first or 0}", "      duration:",
                  f"        nanoseconds: {dur}", f"      message_count: {n}"]
        (self.dir / "metadata.yaml").write_text("\n".join(lines) + "\n")
