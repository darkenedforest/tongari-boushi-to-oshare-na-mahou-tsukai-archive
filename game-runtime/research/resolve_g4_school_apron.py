"""Resolve source-ground overlap at the G4 school in the static preview.

Area193's flat woodland apron extends into the next source block. The authored
area000 + sc_b_01 school floor is underneath it. Retain the source apron behind
the tile boundary and clip only the eight coplanar crossing triangles. This is
a preview adaptation, not a proven native renderer rule.
"""
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AREA = ROOT / "assets/scenes/dorm_exterior"
BOUNDARY = 20.0
LABEL = "g4_school_apron_overlap"
DOOR_LABEL = "g4_school_door_surface_curve"

def dump(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

def match_door_curve(scene):
    """An attached leaf must share the facade curve, not the standalone prop tilt."""
    doors = [d for d in scene["draws"] if d["model"] == "school_door"]
    assert sorted(d["mesh"] for d in doors) == ["door_l", "door_r"]
    if DOOR_LABEL in scene:
        assert all(d["field_curve"] == 1 for d in doors)
        return False
    assert all(d["field_curve"] == 2 for d in doors)
    for d in doors:
        d["field_curve"] = 1
    scene[DOOR_LABEL] = {
        "source": "Original school door front at z23.325, original facade aperture at z23.245",
        "scope": "Apply the same curved surface transform as the authored school facade; no source positions or textures changed."
    }
    return True

def main():
    scene_file = AREA / "scene.json"
    collision_file = AREA / "collision.json"
    geometry_file = AREA / "geometry.bin"
    scene = json.loads(scene_file.read_text(encoding="utf8"))
    collision = json.loads(collision_file.read_text(encoding="utf8"))
    if LABEL in scene:
        assert LABEL in collision["terrain"], "Mismatched school collision adaptation"
        assert hashlib.sha256(geometry_file.read_bytes()).hexdigest() == scene["geometry"]["sha256"]
        if match_door_curve(scene):
            dump(scene_file, scene)
        print("School overlap already adapted")
        return
    blob = bytearray(geometry_file.read_bytes())
    assert hashlib.sha256(blob).hexdigest() == scene["geometry"]["sha256"]
    terrain = collision["terrain"]
    def mesh(draw):
        vertices = np.frombuffer(bytes(blob), dtype="<f4", offset=draw["vertex_offset"],
                                 count=draw["vertex_count"] * 9).reshape(-1, 9)
        indices = np.frombuffer(bytes(blob), dtype="<u4", offset=draw["index_offset"],
                                count=draw["index_count"]).reshape(-1, 3)
        return vertices, indices
    apron, = [d for d in scene["draws"] if d["model"] == "area193"
              and d["mesh"] == "mori_g_a01" and d["texture"] == "ground/map03" and d["origin"] == [44, 0, 20]]
    vertices, indices = mesh(apron)
    triangles = vertices[indices]
    flat = np.all(np.abs(triangles[:, :, 1] - 3.6) < .001, axis=1)
    crossing = flat & (triangles[:, :, 2].min(1) < BOUNDARY) & (triangles[:, :, 2].max(1) > BOUNDARY)
    selected = triangles[crossing]
    assert len(selected) == 8 and np.allclose(selected[:, :, 2].min(1), 16) and np.allclose(selected[:, :, 2].max(1), 25)
    assert np.isclose(selected[:, :, 0].min(), 36) and np.isclose(selected[:, :, 0].max(), 52)
    # The source school owns the entire boundary rectangle. Check its actual
    # triangulated surface before concealing the overlapping forest apron.
    school = []
    for d in scene["draws"]:
        if (d["model"], d["origin"], d["texture"]) in [
            ("area000", [44, 0, 36], "ground/map01"),
            ("sc_b_01", [42, 0, 24], "ground/map01"),
        ]:
            v, ix = mesh(d)
            school.extend(v[ix, :3])
    assert len(school) == 100
    def covered(x, z):
        for a, b, c in school:
            den = (b[2]-c[2])*(a[0]-c[0])+(c[0]-b[0])*(a[2]-c[2])
            if abs(den) < 1e-6:
                continue
            u = ((b[2]-c[2])*(x-c[0])+(c[0]-b[0])*(z-c[2]))/den
            v = ((c[2]-a[2])*(x-c[0])+(a[0]-c[0])*(z-c[2]))/den
            if min(u, v, 1-u-v) >= -1e-5 and 2.99 <= u*a[1]+v*b[1]+(1-u-v)*c[1] <= 4.1:
                return True
        return False
    samples = [(x, z) for x in np.arange(36.1, 52, .25)
               for z in np.arange(20.1, 25, .25)]
    assert all(covered(x, z) for x, z in samples), "Source school ground coverage failed"
    def clip(triangle):
        result = []
        for a, b in zip(triangle, np.roll(triangle, -1, axis=0)):
            inside_a, inside_b = a[2] <= BOUNDARY, b[2] <= BOUNDARY
            if inside_a:
                result.append(a)
            if inside_a != inside_b:
                weight = (BOUNDARY-a[2])/(b[2]-a[2])
                new = a + weight*(b-a)
                new[2] = BOUNDARY
                result.append(new)
        return [np.array([result[0], result[i], result[i+1]], dtype="<f4")
                for i in range(1, len(result)-1)]
    fixed_vertices = list(vertices)
    fixed_indices = [tuple(row) for row in indices[~crossing]]
    replacement = []
    for triangle in selected:
        for part in clip(triangle):
            first = len(fixed_vertices)
            fixed_vertices.extend(part)
            fixed_indices.append((first, first+1, first+2))
            replacement.append(part)
    # Same retained triangles and heights for drawing and walking; no change to
    # the other 25 raised woodland triangles or the school/door meshes.
    heights = np.asarray(terrain["height_triangles"], dtype="<f4")
    assert len(heights) == 33
    front = (heights[:, :, 2].min(1) < BOUNDARY) & (heights[:, :, 2].max(1) > BOUNDARY)
    assert np.array_equal(heights[front], selected[:, :, :3])
    terrain["height_triangles"] = np.concatenate([heights[~front], np.asarray(replacement)[:, :, :3]]).tolist()
    apron["vertex_offset"] = len(blob)
    apron["vertex_count"] = len(fixed_vertices)
    blob.extend(np.asarray(fixed_vertices, dtype="<f4").tobytes())
    apron["index_offset"] = len(blob)
    apron["index_count"] = len(fixed_indices)*3
    blob.extend(np.asarray(fixed_indices, dtype="<u4").tobytes())
    scene["counts"]["triangles"] = sum(d["index_count"]//3 for d in scene["draws"])
    proof = {
        "source": "area193/mori_g_a01 [44,0,20] overlaps area000/sc_b_00 [44,0,36] + sc_b_01 [42,0,24]",
        "boundary_z": BOUNDARY,
        "overlapping_flat_source_triangles": len(selected),
        "retained_clipped_triangles": len(replacement),
        "school_coverage_samples": len(samples),
        "scope": "Clipped flat source apron only at adjacent source-block boundary, matching collision; native visibility rule not established."
    }
    match_door_curve(scene)
    scene[LABEL] = proof
    terrain[LABEL] = proof
    scene["geometry"].update(sha256=hashlib.sha256(blob).hexdigest(), bytes=len(blob))
    geometry_file.write_bytes(blob)
    dump(scene_file, scene)
    dump(collision_file, collision)
    print(json.dumps(proof))

if __name__ == "__main__":
    main()

