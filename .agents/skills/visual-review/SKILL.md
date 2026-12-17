---
name: visual-review
description: Inspect asset renders for silhouette, proportions, style, composition, and visible modeling defects.
---

Open `renders/contact-sheet.png` and `renders/thumbnail.png` with an available vision tool. Review recognition, silhouette, proportions, material separation, connections, occlusion, and small-scale readability from multiple angles. Report only what the inspected images show; mark review `not assessed` when vision is unavailable. For a defect, adjust the smallest source component and rerun the necessary build, validation, and render steps (maximum three correction iterations). After inspection, record scores and observations with `python3 tools/studio.py review <asset> --reviewer codex --summary "..." --score recognition=4 --finding "..."`; `status` ties the record to current renders and marks it stale after relevant changes. A render is evidence for appearance only, not engine behavior or functional clearance.
