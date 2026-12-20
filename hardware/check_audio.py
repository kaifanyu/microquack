"""Check axis-aligned component boxes against every mesh in the V5 GLB at rest (millimetres)."""

import json
from pathlib import Path

import trimesh

HARDWARE = Path(__file__).resolve().parent
FRONTEND = HARDWARE.parent / "frontend"
# Assembly axes: forward, up, right. The amplifier assumes direct soldering without a terminal.
PARTS = {
    "speaker": ("Adafruit 3923", [20, 5, 30], [-14, 302, 0]),
    "audio_amp": ("Adafruit 3006, low profile", [19.4, 3, 17.8], [-13, 308, 0]),
}


def check():
    scene = trimesh.load_scene(FRONTEND / "models/microquack.glb")
    positions = json.loads((HARDWARE / "data/placement.json").read_text(encoding="utf-8"))
    locations = {item["id"]: item for item in positions["components"]}
    assembly = trimesh.collision.CollisionManager()
    for name in scene.graph.nodes_geometry:
        transform, geometry = scene.graph[name]
        assembly.add_object(name, scene.geometry[geometry].copy().apply_transform(transform))

    for key, (name, size, _) in PARTS.items():
        item = locations[key]
        for label, dimensions in (("allowance", item["size_mm"]), (name, size)):
            box = trimesh.creation.box(dimensions).apply_translation(item["center_mm"])
            _, contacts = assembly.in_collision_single(box, return_names=True)
            print(f"{key}, original center, {label}: {sorted(contacts) or 'clear'}")

    ok = True
    for name, size, center in PARTS.values():
        box = trimesh.creation.box(size).apply_translation(center)
        distance, closest = assembly.min_distance_single(box, return_name=True)
        print(f"{name}, {center}: {distance:.2f} mm to {closest}")
        ok &= distance > 0
        assembly.add_object(name, box)  # also measure the distance between the two components
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if check() else 1)
