"""Read and rewrite the base model of E5, hardware/experimental/E5/source/microquack-v5.glb. Used by make_jaw_servo.py and make_screws.py."""
import json
import struct
from pathlib import Path

import numpy as np

GLB = Path(__file__).resolve().parent / "experimental" / "E5" / "source" / "microquack-v5.glb"


class Model:
    def __init__(self, path=GLB):
        self.path = path
        data = path.read_bytes()
        size = struct.unpack_from("<I", data, 12)[0]
        self.doc, blob = json.loads(data[20:20 + size]), data[28 + size:]
        if any(key in self.doc for key in ("animations", "skins", "images")):
            raise SystemExit("glb.py only handles models without animations, skins and images")
        self.chunks = [blob[v.get("byteOffset", 0):][:v["byteLength"]] for v in self.doc["bufferViews"]]

    def node(self, name):
        return next(n for n in self.doc["nodes"] if n.get("name") == name)

    def world(self, name):
        """World 4x4 of a node (mm)."""
        nodes = self.doc["nodes"]
        parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        i, M = nodes.index(self.node(name)), np.eye(4)
        while i is not None:
            M, i = local(nodes[i]) @ M, parent.get(i)
        return M

    def parent(self, name):
        i = self.doc["nodes"].index(self.node(name))
        return next(n["name"] for n in self.doc["nodes"] if i in n.get("children", []))

    def material(self, name, **pbr):
        """Index of the material with this name, created or updated."""
        materials = self.doc["materials"]
        found = next((i for i, m in enumerate(materials) if m.get("name") == name), None)
        if found is None:
            materials.append({})
            found = len(materials) - 1
        materials[found] = {"name": name, "pbrMetallicRoughness": pbr}
        return found

    def _accessor(self, array, kind, code, target):
        self.chunks.append(array.tobytes())
        self.doc["bufferViews"].append({"buffer": 0, "target": target})
        accessor = {"bufferView": len(self.chunks) - 1, "componentType": code, "count": len(array), "type": kind}
        self.doc["accessors"].append(accessor)
        return len(self.doc["accessors"]) - 1

    def mesh(self, name, vertices, normals, triangles, material, colours=None):
        """Add a mesh and return its index. Colours are linear RGB, 0 to 1."""
        P = np.asarray(vertices, "<f4")
        attributes = {"POSITION": self._accessor(P, "VEC3", 5126, 34962),
                      "NORMAL": self._accessor(np.asarray(normals, "<f4"), "VEC3", 5126, 34962)}
        self.doc["accessors"][attributes["POSITION"]].update(min=P.min(0).tolist(), max=P.max(0).tolist())
        if colours is not None:
            rgba = np.column_stack([np.round(colours * 255), np.full(len(colours), 255)]).astype("u1")
            attributes["COLOR_0"] = self._accessor(rgba, "VEC4", 5121, 34962)
            self.doc["accessors"][attributes["COLOR_0"]]["normalized"] = True
        indices = self._accessor(np.asarray(triangles, "<u4").ravel(), "SCALAR", 5125, 34963)
        self.doc["meshes"].append({"name": name, "primitives": [
            {"attributes": attributes, "indices": indices, "mode": 4, "material": material}]})
        return len(self.doc["meshes"]) - 1

    def save(self):
        """Drop whatever nothing uses any more, then write the file."""
        doc = self.doc

        def keep(table, used):
            order = sorted(used)
            doc[table] = [doc[table][i] for i in order]
            return {old: new for new, old in enumerate(order)}

        moved = keep("meshes", {n["mesh"] for n in doc["nodes"] if "mesh" in n})
        for n in doc["nodes"]:
            if "mesh" in n:
                n["mesh"] = moved[n["mesh"]]
        prims = [p for m in doc["meshes"] for p in m["primitives"]]
        moved = keep("materials", {p["material"] for p in prims if "material" in p})
        for p in prims:
            if "material" in p:
                p["material"] = moved[p["material"]]
        moved = keep("accessors", {i for p in prims for i in (*p["attributes"].values(), p.get("indices")) if i is not None})
        for p in prims:
            p["attributes"] = {k: moved[i] for k, i in p["attributes"].items()}
            if "indices" in p:
                p["indices"] = moved[p["indices"]]
        used = {a["bufferView"] for a in doc["accessors"]}
        self.chunks = [self.chunks[i] for i in sorted(used)]
        moved = keep("bufferViews", used)
        for a in doc["accessors"]:
            a["bufferView"] = moved[a["bufferView"]]
        out = bytearray()
        for view, chunk in zip(doc["bufferViews"], self.chunks):
            view.update(byteOffset=len(out), byteLength=len(chunk))
            out += chunk + b"\0" * (-len(chunk) % 4)
        doc["buffers"][0]["byteLength"] = len(out)
        text = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        self.path.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(out), len(text), 0x4E4F534A)
                              + text + struct.pack("<II", len(out), 0x004E4942) + out)


def local(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    M = np.eye(4)
    M[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * node.get("scale", (1, 1, 1))
    M[:3, 3] = node.get("translation", (0, 0, 0))
    return M
