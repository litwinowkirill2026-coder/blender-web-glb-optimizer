"""Web GLB Optimizer - export web-ready GLB files to a hard budget.

Pick a preset (or set your own triangle, texture and megabyte budget) and
export. Heavy meshes are decimated while small details keep full resolution,
oversized textures are scaled down, optional LODs are written next to the main
file, and a report shows what went where. The scene itself is never changed.
"""

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy.types import Operator, Panel, PropertyGroup

from . import core

PRESETS = {
    "MOBILE": dict(tri_budget=60_000, texture_max="1024", size_budget_mb=3.0, use_draco=True, image_format="WEBP"),
    "DESKTOP": dict(tri_budget=200_000, texture_max="2048", size_budget_mb=10.0, use_draco=True, image_format="WEBP"),
    "HERO": dict(tri_budget=600_000, texture_max="4096", size_budget_mb=25.0, use_draco=False, image_format="AUTO"),
}


def _apply_preset(self, _context):
    for key, value in PRESETS.get(self.preset, {}).items():
        setattr(self, key, value)


class WGO_PG_settings(PropertyGroup):
    preset: EnumProperty(
        name="Preset",
        items=[
            ("MOBILE", "Mobile Web", "60k tris, 1K textures, ~3 MB: product cards, AR previews"),
            ("DESKTOP", "Desktop Web", "200k tris, 2K textures, ~10 MB: configurators, 3D viewers"),
            ("HERO", "Hero", "600k tris, 4K textures, ~25 MB: landing page hero models"),
            ("CUSTOM", "Custom", "Your own budget"),
        ],
        default="DESKTOP", update=_apply_preset)
    tri_budget: IntProperty(name="Triangle Budget", default=200_000, min=100, step=1000)
    protect_below: IntProperty(
        name="Protect Details", description="Meshes with fewer triangles than this keep full resolution",
        default=2_000, min=0)
    texture_max: EnumProperty(
        name="Max Texture",
        items=[(s, f"{s} px", "") for s in ("512", "1024", "2048", "4096", "8192")],
        default="2048")
    image_format: EnumProperty(
        name="Image Format",
        items=[("AUTO", "PNG/JPEG", "Keep the source format"),
               ("WEBP", "WebP", "Smallest files, supported by all modern browsers"),
               ("JPEG", "JPEG", "Lossy, small, no alpha")],
        default="WEBP")
    image_quality: IntProperty(name="Quality", default=85, min=10, max=100, subtype="PERCENTAGE")
    use_draco: BoolProperty(name="Draco Compression", default=True,
                            description="Compress geometry; needs a Draco decoder on the web page (three.js has one)")
    draco_level: IntProperty(name="Level", default=6, min=0, max=10)
    lod_count: IntProperty(name="LODs", default=1, min=1, max=4,
                           description="Number of files to write; each next one keeps a share of the triangles")
    lod_step: FloatProperty(name="LOD Step", default=0.5, min=0.05, max=0.95, subtype="FACTOR")
    size_budget_mb: FloatProperty(name="Size Budget (MB)", default=10.0, min=0.0)
    filepath: StringProperty(name="File", default="//export/model.glb", subtype="FILE_PATH")
    write_report: BoolProperty(name="JSON Report", default=True)
    last_report: StringProperty(default="")


class WGO_OT_export(Operator):
    """Export the selected objects as an optimised GLB"""

    bl_idname = "web_glb.export"
    bl_label = "Export Optimised GLB"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and any(o.type == "MESH" for o in context.selected_objects)

    def execute(self, context):
        s = context.scene.wgo_settings
        try:
            report = core.export(context, list(context.selected_objects), s, s.filepath)
        except Exception as exc:  # surface any exporter failure to the user
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        lod0 = report.lods[0]
        s.last_report = f"{lod0.size_mb:.2f} MB · {lod0.tris:,} tris"
        level = {"WARNING"} if report.warnings else {"INFO"}
        self.report(level, f"Wrote {len(report.lods)} file(s). LOD0: {s.last_report}. "
                           "Full report in the 'WGO_Report' text.")
        return {"FINISHED"}


class WGO_OT_estimate(Operator):
    """Count triangles of the selection and show how the budget would be shared"""

    bl_idname = "web_glb.estimate"
    bl_label = "Estimate"

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects)

    def execute(self, context):
        s = context.scene.wgo_settings
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        tris = core.count_tris(meshes, context.evaluated_depsgraph_get())
        ratios = core.allocate(tris, s.tri_budget, s.protect_below)
        total = sum(tris.values())
        kept = sum(int(tris[k] * ratios[k]) for k in tris)
        imgs = core._material_images(meshes)
        big = [n for n in imgs if max(bpy.data.images[n].size) > int(s.texture_max)]
        s.last_report = f"{total:,} → {kept:,} tris · {len(big)} texture(s) to shrink"
        self.report({"INFO"}, s.last_report)
        return {"FINISHED"}


class WGO_PT_main(Panel):
    bl_label = "Web GLB Optimizer"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Export"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        if context.scene is None:
            return
        s = context.scene.wgo_settings
        layout.prop(s, "preset")
        col = layout.column(align=True)
        col.enabled = s.preset == "CUSTOM"
        col.prop(s, "tri_budget")
        col.prop(s, "texture_max")
        col.prop(s, "size_budget_mb")
        layout.prop(s, "protect_below")

        box = layout.box()
        box.prop(s, "image_format")
        box.prop(s, "image_quality")
        row = box.row()
        row.prop(s, "use_draco")
        sub = row.row()
        sub.enabled = s.use_draco
        sub.prop(s, "draco_level", text="")

        col = layout.column(align=True)
        col.prop(s, "lod_count")
        sub = col.column()
        sub.enabled = s.lod_count > 1
        sub.prop(s, "lod_step")

        layout.prop(s, "filepath")
        layout.prop(s, "write_report")
        if s.last_report:
            layout.label(text=s.last_report, icon="INFO")
        row = layout.row(align=True)
        row.operator("web_glb.estimate", icon="VIEWZOOM")
        big = row.row(align=True)
        big.scale_y = 1.3
        big.operator("web_glb.export", icon="EXPORT")


classes = (WGO_PG_settings, WGO_OT_export, WGO_OT_estimate, WGO_PT_main)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.wgo_settings = PointerProperty(type=WGO_PG_settings)


def unregister():
    del bpy.types.Scene.wgo_settings
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
