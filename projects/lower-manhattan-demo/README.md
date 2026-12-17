# Lower Manhattan test scene

A procedural, Roblox scale blockout of Lower Manhattan in a historical reading of the original World Trade Center era. The scene contains the North and South Towers plus 32 surrounding office buildings, the Manhattan street grid, WTC plaza, Battery Park greens, and Hudson/East River waterfront details.

It is an exterior cityscape test. Building interiors, vehicle traffic, collision setup, pedestrian routes, and game behavior are not implemented. Facade window courses are grouped for readability and low mesh cost; this is not a survey accurate reconstruction.

## Build and verify

From the Asset Generator repository root:

```sh
python3 tools/studio.py quality lower-manhattan --project lower-manhattan-demo
python3 -m unittest discover -s tests -v
```

The scene targets Roblox with `unit_scale_m = 0.28`; its authored footprint is about 1.9 × 1.6 km. The 34 buildings and supporting meshes stay within the configured scene budgets. Integration tests reimport both FBX and GLB and compare object names, material assignments, and world bounds.

Exports are written to `assets/lower-manhattan/exports/model.fbx` and `model.glb`. In Studio, import using World Up Top and Scale Unit Stud, then inspect the preview before saving. See [Roblox Blender guidance](https://create.roblox.com/docs/art/blender) and [3D Importer](https://create.roblox.com/docs/studio/importer).

Render the authored close and overview views from the saved Blender model:

```sh
blender --background projects/lower-manhattan-demo/assets/lower-manhattan/model.blend \
  --python projects/lower-manhattan-demo/showcase.py
```

Generated interchange files, Blender files, and render previews are reproducible outputs and are ignored by Git.
