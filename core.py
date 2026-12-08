"""Non-destructive GLB export to a polygon, texture and file-size budget.

Nothing in the scene is changed permanently: decimation runs as temporary
modifiers, oversized textures are swapped for scaled copies, and everything is
restored in a ``finally`` block even when the export fails.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

import bpy

MOD_NAME = "WGO_Decimate"
DRACO_EXT = "KHR_draco_mesh_compression"
MB = 1024 * 1024


@dataclass
class LodResult:
    lod: int
    path: str
    size_mb: float
    tris: int
    ratio: float


@dataclass
class ExportReport:
    source_tris: int
    budget_tris: int
    lods: list = field(default_factory=list)
    resized: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def text(self) -> str:
        lines = [f"Source: {self.source_tris:,} tris  |  budget: {self.budget_tris:,} tris", ""]
        for r in self.lods:
            lines.append(f"LOD{r.lod}: {r.size_mb:.2f} MB, {r.tris:,} tris (x{r.ratio:.2f})  ->  {r.path}")
        if self.resized:
            lines += ["", "Textures resized:"] + [f"  {n}: {a} -> {b}" for n, a, b in self.resized]
        if self.warnings:
            lines += ["", "Warnings:"] + [f"  ! {w}" for w in self.warnings]
        return "\n".join(lines)


def glb_extensions(path: str) -> set:
    """Extensions listed in a GLB's JSON chunk (to verify what was really written)."""
    import struct
    with open(path, "rb") as fh:
        magic, _version, _length = struct.unpack("<4sII", fh.read(12))
        if magic != b"glTF":
            return set()
        chunk_len, chunk_type = struct.unpack("<II", fh.read(8))
        if chunk_type != 0x4E4F534A:  # "JSON"
            return set()
        doc = json.loads(fh.read(chunk_len))
    return set(doc.get("extensionsUsed", []))


def count_tris(objects, depsgraph) -> dict:
    out = {}
    for obj in objects:
        ev = obj.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        try:
            mesh.calc_loop_triangles()
            out[obj.name] = len(mesh.loop_triangles)
        finally:
            ev.to_mesh_clear()
    return out


def allocate(tris: dict, budget: int, protect_below: int) -> dict:
    """Per-object decimation ratios that sum to roughly ``budget`` triangles.

    Small objects (bolts, logos, details) are protected: they keep full
    resolution and the rest of the budget is shared by the heavy meshes in
    proportion to their size.
    """
    total = sum(tris.values())
    if total <= budget or total == 0:
        return {k: 1.0 for k in tris}
    ratios = {}
    small = {k: v for k, v in tris.items() if v <= protect_below}
    big = {k: v for k, v in tris.items() if v > protect_below}
    remaining = budget - sum(small.values())
    if remaining <= 0 or not big:
        # Budget is too tight even for the protected parts: scale everything.
        r = budget / total
        return {k: r for k in tris}
    for k in small:
        ratios[k] = 1.0
    r = min(1.0, remaining / sum(big.values()))
    for k in big:
        ratios[k] = r
    return ratios


def _material_images(objects):
    seen = {}

    def walk(tree):
        for node in tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                seen.setdefault(node.image.name, []).append(node)
            elif node.type == "GROUP" and node.node_tree is not None:
                walk(node.node_tree)

    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is not None and mat.use_nodes and mat.node_tree is not None:
                walk(mat.node_tree)
    return seen


def _shrink_textures(objects, max_px: int, report: ExportReport):
    """Swap oversized images for scaled copies. Returns an undo list."""
    swaps = []
    for name, nodes in _material_images(objects).items():
        img = bpy.data.images[name]
        w, h = img.size
        if w == 0 or h == 0:
            report.warnings.append(f"Texture '{name}' has no pixels (missing file?)")
            continue
        if max(w, h) <= max_px:
            continue
        k = max_px / max(w, h)
        nw, nh = max(1, round(w * k)), max(1, round(h * k))
        copy = img.copy()
        copy.name = f"{name}__wgo"
        copy.scale(nw, nh)
        for node in nodes:
            node.image = copy
        swaps.append((nodes, img, copy))
        report.resized.append((name, f"{w}x{h}", f"{nw}x{nh}"))
    return swaps


