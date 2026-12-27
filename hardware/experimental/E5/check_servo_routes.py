"""Check the published E5 bus paths, socket frames and rest pose against the replay."""

import base64
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "hardware"))
from glb import Model


def check():
    models = ROOT / "frontend/models"
    scene = Model(models / "microquack-e5.glb")
    data = json.loads(
        (ROOT / "hardware/data/motor_routes.json").read_text(encoding="utf8")
    )
    with gzip.open(models / "e5-cables.bin", "rt", encoding="utf8") as f:
        _, _, replay = json.load(f)
    motors = {m["motor_id"]: m for m in data["motors"]}
    sockets = {0: data["adapter_ports"]}
    for i, m in motors.items():
        sockets[i] = m["sockets"]
        local = np.linalg.inv(scene.world(m["node_name"]))
        for label, x in [("A", 39.875), ("B", 30.375)]:
            seat = sockets[i][label]
            center = local @ np.r_[seat["center_mm"], 1]
            np.testing.assert_allclose(center[:3], [x, 177.7, 16.71], atol=0.02)
            np.testing.assert_allclose(
                local[:3, :3] @ seat["normal"], [0, 0, 1], atol=0.001
            )
    used = set()
    matched = set()
    for port, chain in [
        (1, [33, 32, 31, 30, 10, 11, 12, 13, 14]),
        (2, [20, 21, 22, 23, 24]),
    ]:
        for i, j in zip([0] + chain, chain):
            target = motors[j]
            cable = target["incoming"]
            assert cable["port"] == port
            assert (
                target["power_from"]
                == target["data_from"]
                == (f"motor:{i}" if i else "servo_adapter")
            )
            pts = np.asarray(cable["points_mm"])
            assert np.isfinite(pts).all()
            if not i:
                assert cable["source_socket"] == f"P{port}"
            for node, key, tail in [
                (i, "source_socket", pts[0]),
                (j, "target_socket", pts[-1]),
            ]:
                label = cable[key]
                assert (node, label) not in used
                used.add((node, label))
                seat = sockets[node][label]
                offset = tail - seat["center_mm"]
                distance = offset @ seat["normal"]
                assert 2.39 <= distance <= 4.21
                np.testing.assert_allclose(
                    offset, distance * np.array(seat["normal"]), atol=0.002
                )
            name = f"{i}-{j}"
            if name in replay:
                packed, count, hits = replay[name]
                rest = (
                    np.frombuffer(base64.b64decode(packed), dtype="<i2").reshape(
                        726, count, 3
                    )[0]
                    / 80
                )
                np.testing.assert_allclose(pts, rest, atol=0.03)
                print(name, sum(bool(x) for x in hits[1:]), "flagged motion frames")
                matched.add(name)
    assert len(used) == 28 and len(matched) == len(replay) == 10


if __name__ == "__main__":
    check()
