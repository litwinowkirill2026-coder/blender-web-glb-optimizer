"""Run with the `bpy` module from PyPI:  python tests/test_web_glb.py"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.basename(ROOT).replace("-", "_")


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location(PKG, os.path.join(ROOT, "__init__.py"),
                                                  submodule_search_locations=[ROOT])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[PKG] = mod
    spec.loader.exec_module(mod)
    return mod


def test_allocate():
    core = sys.modules[PKG + ".core"]
    r = core.allocate({"body": 100_000, "bolt": 500, "logo": 800}, 20_000, 1_000)
    assert r["bolt"] == 1.0 and r["logo"] == 1.0
    kept = 100_000 * r["body"] + 500 + 800
    assert abs(kept - 20_000) < 1
    assert core.allocate({"a": 10}, 100, 0) == {"a": 1.0}
    print("allocate ok")


def test_export():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128)
    hero = bpy.context.active_object
    bpy.ops.mesh.primitive_cube_add(location=(3, 0, 0))
    bolt = bpy.context.active_object

    img = bpy.data.images.new("Albedo4K", 4096, 4096)
    mat = bpy.data.materials.new("Paint")
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.links.new(tex.outputs[0], mat.node_tree.nodes["Principled BSDF"].inputs[0])
    hero.data.materials.append(mat)

    s = scene.wgo_settings
    s.preset = "CUSTOM"
    s.tri_budget = 8_000
    s.texture_max = "1024"
    s.use_draco = False
    s.lod_count = 2
    out = tempfile.mkdtemp()
    s.filepath = os.path.join(out, "model.glb")

    with bpy.context.temp_override(selected_objects=[hero, bolt]):
        assert bpy.ops.web_glb.export() == {"FINISHED"}

    lod0 = os.path.join(out, "model_LOD0.glb")
    lod1 = os.path.join(out, "model_LOD1.glb")
    assert os.path.exists(lod0) and os.path.exists(lod1)
    rep = json.load(open(os.path.join(out, "model_report.json")))
    assert rep["source_tris"] > 60_000
    assert rep["lods"][0]["tris"] <= 8_000 * 1.1, rep["lods"][0]
    assert rep["lods"][1]["tris"] < rep["lods"][0]["tris"]
    assert rep["resized"][0][2] == "1024x1024"
    # Scene untouched.
    assert "WGO_Decimate" not in hero.modifiers
    assert tex.image is img and img.size[0] == 4096
    assert not any(i.name.endswith("__wgo") for i in bpy.data.images)
    print(bpy.data.texts["WGO_Report"].as_string())
    print("export ok")


if __name__ == "__main__":
    import bpy  # noqa: F401
    mod = load()
    mod.register()
    test_allocate()
    test_export()
    print("ALL PASSED")
