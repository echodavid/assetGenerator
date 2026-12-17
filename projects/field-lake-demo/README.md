# Field lake test scene

A procedural Roblox-scale environment used as an end-to-end scene test for Asset Generator.

## Contents

- 32 × 24 m gently undulating field
- One broadleaf tree with a ground-contact anchor
- Irregular lake and shoreline with three separate low-poly ducks
- 24 seeded flower clumps, each with three blossoms; placement stays outside the lake
- Four authored camera views for close visual inspection

All geometry and materials are generated locally. The ducks are static visual meshes; they do not include animation, rigging, collision setup, or gameplay behavior.

## Build and verify

From the Asset Generator repository root:

```sh
python3 tools/studio.py quality field-lake --project field-lake-demo
python3 -m unittest discover -s tests -v
```

The Roblox-target exports are written to `assets/field-lake/exports/model.fbx` and `model.glb`. Blender round-trip checks run as part of the integration test. Before using in Studio, import the FBX with World Up Top and Scale Unit Stud, then inspect the importer preview and save from Studio. See [Roblox Blender guidance](https://create.roblox.com/docs/art/blender) and [3D Importer](https://create.roblox.com/docs/studio/importer).

Render close and overview views from the saved Blender scene with:

```sh
blender --background projects/field-lake-demo/assets/field-lake/model.blend \
  --python projects/field-lake-demo/showcase.py
```

The generated previews and exchange files are reproducible outputs and are ignored by Git.