def _restore_textures(swaps):
    for nodes, original, copy in swaps:
        for node in nodes:
            node.image = original
        bpy.data.images.remove(copy)


def _add_decimate(obj, ratio: float):
    if ratio >= 0.999:
        return None
    mod = obj.modifiers.new(MOD_NAME, "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(ratio, 0.001)
    mod.use_collapse_triangulate = True
    return mod


def _remove_decimate(objects):
    for obj in objects:
        mod = obj.modifiers.get(MOD_NAME)
        if mod is not None:
            obj.modifiers.remove(mod)


def export(context, objects, settings, filepath: str) -> ExportReport:
    meshes = [o for o in objects if o.type == "MESH"]
    if not meshes:
        raise ValueError("Select at least one mesh")

    depsgraph = context.evaluated_depsgraph_get()
    tris = count_tris(meshes, depsgraph)
    report = ExportReport(source_tris=sum(tris.values()), budget_tris=settings.tri_budget)

    base, _ = os.path.splitext(bpy.path.abspath(filepath))
    os.makedirs(os.path.dirname(base) or ".", exist_ok=True)

    view_layer = context.view_layer
    prev_sel = [o for o in view_layer.objects if o.select_get()]
    prev_active = view_layer.objects.active
    swaps = []
    try:
        for o in view_layer.objects:
            o.select_set(o in objects)
        swaps = _shrink_textures(meshes, int(settings.texture_max), report)

        for lod in range(settings.lod_count):
            budget = int(settings.tri_budget * (settings.lod_step ** lod))
            ratios = allocate(tris, budget, settings.protect_below)
            _remove_decimate(meshes)
            for o in meshes:
                _add_decimate(o, ratios[o.name])
            context.view_layer.update()
            dg = context.evaluated_depsgraph_get()
            out_tris = sum(count_tris(meshes, dg).values())

            path = f"{base}_LOD{lod}.glb" if settings.lod_count > 1 else f"{base}.glb"
            kwargs = dict(
                filepath=path,
                export_format="GLB",
                use_selection=True,
                export_apply=True,
                export_image_format=settings.image_format,
                export_image_quality=settings.image_quality,
                export_jpeg_quality=settings.image_quality,
                export_draco_mesh_compression_enable=settings.use_draco,
            )
            if settings.use_draco:
                kwargs["export_draco_mesh_compression_level"] = settings.draco_level
            bpy.ops.export_scene.gltf(**kwargs)

            if settings.use_draco and lod == 0 and DRACO_EXT not in glb_extensions(path):
                report.warnings.append("Draco is not available in this Blender build; geometry was "
                                       "written uncompressed")
            size = os.path.getsize(path) / MB
            mean_ratio = out_tris / max(report.source_tris, 1)
            report.lods.append(LodResult(lod, path, round(size, 3), out_tris, round(mean_ratio, 3)))
            if lod == 0 and settings.size_budget_mb > 0 and size > settings.size_budget_mb:
                report.warnings.append(
                    f"LOD0 is {size:.2f} MB, over the {settings.size_budget_mb:.1f} MB budget: "
                    "lower the texture size or enable Draco")
    finally:
        _remove_decimate(meshes)
        _restore_textures(swaps)
        for o in view_layer.objects:
            o.select_set(o in prev_sel)
        view_layer.objects.active = prev_active

    if settings.write_report:
        with open(f"{base}_report.json", "w", encoding="utf-8") as fh:
            json.dump(asdict(report), fh, indent=2, ensure_ascii=False)
    text = bpy.data.texts.get("WGO_Report") or bpy.data.texts.new("WGO_Report")
    text.from_string(report.text())
    return report
