"""Export a heavy model through the optimizer and render source vs LODs.

    blender --background --factory-startup --python docs/make_media.py -- <repo> <out_dir>
"""
import importlib.util
import math
import os
import sys
import tempfile

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
REPO = argv[0] if argv else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = argv[1] if len(argv) > 1 else os.path.join(REPO, "docs")
os.makedirs(OUT, exist_ok=True)

spec = importlib.util.spec_from_file_location("web_glb_optimizer", os.path.join(REPO, "__init__.py"),
                                              submodule_search_locations=[REPO])
mod = importlib.util.module_from_spec(spec)
sys.modules["web_glb_optimizer"] = mod
spec.loader.exec_module(mod)
mod.register()

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

bpy.ops.mesh.primitive_monkey_add()
src = bpy.context.active_object
src.name = "Hero"
sub = src.modifiers.new("Sub", "SUBSURF")
sub.levels = sub.render_levels = 4
with bpy.context.temp_override(object=src, active_object=src, selected_objects=[src]):
    bpy.ops.object.modifier_apply(modifier="Sub")
for p in src.data.polygons:
    p.use_smooth = True
details = []
for i in range(6):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.06, depth=0.04,
                                        location=(0.9 * math.cos(i), 0.9 * math.sin(i), -0.6))
    details.append(bpy.context.active_object)

tmp = tempfile.mkdtemp()
s = scene.wgo_settings
s.preset = "CUSTOM"
s.tri_budget = 20_000
s.lod_count = 3
s.lod_step = 0.35
s.use_draco = True
s.filepath = os.path.join(tmp, "hero.glb")
with bpy.context.temp_override(selected_objects=[src] + details):
    bpy.ops.web_glb.export()
rep = mod.core
report_text = bpy.data.texts["WGO_Report"].as_string()
print(report_text)
with open(os.path.join(OUT, "report.txt"), "w", encoding="utf-8") as fh:
    fh.write(report_text)

# Bring the LODs back and lay them out next to the source.
for o in details:
    bpy.data.objects.remove(o)
src_tris = sum(len(p.vertices) - 2 for p in src.data.polygons)
items = [(src, f"Source  {src_tris:,} tris", "")]
import json
data = json.load(open(os.path.join(tmp, "hero_report.json")))
for lod in data["lods"]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=lod["path"])
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and o.name.startswith("Hero")]
    for o in set(bpy.data.objects) - before:
        if o not in new:
            bpy.data.objects.remove(o)
    items.append((new[0], f"LOD{lod['lod']}  {lod['tris']:,} tris", f"{lod['size_mb']:.2f} MB"))

base = bpy.data.materials.new("Clay")
base.use_nodes = True
bsdf = base.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.75, 0.73, 0.7, 1)
bsdf.inputs["Roughness"].default_value = 0.55
wire = bpy.data.materials.new("Wire")
wire.use_nodes = True
wb = wire.node_tree.nodes["Principled BSDF"]
wb.inputs["Base Color"].default_value = (0.02, 0.18, 0.5, 1)
wb.inputs["Roughness"].default_value = 0.4

for i, (ob, label, size) in enumerate(items):
    ob.location = (i * 3.2 - 4.8, 0, 0)
    ob.rotation_euler = (0, 0, math.radians(-20))
    ob.scale = (1, 1, 1)
    ob.data.materials.clear()
    ob.data.materials.append(base)
    ob.data.materials.append(wire)
    w = ob.modifiers.new("Wire", "WIREFRAME")
    w.thickness = 0.006
    w.use_replace = False
    w.material_offset = 1
    for text, z, scale in ((label, -1.35, 0.2), (size, -1.65, 0.16)):
        if not text:
            continue
        t = bpy.data.curves.new("T", "FONT")
        t.body = text
        t.align_x = "CENTER"
        t.size = scale
        to = bpy.data.objects.new("T", t)
        to.location = (ob.location.x, -0.4, z)
        to.rotation_euler = (math.radians(90), 0, 0)
        to.data.materials.append(wire)
        scene.collection.objects.link(to)

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 1600, 560
scene.render.film_transparent = False
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.92, 0.93, 0.95, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
cam.data.type = "ORTHO"
cam.data.ortho_scale = 13.6
cam.location = (0, -10, 0.1)
cam.rotation_euler = (math.radians(90), 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam
key = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "AREA"))
key.data.energy, key.data.size = 1500, 6
key.location = (-4, -6, 5)
key.rotation_euler = (math.radians(55), 0, math.radians(-35))
scene.collection.objects.link(key)
scene.view_settings.view_transform = "Standard"
scene.render.filepath = os.path.join(OUT, "lods.png")
bpy.ops.render.render(write_still=True)
print("DONE", OUT)
