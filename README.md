# Web GLB Optimizer

[![CI](https://github.com/litwinowkirill2026-coder/blender-web-glb-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/litwinowkirill2026-coder/blender-web-glb-optimizer/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/litwinowkirill2026-coder/blender-web-glb-optimizer)](https://github.com/litwinowkirill2026-coder/blender-web-glb-optimizer/releases/latest) ![Blender 4.4+](https://img.shields.io/badge/Blender-4.4%2B-orange)

**Export web-ready GLB files to a hard budget of triangles, texture size and megabytes, without touching your scene.**

![Source mesh and three LODs with Draco compression](docs/lods.png)

*A 252k-triangle model exported to a 20k budget with three LODs: 0.08, 0.04 and 0.02 MB with Draco.*

Product configurators, AR previews and 3D viewers on websites need small, predictable files. Preparing them by hand means duplicating the scene, decimating, resizing textures, exporting and then undoing it all. This add-on does that in one click, non-destructively.

## Features

- **Triangle budget with protected details.** Heavy meshes share the budget in proportion to their size. Small parts (bolts, logos, labels) under a threshold keep full resolution, so the silhouette goes before the details do.
- **LOD chain.** Write `_LOD0…_LOD3` in one pass, each keeping a set share of the previous one.
- **Texture downscaling.** Oversized images are swapped for scaled copies only for the export, then swapped back and deleted.
- **WebP / JPEG and Draco.** Uses the glTF exporter's WebP images and Draco mesh compression. The written file is parsed to verify that Draco was really applied, with a warning if the Blender build lacks the library.
- **Presets.** *Mobile Web* (60k tris, 1K, ~3 MB), *Desktop Web* (200k, 2K, ~10 MB), *Hero* (600k, 4K, ~25 MB) or custom.
- **Report.** Triangles and megabytes per LOD, every resized texture and size-budget warnings, written to a `WGO_Report` text block and a JSON file next to the GLB, ready for a pipeline or CI.
- **Estimate first.** See how many triangles would remain and how many textures would shrink before exporting.
- **Safe by design.** Temporary modifiers and image copies are removed in a `finally` block, even if the export fails.

## Install

Blender 4.4 or newer (tested on 5.3). Download the ZIP from [Releases](../../releases/latest), then *Edit → Preferences → Get Extensions → ⌄ → Install from Disk…*

## Usage

*N-panel → Export → Web GLB Optimizer*: select the objects, pick a preset or a custom budget, then **Export Optimised GLB**.

```json
{
  "source_tris": 252456,
  "budget_tris": 20000,
  "lods": [
    {"lod": 0, "path": ".../hero_LOD0.glb", "size_mb": 0.08, "tris": 20000, "ratio": 0.079},
    {"lod": 1, "path": ".../hero_LOD1.glb", "size_mb": 0.04, "tris": 6999,  "ratio": 0.028}
  ],
  "resized": [["Albedo4K", "4096x4096", "1024x1024"]],
  "warnings": []
}
```

## Tests

```bash
pip install bpy==5.3.0
python tests/test_web_glb.py
```

## По-русски

Экспорт GLB для сайтов и AR под жёсткий бюджет: полигоны, размер текстур и мегабайты. Тяжёлые меши делятся бюджетом пропорционально, мелкие детали не трогаются. Аддон сам делает LOD, уменьшает текстуры, включает WebP и Draco, пишет отчёт. Сцена после экспорта остаётся как была.

## License

GPL-3.0-or-later © 2026 Kirill Litvinov
